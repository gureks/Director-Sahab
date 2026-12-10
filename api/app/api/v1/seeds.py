import asyncio
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import Creator, FeedbackEvent, ProductionJob, ScriptRevision, TopicSeed
from app.schemas.seed import (
    HookApproveRequest,
    HookApproveResponse,
    JobDetailOut,
    JobUpdateRequest,
    ProductionJobOut,
    SeedIngestRequest,
    SeedIngestResponse,
    TopicSeedOut,
)
from app.services.auto_pipeline import (
    publish_notification,
    run_auto_pipeline_to_voice_audition,
    schedule_storyboard_visuals,
)
from app.services.ingestion import ingest_topic_seed_and_fanout
from app.services.memory_service import record_preference_memory

router = APIRouter(prefix="/seeds", tags=["seeds"])


@router.post("/ingest", response_model=SeedIngestResponse, status_code=status.HTTP_201_CREATED)
async def ingest_seed(
    payload: SeedIngestRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> SeedIngestResponse:
    """Ingest a TopicSeed once (with 48h Delta-Proof) and fan out per-creator ProductionJobs."""
    try:
        seed, jobs_with_handles = await ingest_topic_seed_and_fanout(
            db=db,
            workspace_id=auth.workspace_id,
            source_type=payload.source_type,
            url=payload.url,
            title=payload.title,
            raw_text=payload.raw_text,
            creator_ids=payload.creator_ids,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    job_ids = [job.id for job, _ in jobs_with_handles]
    if payload.run_in_background and job_ids:
        await publish_notification(
            workspace_id=auth.workspace_id,
            level="info",
            title="Remix Queued",
            message=f"Fanned out {len(job_ids)} job(s) for '{seed.title}'. Auto-advancing to Voice Audition...",
            job_id=job_ids[0],
            stage="IDEA_INBOX",
        )
        asyncio.create_task(run_auto_pipeline_to_voice_audition(job_ids, auth.workspace_id))

    return SeedIngestResponse(
        topic_seed=TopicSeedOut.model_validate(seed),
        jobs=[
            ProductionJobOut(
                id=job.id,
                workspace_id=job.workspace_id,
                topic_seed_id=job.topic_seed_id,
                creator_id=job.creator_id,
                creator_handle=handle,
                topic_title=seed.title,
                stage=job.stage,
                active_revision=job.active_revision,
                selected_hook_index=job.selected_hook_index,
                speech_rate_override=float(job.speech_rate_override) if job.speech_rate_override else None,
                artifacts=job.artifacts or {},
                created_at=job.created_at,
            )
            for job, handle in jobs_with_handles
        ],
    )


@router.get("/jobs", response_model=list[ProductionJobOut])
async def list_jobs(
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[ProductionJobOut]:
    """List production jobs in the active workspace."""
    stmt = (
        select(ProductionJob, Creator.handle, TopicSeed.title)
        .join(Creator, Creator.id == ProductionJob.creator_id)
        .join(TopicSeed, TopicSeed.id == ProductionJob.topic_seed_id)
        .where(ProductionJob.workspace_id == auth.workspace_id)
        .order_by(ProductionJob.created_at.desc())
        .limit(100)
    )
    rows = (await db.execute(stmt)).all()
    return [
        ProductionJobOut(
            id=job.id,
            workspace_id=job.workspace_id,
            topic_seed_id=job.topic_seed_id,
            creator_id=job.creator_id,
            creator_handle=handle,
            topic_title=title,
            stage=job.stage,
            active_revision=job.active_revision,
            selected_hook_index=job.selected_hook_index,
            created_at=job.created_at,
        )
        for job, handle, title in rows
    ]


@router.get("/jobs/{job_id}", response_model=JobDetailOut)
async def get_job_detail(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> JobDetailOut:
    """Return full ProductionJob detail including TopicSeed, ScriptRevisions, and FeedbackEvents."""
    stmt = (
        select(ProductionJob, Creator.handle, TopicSeed)
        .join(Creator, Creator.id == ProductionJob.creator_id)
        .join(TopicSeed, TopicSeed.id == ProductionJob.topic_seed_id)
        .where(ProductionJob.id == job_id, ProductionJob.workspace_id == auth.workspace_id)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")

    job, handle, seed = row
    revs = list(
        (
            await db.execute(
                select(ScriptRevision)
                .where(ScriptRevision.job_id == job.id)
                .order_by(ScriptRevision.revision_number.desc())
            )
        )
        .scalars()
        .all()
    )
    fbs = list(
        (
            await db.execute(
                select(FeedbackEvent)
                .where(FeedbackEvent.job_id == job.id)
                .order_by(FeedbackEvent.created_at.desc())
            )
        )
        .scalars()
        .all()
    )

    return JobDetailOut(
        job=ProductionJobOut(
            id=job.id,
            workspace_id=job.workspace_id,
            topic_seed_id=job.topic_seed_id,
            creator_id=job.creator_id,
            creator_handle=handle,
            topic_title=seed.title,
            stage=job.stage,
            active_revision=job.active_revision,
            selected_hook_index=job.selected_hook_index,
            speech_rate_override=float(job.speech_rate_override) if job.speech_rate_override else None,
            artifacts=job.artifacts or {},
            created_at=job.created_at,
        ),
        topic_seed=TopicSeedOut.model_validate(seed),
        revisions=[
            {
                "id": str(r.id),
                "revision_number": r.revision_number,
                "hooks": r.hooks,
                "body_display_text": r.body_display_text,
                "body_phonetic_text": r.body_phonetic_text,
                "created_at": r.created_at.isoformat(),
            }
            for r in revs
        ],
        feedback_events=[
            {
                "id": str(f.id),
                "stage": f.stage,
                "swipe_direction": f.swipe_direction,
                "raw_feedback": f.raw_feedback,
                "parsed_directives": f.parsed_directives,
                "created_at": f.created_at.isoformat(),
            }
            for f in fbs
        ],
    )


@router.patch("/jobs/{job_id}", response_model=ProductionJobOut)
async def update_job_details(
    job_id: uuid.UUID,
    payload: JobUpdateRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ProductionJobOut:
    """Edit job details (topic title, speech rate override, selected hook)."""
    stmt = (
        select(ProductionJob, Creator.handle, TopicSeed)
        .join(Creator, Creator.id == ProductionJob.creator_id)
        .join(TopicSeed, TopicSeed.id == ProductionJob.topic_seed_id)
        .where(ProductionJob.id == job_id, ProductionJob.workspace_id == auth.workspace_id)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")

    job, handle, seed = row
    if payload.topic_title is not None:
        seed.title = payload.topic_title.strip()
    if payload.speech_rate_override is not None:
        job.speech_rate_override = Decimal(str(payload.speech_rate_override))
    if payload.selected_hook_index is not None:
        job.selected_hook_index = payload.selected_hook_index

    await db.commit()
    await db.refresh(job)
    schedule_storyboard_visuals(job.id, auth.workspace_id)
    return ProductionJobOut(
        id=job.id,
        workspace_id=job.workspace_id,
        topic_seed_id=job.topic_seed_id,
        creator_id=job.creator_id,
        creator_handle=handle,
        topic_title=seed.title,
        stage=job.stage,
        active_revision=job.active_revision,
        selected_hook_index=job.selected_hook_index,
        speech_rate_override=float(job.speech_rate_override) if job.speech_rate_override else None,
        artifacts=job.artifacts or {},
        created_at=job.created_at,
    )


@router.post("/jobs/{job_id}/approve-hook", response_model=HookApproveResponse)
async def approve_hook_and_advance(
    job_id: uuid.UUID,
    payload: HookApproveRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> HookApproveResponse:
    """Approve winning hook (1, 2, or 3), stamp across revisions, advance, and return next_job_id."""
    stmt = (
        select(ProductionJob, Creator.handle, TopicSeed.title)
        .join(Creator, Creator.id == ProductionJob.creator_id)
        .join(TopicSeed, TopicSeed.id == ProductionJob.topic_seed_id)
        .where(ProductionJob.id == job_id, ProductionJob.workspace_id == auth.workspace_id)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")

    job, handle, title = row
    if (job.artifacts or {}).get("audio_status") in ("generating", "synthesizing", "error"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve hook before VoiceStudio audio generation succeeds.",
        )

    job.selected_hook_index = payload.hook_index
    job.stage = "STORYBOARD_VISUALS"

    # Stamp approved hook index across all script revisions for this job
    revs = list(
        (await db.execute(select(ScriptRevision).where(ScriptRevision.job_id == job.id))).scalars().all()
    )
    for r in revs:
        updated = []
        for idx, h in enumerate(r.hooks or [], start=1):
            updated.append({**h, "approved": idx == payload.hook_index})
        r.hooks = updated

    await record_preference_memory(
        db=db,
        job_id=job.id,
        creator_id=job.creator_id,
        stage="VOICE_AUDITION",
        swipe_direction="right",
        reason_or_note=f"Approved Hook {payload.hook_index}",
    )
    await db.commit()
    await db.refresh(job)
    schedule_storyboard_visuals(job.id, auth.workspace_id)

    next_job_stmt = (
        select(ProductionJob.id)
        .where(
            ProductionJob.workspace_id == auth.workspace_id,
            ProductionJob.id != job.id,
            ProductionJob.stage.in_(["VOICE_AUDITION", "SCRIPT_REVIEW", "IDEA_INBOX"]),
        )
        .order_by(ProductionJob.created_at.asc())
        .limit(1)
    )
    next_job_id = (await db.execute(next_job_stmt)).scalar_one_or_none()

    await publish_notification(
        workspace_id=auth.workspace_id,
        level="success",
        title="Hook Approved",
        message=f"{handle}: Hook {payload.hook_index} approved across revisions. Moved to Storyboard & Visuals.",
        job_id=job.id,
        stage=job.stage,
    )

    return HookApproveResponse(
        id=job.id,
        workspace_id=job.workspace_id,
        topic_seed_id=job.topic_seed_id,
        creator_id=job.creator_id,
        creator_handle=handle,
        topic_title=title,
        stage=job.stage,
        active_revision=job.active_revision,
        selected_hook_index=job.selected_hook_index,
        speech_rate_override=float(job.speech_rate_override) if job.speech_rate_override else None,
        artifacts=job.artifacts or {},
        created_at=job.created_at,
        next_job_id=next_job_id,
    )


@router.post("/jobs/{job_id}/auto-advance", status_code=status.HTTP_202_ACCEPTED)
async def trigger_auto_advance(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Trigger background auto-pipeline to Voice Audition for an existing job."""
    stmt = select(ProductionJob).where(
        ProductionJob.id == job_id,
        ProductionJob.workspace_id == auth.workspace_id,
    )
    if (await db.execute(stmt)).scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")

    asyncio.create_task(run_auto_pipeline_to_voice_audition([job_id], auth.workspace_id))
    return {"status": "queued", "job_id": str(job_id)}


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a ProductionJob and its revisions/feedback."""
    stmt = select(ProductionJob).where(
        ProductionJob.id == job_id,
        ProductionJob.workspace_id == auth.workspace_id,
    )
    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")
    await db.delete(job)
    await db.commit()
