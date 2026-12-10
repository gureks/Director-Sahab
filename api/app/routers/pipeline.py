import asyncio
import json
import mimetypes
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import async_session_factory, get_db
from app.core.security import AuthContext, decode_token_claims, get_auth_context
from app.models.tables import (
    Creator,
    ProductionJob,
    ScriptRevision,
    TokenUsageLog,
    TopicSeed,
)
from app.services.auto_pipeline import subscribe_notifications
from app.services.memory_service import get_creator_memory_summary, record_preference_memory

router = APIRouter(prefix="/pipeline", tags=["pipeline"])

PIPELINE_STAGES = (
    "IDEA_INBOX",
    "SCRIPT_REVIEW",
    "VOICE_AUDITION",
    "STORYBOARD_VISUALS",
    "AVATAR_RENDERING",
    "READY_TO_PUBLISH",
    "PUBLISHED_LIVE",
)
TERMINAL_STAGES = {"PUBLISHED_LIVE", "ARCHIVED_REJECTED"}
NEXT_STAGE: dict[str, str] = {
    "IDEA_INBOX": "SCRIPT_REVIEW",
    "SCRIPT_REVIEW": "VOICE_AUDITION",
    "VOICE_AUDITION": "STORYBOARD_VISUALS",
    "STORYBOARD_VISUALS": "AVATAR_RENDERING",
    "AVATAR_RENDERING": "READY_TO_PUBLISH",
    "READY_TO_PUBLISH": "PUBLISHED_LIVE",
}
ROLLBACK_SAFE_STAGES = ("SCRIPT_REVIEW", "VOICE_AUDITION")


class ScriptRevisionSummaryOut(BaseModel):
    revision_number: int
    hooks_count: int
    has_master_audio: bool
    created_at: datetime


class PipelineJobOut(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    topic_seed_id: uuid.UUID
    creator_id: uuid.UUID
    creator_handle: str
    topic_title: str
    source_url: str | None = None
    source_type: str | None = None
    stage: str
    active_revision: int
    selected_hook_index: int | None
    artifacts: dict[str, Any]
    cost_inr: float
    script_revisions: list[ScriptRevisionSummaryOut]
    created_at: datetime
    updated_at: datetime


class TransitionRequest(BaseModel):
    action: Literal["approve", "reject", "defer"] = "approve"
    explicit_approval: bool = False
    target_stage: str | None = None
    selected_hook_index: int | None = Field(default=None, ge=1, le=3)
    reason_or_note: str | None = None


class TransitionResponse(BaseModel):
    id: uuid.UUID
    previous_stage: str
    stage: str
    active_revision: int
    selected_hook_index: int | None
    updated_at: datetime


class RollbackRequest(BaseModel):
    revision_number: int = Field(..., ge=1)
    target_stage: Literal["SCRIPT_REVIEW", "VOICE_AUDITION"] = "SCRIPT_REVIEW"


class BulkTransitionRequest(BaseModel):
    job_ids: list[uuid.UUID] = Field(..., min_length=1)
    action: Literal["approve", "reject", "defer"]
    explicit_approval: bool = False
    reason_or_note: str | None = None


class BulkTransitionItemResult(BaseModel):
    job_id: uuid.UUID
    stage: str | None = None
    error: str | None = None


class BulkTransitionResponse(BaseModel):
    succeeded: list[BulkTransitionItemResult]
    failed: list[BulkTransitionItemResult]


async def _fetch_workspace_jobs(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    stage: str | None = None,
    creator_id: uuid.UUID | None = None,
) -> list[PipelineJobOut]:
    stmt = (
        select(ProductionJob, Creator.handle, TopicSeed.title, TopicSeed.source_url, TopicSeed.source_type)
        .join(Creator, Creator.id == ProductionJob.creator_id)
        .join(TopicSeed, TopicSeed.id == ProductionJob.topic_seed_id)
        .where(ProductionJob.workspace_id == workspace_id)
    )
    if stage:
        stmt = stmt.where(ProductionJob.stage == stage)
    if creator_id:
        stmt = stmt.where(ProductionJob.creator_id == creator_id)

    stmt = stmt.order_by(ProductionJob.updated_at.desc(), ProductionJob.created_at.desc())
    rows = (await db.execute(stmt)).all()
    if not rows:
        return []

    job_ids = [job.id for job, _, _, _, _ in rows]

    cost_stmt = (
        select(TokenUsageLog.job_id, func.coalesce(func.sum(TokenUsageLog.cost_inr), Decimal("0")))
        .where(TokenUsageLog.job_id.in_(job_ids))
        .group_by(TokenUsageLog.job_id)
    )
    cost_map: dict[uuid.UUID, float] = {
        jid: float(total) for jid, total in (await db.execute(cost_stmt)).all() if jid is not None
    }

    rev_stmt = (
        select(ScriptRevision)
        .where(ScriptRevision.job_id.in_(job_ids))
        .order_by(ScriptRevision.revision_number.asc())
    )
    rev_map: dict[uuid.UUID, list[ScriptRevisionSummaryOut]] = {}
    for rev in (await db.execute(rev_stmt)).scalars().all():
        rev_map.setdefault(rev.job_id, []).append(
            ScriptRevisionSummaryOut(
                revision_number=rev.revision_number,
                hooks_count=len(rev.hooks or []),
                has_master_audio=bool(rev.master_audio_key),
                created_at=rev.created_at,
            )
        )

    return [
        PipelineJobOut(
            id=job.id,
            workspace_id=job.workspace_id,
            topic_seed_id=job.topic_seed_id,
            creator_id=job.creator_id,
            creator_handle=handle,
            topic_title=title,
            source_url=source_url,
            source_type=source_type,
            stage=job.stage,
            active_revision=job.active_revision,
            selected_hook_index=job.selected_hook_index,
            artifacts=job.artifacts or {},
            cost_inr=cost_map.get(job.id, 0.0),
            script_revisions=rev_map.get(job.id, []),
            created_at=job.created_at,
            updated_at=job.updated_at,
        )
        for job, handle, title, source_url, source_type in rows
    ]


async def _apply_transition(
    db: AsyncSession,
    job: ProductionJob,
    action: Literal["approve", "reject", "defer"],
    explicit_approval: bool = False,
    target_stage: str | None = None,
    selected_hook_index: int | None = None,
    reason_or_note: str | None = None,
    *,
    commit: bool = True,
) -> TransitionResponse:
    previous_stage = job.stage
    now = datetime.now(timezone.utc)

    if action == "defer":
        job.updated_at = now
        if commit:
            await db.commit()
            await db.refresh(job)
        return TransitionResponse(
            id=job.id,
            previous_stage=previous_stage,
            stage=job.stage,
            active_revision=job.active_revision,
            selected_hook_index=job.selected_hook_index,
            updated_at=job.updated_at,
        )

    if action == "reject":
        if previous_stage in TERMINAL_STAGES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot reject job in terminal stage '{previous_stage}'",
            )
        job.stage = "ARCHIVED_REJECTED"
        job.updated_at = now
        await record_preference_memory(
            db=db,
            job_id=job.id,
            creator_id=job.creator_id,
            stage=previous_stage,
            swipe_direction="left",
            reason_or_note=reason_or_note,
            commit=False,
        )
        if commit:
            await db.commit()
            await db.refresh(job)
        return TransitionResponse(
            id=job.id,
            previous_stage=previous_stage,
            stage=job.stage,
            active_revision=job.active_revision,
            selected_hook_index=job.selected_hook_index,
            updated_at=job.updated_at,
        )

    # action == "approve"
    if previous_stage not in NEXT_STAGE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot advance job from stage '{previous_stage}'",
        )

    next_stage = NEXT_STAGE[previous_stage]
    if target_stage is not None and target_stage != next_stage:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid stage transition from '{previous_stage}' to '{target_stage}' (expected '{next_stage}')",
        )

    # Zero-Dollar Gate: AVATAR_RENDERING requires STORYBOARD_VISUALS + explicit_approval=True
    if next_stage == "AVATAR_RENDERING":
        if previous_stage != "STORYBOARD_VISUALS" or not explicit_approval:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Zero-Dollar Gate: AVATAR_RENDERING requires stage == 'STORYBOARD_VISUALS' and explicit_approval=True",
            )

    if selected_hook_index is not None:
        job.selected_hook_index = selected_hook_index

    # Auto-skip already-executed steps up to the next pending user action
    # (never auto-skipping into the Zero-Dollar Paid Gate AVATAR_RENDERING).
    resolved_stage = next_stage
    if resolved_stage == "SCRIPT_REVIEW":
        has_rev = (
            await db.execute(
                select(ScriptRevision.id).where(ScriptRevision.job_id == job.id).limit(1)
            )
        ).scalar_one_or_none()
        if has_rev is not None:
            resolved_stage = "VOICE_AUDITION"
    if resolved_stage == "VOICE_AUDITION":
        artifacts = job.artifacts or {}
        if artifacts.get("audio_status") == "ready" and job.selected_hook_index is not None:
            resolved_stage = "STORYBOARD_VISUALS"

    job.stage = resolved_stage
    job.updated_at = now
    await record_preference_memory(
        db=db,
        job_id=job.id,
        creator_id=job.creator_id,
        stage=previous_stage,
        swipe_direction="right",
        reason_or_note=reason_or_note,
        commit=False,
    )
    if commit:
        await db.commit()
        await db.refresh(job)

    return TransitionResponse(
        id=job.id,
        previous_stage=previous_stage,
        stage=job.stage,
        active_revision=job.active_revision,
        selected_hook_index=job.selected_hook_index,
        updated_at=job.updated_at,
    )


@router.get("/jobs", response_model=list[PipelineJobOut])
async def list_pipeline_jobs(
    stage: str | None = Query(default=None),
    creator_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[PipelineJobOut]:
    """List all ProductionJobs in the active workspace with cost and revision summaries."""
    return await _fetch_workspace_jobs(db, auth.workspace_id, stage=stage, creator_id=creator_id)


@router.post("/jobs/{job_id}/transition", response_model=TransitionResponse)
async def transition_job(
    job_id: uuid.UUID,
    payload: TransitionRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TransitionResponse:
    """Transition a ProductionJob through the deterministic state machine."""
    job = (
        await db.execute(
            select(ProductionJob).where(
                ProductionJob.id == job_id,
                ProductionJob.workspace_id == auth.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")

    return await _apply_transition(
        db=db,
        job=job,
        action=payload.action,
        explicit_approval=payload.explicit_approval,
        target_stage=payload.target_stage,
        selected_hook_index=payload.selected_hook_index,
        reason_or_note=payload.reason_or_note,
        commit=True,
    )


@router.post("/jobs/{job_id}/rollback", response_model=TransitionResponse)
async def rollback_job_revision(
    job_id: uuid.UUID,
    payload: RollbackRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TransitionResponse:
    """Roll back active_revision to a target script_revisions version and reset stage safely."""
    job = (
        await db.execute(
            select(ProductionJob).where(
                ProductionJob.id == job_id,
                ProductionJob.workspace_id == auth.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")

    rev = (
        await db.execute(
            select(ScriptRevision).where(
                ScriptRevision.job_id == job.id,
                ScriptRevision.revision_number == payload.revision_number,
            )
        )
    ).scalar_one_or_none()
    if rev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ScriptRevision v{payload.revision_number} not found for job",
        )

    previous_stage = job.stage
    job.active_revision = payload.revision_number
    job.stage = payload.target_stage
    job.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(job)

    return TransitionResponse(
        id=job.id,
        previous_stage=previous_stage,
        stage=job.stage,
        active_revision=job.active_revision,
        selected_hook_index=job.selected_hook_index,
        updated_at=job.updated_at,
    )


@router.post("/jobs/bulk-transition", response_model=BulkTransitionResponse)
async def bulk_transition_jobs(
    payload: BulkTransitionRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> BulkTransitionResponse:
    """Bulk-transition multiple ProductionJobs while enforcing deterministic gate rules."""
    stmt = select(ProductionJob).where(
        ProductionJob.id.in_(payload.job_ids),
        ProductionJob.workspace_id == auth.workspace_id,
    )
    jobs_by_id = {j.id: j for j in (await db.execute(stmt)).scalars().all()}

    succeeded: list[BulkTransitionItemResult] = []
    failed: list[BulkTransitionItemResult] = []

    for jid in payload.job_ids:
        job = jobs_by_id.get(jid)
        if job is None:
            failed.append(BulkTransitionItemResult(job_id=jid, error="ProductionJob not found"))
            continue
        try:
            res = await _apply_transition(
                db=db,
                job=job,
                action=payload.action,
                explicit_approval=payload.explicit_approval,
                reason_or_note=payload.reason_or_note,
                commit=False,
            )
            succeeded.append(BulkTransitionItemResult(job_id=jid, stage=res.stage))
        except HTTPException as exc:
            failed.append(BulkTransitionItemResult(job_id=jid, error=str(exc.detail)))

    if succeeded:
        await db.commit()

    return BulkTransitionResponse(succeeded=succeeded, failed=failed)


@router.get("/creators/{creator_id}/memory")
async def get_creator_memory(
    creator_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return aggregated creator preference memory (approved hooks & rejection reasons)."""
    creator = (
        await db.execute(
            select(Creator).where(
                Creator.id == creator_id,
                Creator.workspace_id == auth.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if creator is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found")

    return await get_creator_memory_summary(db=db, creator_id=creator_id)


def _resolve_local_asset_path(storage_key: str) -> Path:
    """Safely resolve a storage_key under the local /data/tmp fallback directory."""
    clean_key = storage_key.lstrip("/")
    if not clean_key or ".." in Path(clean_key).parts:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage_key")

    base_dir = Path(os.environ.get("ASSET_LOCAL_DIR", "/data/tmp")).resolve()
    candidate = (base_dir / clean_key).resolve()
    if base_dir not in candidate.parents and candidate != base_dir:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage_key path")
    return candidate


@router.get("/assets/{storage_key:path}/download")
async def download_asset(
    storage_key: str,
    auth: AuthContext = Depends(get_auth_context),
) -> StreamingResponse:
    """Stream an asset from local /data/tmp fallback (or S3/MinIO) with attachment headers."""
    _ = auth  # Authenticated workspace access required
    asset_path = _resolve_local_asset_path(storage_key)

    if not asset_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    filename = asset_path.name
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

    def _file_iterator(path: Path, chunk_size: int = 65536):
        with path.open("rb") as f:
            while chunk := f.read(chunk_size):
                yield chunk

    return StreamingResponse(
        _file_iterator(asset_path),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/events")
async def stream_pipeline_events(
    request: Request,
    once: bool = Query(default=False),
    claims: tuple[uuid.UUID, uuid.UUID, str] = Depends(decode_token_claims),
) -> StreamingResponse:
    """Server-Sent Events (SSE) stream emitting live workspace job status snapshots without pinning DB connections."""
    _, workspace_id, _ = claims

    async def event_generator():
        from app.main import app as fastapi_app

        db_provider = fastapi_app.dependency_overrides.get(get_db, get_db)
        while True:
            async for session in db_provider():
                jobs = await _fetch_workspace_jobs(session, workspace_id)
                break
            payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "jobs": [
                    {
                        "id": str(j.id),
                        "stage": j.stage,
                        "active_revision": j.active_revision,
                        "selected_hook_index": j.selected_hook_index,
                        "creator_handle": j.creator_handle,
                        "topic_title": j.topic_title,
                        "cost_inr": j.cost_inr,
                        "updated_at": j.updated_at.isoformat(),
                    }
                    for j in jobs
                ],
            }
            yield f"event: snapshot\ndata: {json.dumps(payload)}\n\n"
            if once or await request.is_disconnected():
                break
            await asyncio.sleep(5.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.get("/notifications/stream")
async def stream_notifications(
    request: Request,
    claims: tuple[uuid.UUID, uuid.UUID, str] = Depends(decode_token_claims),
) -> StreamingResponse:
    """Stream realtime background job notifications without holding a DB pool connection."""
    _, workspace_id, _ = claims

    async def notif_generator():
        yield f"event: connected\ndata: {json.dumps({'status': 'connected'})}\n\n"
        gen = subscribe_notifications()
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    evt = await asyncio.wait_for(anext(gen), timeout=15.0)
                    if evt.get("workspace_id") == str(workspace_id):
                        yield f"event: notification\ndata: {json.dumps(evt)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            await gen.aclose()

    return StreamingResponse(
        notif_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pipeline_job(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a ProductionJob from the pipeline."""
    stmt = select(ProductionJob).where(
        ProductionJob.id == job_id,
        ProductionJob.workspace_id == auth.workspace_id,
    )
    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")
    await db.delete(job)
    await db.commit()
