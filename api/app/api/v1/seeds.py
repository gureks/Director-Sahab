import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import Creator, FeedbackEvent, ProductionJob, ScriptRevision, TopicSeed
from app.schemas.seed import (
    JobDetailOut,
    ProductionJobOut,
    SeedIngestRequest,
    SeedIngestResponse,
    TopicSeedOut,
)
from app.services.ingestion import ingest_topic_seed_and_fanout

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
