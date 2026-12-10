import asyncio
import statistics
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import async_session_factory, get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import OutlierAnalysis
from app.schemas.seed import OutlierAnalysisOut, OutlierAnalyzeRequest
from app.services.auto_pipeline import publish_notification
from app.services.outliers import analyze_creator_outliers

router = APIRouter(prefix="/outliers", tags=["outliers"])


@router.get("", response_model=list[OutlierAnalysisOut])
async def list_outlier_analyses(
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[OutlierAnalysis]:
    """List creator outlier analysis runs for the active workspace."""
    stmt = (
        select(OutlierAnalysis)
        .where(OutlierAnalysis.workspace_id == auth.workspace_id)
        .order_by(OutlierAnalysis.created_at.desc())
        .limit(50)
    )
    return list((await db.execute(stmt)).scalars().all())


@router.post("/analyze", response_model=OutlierAnalysisOut, status_code=status.HTTP_201_CREATED)
async def run_outlier_analysis(
    payload: OutlierAnalyzeRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> OutlierAnalysisOut:
    """Analyze last 20 Shorts of a creator profile and persist shortlisted & dropped videos."""
    try:
        result = await analyze_creator_outliers(payload.creator_profile_url, payload.sample_size)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    processing_steps = result.pop("processing_steps", [])
    record = OutlierAnalysis(workspace_id=auth.workspace_id, **result)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return OutlierAnalysisOut(
        id=record.id,
        creator_profile_url=record.creator_profile_url,
        creator_handle=record.creator_handle,
        sample_size=record.sample_size,
        median_views=record.median_views,
        threshold_views=record.threshold_views,
        videos=record.videos,
        shortlisted_count=record.shortlisted_count,
        dropped_count=record.dropped_count,
        processing_steps=processing_steps,
        created_at=record.created_at,
    )


async def _reanalyze_background(analysis_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    async with async_session_factory() as db:
        record = (
            await db.execute(
                select(OutlierAnalysis).where(
                    OutlierAnalysis.id == analysis_id,
                    OutlierAnalysis.workspace_id == workspace_id,
                )
            )
        ).scalar_one_or_none()
        if record is None:
            return

        try:
            fresh = await analyze_creator_outliers(record.creator_profile_url, 20)
            existing_ids = {v.get("video_id") or v.get("url") for v in (record.videos or [])}
            new_videos = [
                v for v in fresh["videos"] if (v.get("video_id") or v.get("url")) not in existing_ids
            ]

            if new_videos:
                merged = list(record.videos or []) + new_videos
                views = [int(v.get("views") or 0) for v in merged]
                median_views = int(statistics.median(views)) if views else 0
                threshold_views = max(1, median_views * 3)
                shortlisted = sum(1 for v in merged if int(v.get("views") or 0) >= threshold_views)
                record.videos = sorted(merged, key=lambda v: v.get("views", 0), reverse=True)
                record.sample_size = len(merged)
                record.median_views = median_views
                record.threshold_views = threshold_views
                record.shortlisted_count = shortlisted
                record.dropped_count = len(merged) - shortlisted
                await db.commit()

            await publish_notification(
                workspace_id=workspace_id,
                level="success",
                title=f"Outlier Re-Poll ({record.creator_handle})",
                message=f"Appended {len(new_videos)} new non-overlapping Shorts.",
            )
        except Exception as exc:
            await publish_notification(
                workspace_id=workspace_id,
                level="error",
                title="Outlier Re-Poll Failed",
                message=str(exc),
            )


@router.post("/{analysis_id}/reanalyze", status_code=status.HTTP_202_ACCEPTED)
async def reanalyze_creator_outliers(
    analysis_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Re-poll creator Shorts in background and append non-overlapping videos."""
    stmt = select(OutlierAnalysis).where(
        OutlierAnalysis.id == analysis_id,
        OutlierAnalysis.workspace_id == auth.workspace_id,
    )
    if (await db.execute(stmt)).scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OutlierAnalysis not found")

    asyncio.create_task(_reanalyze_background(analysis_id, auth.workspace_id))
    return {"status": "queued", "analysis_id": str(analysis_id)}
