import random
import uuid
from decimal import Decimal
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import Creator, ProductionJob, ScriptRevision, TokenUsageLog
from app.services.cost_ledger import get_usd_to_inr_rate, usd_to_inr

router = APIRouter(prefix="/jobs", tags=["heygen"])

REQUIRED_AVATAR_STAGE = "AVATAR_RENDERING"


class RenderAvatarRequest(BaseModel):
    explicit_approval: bool = False
    audio_url: str | None = None
    avatar_id: str | None = None
    resolution: str = "1080p"


class RenderAvatarResponse(BaseModel):
    job_id: uuid.UUID
    stage: str
    chosen_avatar_look: str
    heygen_video_id: str
    render_status: str
    estimated_cost_usd: float | None = None


class RenderStatusResponse(BaseModel):
    job_id: uuid.UUID
    stage: str
    chosen_avatar_look: str | None = None
    heygen_video_id: str | None = None
    render_status: str
    avatar_video_url: str | None = None
    avatar_storage_key: str | None = None
    final_video_key: str | None = None
    cost_inr: float = 0.0


def _choose_non_repeating_look(look_pool: list[Any], last_used_look: str | None) -> str:
    cleaned = [str(item).strip() for item in look_pool if str(item).strip()]
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Creator has no heygen_look_pool configured.",
        )
    if len(cleaned) >= 2 and last_used_look and last_used_look in cleaned:
        candidates = [look for look in cleaned if look != last_used_look]
    else:
        candidates = cleaned
    return random.choice(candidates)


async def _get_workspace_job(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
) -> ProductionJob:
    job = (
        await db.execute(
            select(ProductionJob).where(
                ProductionJob.id == job_id,
                ProductionJob.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


def _enforce_zero_dollar_gate(job: ProductionJob, explicit_approval: bool) -> None:
    """Hard Zero-Dollar Gate: blocks all HeyGen calls unless explicit_approval is True and stage == AVATAR_RENDERING."""
    if explicit_approval is not True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Zero-Dollar Gate: explicit_approval=true is required before calling HeyGen.",
        )
    if job.stage != REQUIRED_AVATAR_STAGE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Zero-Dollar Gate: job stage must be '{REQUIRED_AVATAR_STAGE}' (current: '{job.stage}').",
        )


async def _post_to_heygen(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()


async def _submit_heygen_avatar_iii(
    *,
    avatar_id: str,
    audio_url: str,
    resolution: str,
    stage: str,
    explicit_approval: bool,
) -> dict[str, Any]:
    """Submit an Avatar III render request to HeyGen. Never called unless gate checks pass."""
    if explicit_approval is not True or stage != REQUIRED_AVATAR_STAGE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Zero-Dollar Gate blocked HeyGen submission.",
        )
    api_key = settings.HEYGEN_API_KEY.strip()
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="HEYGEN_API_KEY is not configured.",
        )

    payload = {
        "engine": {"type": "avatar_iii"},
        "avatar_id": avatar_id,
        "audio_url": audio_url,
        "resolution": resolution,
    }
    headers = {
        "X-Api-Key": api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    return await _post_to_heygen(settings.HEYGEN_API_URL, payload, headers)


async def _log_heygen_render_cost(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
    duration_sec: float,
) -> TokenUsageLog:
    fx_rate = await get_usd_to_inr_rate()
    cost_usd = (
        Decimal(str(max(0.0, duration_sec))) * Decimal(str(settings.HEYGEN_COST_PER_SEC_USD))
    ).quantize(Decimal("0.0001"))
    cost_inr = usd_to_inr(cost_usd, fx_rate)

    entry = TokenUsageLog(
        workspace_id=workspace_id,
        job_id=job_id,
        step_name="heygen_avatar_render",
        model_name="heygen-avatar-iii",
        input_tokens=int(round(max(0.0, duration_sec))),
        output_tokens=0,
        cost_inr=cost_inr,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry


@router.post("/{job_id}/render-avatar", response_model=RenderAvatarResponse)
async def trigger_render_avatar(
    job_id: uuid.UUID,
    body: RenderAvatarRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> RenderAvatarResponse:
    """Trigger paid HeyGen Avatar III rendering behind the Hard Zero-Dollar Gate."""
    job = await _get_workspace_job(db, auth.workspace_id, job_id)
    _enforce_zero_dollar_gate(job, body.explicit_approval)

    creator = (
        await db.execute(select(Creator).where(Creator.id == job.creator_id))
    ).scalar_one_or_none()
    if creator is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found")

    if body.avatar_id and body.avatar_id.strip():
        chosen_look = body.avatar_id.strip()
        creator.last_used_look = chosen_look
        job.chosen_avatar_look = chosen_look
    else:
        chosen_look = _choose_non_repeating_look(creator.heygen_look_pool or [], creator.last_used_look)
        creator.last_used_look = chosen_look
        job.chosen_avatar_look = chosen_look

    audio_url = body.audio_url
    if not audio_url:
        artifacts = dict(job.artifacts or {})
        audio_url = artifacts.get("master_audio_url") or artifacts.get("master_audio_key")
    if not audio_url:
        rev = (
            await db.execute(
                select(ScriptRevision).where(
                    ScriptRevision.job_id == job.id,
                    ScriptRevision.revision_number == job.active_revision,
                )
            )
        ).scalar_one_or_none()
        if rev is not None and rev.master_audio_key:
            audio_url = rev.master_audio_key
    if not audio_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No audio_url or master_audio_key available for HeyGen avatar render.",
        )

    heygen_resp = await _submit_heygen_avatar_iii(
        avatar_id=chosen_look,
        audio_url=audio_url,
        resolution=body.resolution,
        stage=job.stage,
        explicit_approval=body.explicit_approval,
    )
    video_id = str(
        heygen_resp.get("video_id")
        or (heygen_resp.get("data") or {}).get("video_id")
        or ""
    )
    if not video_id:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="HeyGen API response did not include video_id.",
        )

    artifacts = dict(job.artifacts or {})
    artifacts["heygen_video_id"] = video_id
    artifacts["heygen_status"] = "processing"
    artifacts["chosen_avatar_look"] = chosen_look
    job.artifacts = artifacts

    db.add(creator)
    db.add(job)
    await db.commit()
    await db.refresh(job)

    duration_val = heygen_resp.get("duration") or (heygen_resp.get("data") or {}).get("duration")
    estimated_cost_usd: float | None = None
    if isinstance(duration_val, (int, float)) and duration_val > 0:
        await _log_heygen_render_cost(
            db=db,
            workspace_id=auth.workspace_id,
            job_id=job.id,
            duration_sec=float(duration_val),
        )
        estimated_cost_usd = float(
            (Decimal(str(duration_val)) * Decimal(str(settings.HEYGEN_COST_PER_SEC_USD))).quantize(
                Decimal("0.0001")
            )
        )

    return RenderAvatarResponse(
        job_id=job.id,
        stage=job.stage,
        chosen_avatar_look=chosen_look,
        heygen_video_id=video_id,
        render_status="processing",
        estimated_cost_usd=estimated_cost_usd,
    )


@router.get("/{job_id}/render-status", response_model=RenderStatusResponse)
async def get_render_status(
    job_id: uuid.UUID,
    refresh: bool = Query(default=False),
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> RenderStatusResponse:
    """Return HeyGen avatar render status and final compositor artifacts for a job."""
    job = await _get_workspace_job(db, auth.workspace_id, job_id)
    artifacts = dict(job.artifacts or {})
    video_id = artifacts.get("heygen_video_id")

    if refresh and video_id and job.stage == REQUIRED_AVATAR_STAGE and settings.HEYGEN_API_KEY.strip():
        status_url = f"{settings.HEYGEN_API_URL.rstrip('/')}/{video_id}"
        headers = {"X-Api-Key": settings.HEYGEN_API_KEY.strip(), "Accept": "application/json"}
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(status_url, headers=headers)
            resp.raise_for_status()
            body = resp.json()
        data = body.get("data") if isinstance(body.get("data"), dict) else body
        remote_status = str(data.get("status", artifacts.get("heygen_status", "processing"))).lower()
        artifacts["heygen_status"] = remote_status
        if data.get("video_url"):
            artifacts["avatar_video_url"] = data["video_url"]
        duration_val = data.get("duration") or data.get("duration_sec")
        if remote_status in {"completed", "done", "succeeded"} and not artifacts.get("heygen_cost_logged"):
            if isinstance(duration_val, (int, float)) and duration_val > 0:
                await _log_heygen_render_cost(
                    db=db,
                    workspace_id=auth.workspace_id,
                    job_id=job.id,
                    duration_sec=float(duration_val),
                )
                artifacts["heygen_cost_logged"] = True
        job.artifacts = artifacts
        db.add(job)
        await db.commit()
        await db.refresh(job)

    total_cost_inr = (
        await db.execute(
            select(func.coalesce(func.sum(TokenUsageLog.cost_inr), 0)).where(
                TokenUsageLog.job_id == job.id,
                TokenUsageLog.step_name == "heygen_avatar_render",
            )
        )
    ).scalar_one()

    return RenderStatusResponse(
        job_id=job.id,
        stage=job.stage,
        chosen_avatar_look=job.chosen_avatar_look,
        heygen_video_id=artifacts.get("heygen_video_id"),
        render_status=str(artifacts.get("heygen_status") or "not_started"),
        avatar_video_url=artifacts.get("avatar_video_url"),
        avatar_storage_key=artifacts.get("avatar_storage_key"),
        final_video_key=artifacts.get("final_video_key"),
        cost_inr=float(total_cost_inr or 0),
    )
