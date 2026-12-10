import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import FeedbackEvent, ProductionJob
from app.schemas.feedback import FeedbackEventOut, FeedbackRequest
from app.services.feedback_compiler import compile_and_apply_feedback

router = APIRouter(prefix="/jobs", tags=["feedback"])


@router.post("/{job_id}/feedback", response_model=FeedbackEventOut, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    job_id: uuid.UUID,
    payload: FeedbackRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> FeedbackEvent:
    """Compile natural-language feedback into deterministic creator/job mutations."""
    try:
        return await compile_and_apply_feedback(
            db=db,
            workspace_id=auth.workspace_id,
            job_id=job_id,
            raw_feedback=payload.raw_feedback,
            swipe_direction=payload.swipe_direction,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{job_id}/feedback", response_model=list[FeedbackEventOut])
async def list_job_feedback(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[FeedbackEvent]:
    """List feedback events for a ProductionJob."""
    job_stmt = select(ProductionJob).where(
        ProductionJob.id == job_id,
        ProductionJob.workspace_id == auth.workspace_id,
    )
    if (await db.execute(job_stmt)).scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")

    stmt = (
        select(FeedbackEvent)
        .where(FeedbackEvent.job_id == job_id)
        .order_by(FeedbackEvent.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())
