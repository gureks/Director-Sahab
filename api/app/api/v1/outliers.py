from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import OutlierAnalysis
from app.schemas.seed import OutlierAnalysisOut, OutlierAnalyzeRequest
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
) -> OutlierAnalysis:
    """Analyze last 20 uploads of a creator profile and persist shortlisted & dropped videos."""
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
