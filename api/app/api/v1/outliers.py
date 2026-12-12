import asyncio
import statistics
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import async_session_factory, get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import OutlierAnalysis
from app.schemas.seed import OutlierAnalysisOut, OutlierAnalyzeRequest
from app.services.auto_pipeline import publish_notification
from app.services.outliers import _normalize_published_date, analyze_creator_outliers

router = APIRouter(prefix="/outliers", tags=["outliers"])


@router.get("", response_model=list[OutlierAnalysisOut])
async def list_outlier_analyses(
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[OutlierAnalysisOut]:
    """List creator outlier analysis runs for the active workspace."""
    is_asc = sort_dir.lower() == "asc"
    order_expr = OutlierAnalysis.created_at.asc() if is_asc else OutlierAnalysis.created_at.desc()
    stmt = (
        select(OutlierAnalysis)
        .where(OutlierAnalysis.workspace_id == auth.workspace_id)
        .order_by(order_expr)
        .limit(50)
    )
    records = list((await db.execute(stmt)).scalars().all())
    results: list[OutlierAnalysisOut] = []
    for record in records:
        videos = [
            {
                **v,
                "published_at": _normalize_published_date(v.get("published_at")),
            }
            for v in (record.videos or [])
        ]
        if sort_by == "published_at":
            videos = sorted(
                videos,
                key=lambda v: str(v.get("published_at") or ""),
                reverse=not is_asc,
            )
        results.append(
            OutlierAnalysisOut(
                id=record.id,
                creator_profile_url=record.creator_profile_url,
                creator_handle=record.creator_handle,
                sample_size=record.sample_size,
                median_views=record.median_views,
                threshold_views=record.threshold_views,
                videos=videos,
                shortlisted_count=record.shortlisted_count,
                dropped_count=record.dropped_count,
                status=getattr(record, "status", "done"),
                error_message=getattr(record, "error_message", None),
                processing_steps=[],
                created_at=record.created_at,
            )
        )
    if sort_by == "published_at":
        results.sort(
            key=lambda r: (
                max((str(v.get("published_at") or "") for v in r.videos), default="")
                if not is_asc
                else min((str(v.get("published_at") or "99999999") for v in r.videos), default="99999999")
            ),
            reverse=not is_asc,
        )
    return results


async def _analyze_initial_background(analysis_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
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
            await publish_notification(
                workspace_id=workspace_id,
                level="info",
                title="Creator Analysis Started",
                message=f"Analyzing last {record.sample_size} Shorts for {record.creator_handle}...",
            )
            fresh = await analyze_creator_outliers(
                record.creator_profile_url,
                record.sample_size,
                db=db,
                workspace_id=workspace_id,
            )
            fresh.pop("processing_steps", None)
            record.creator_handle = fresh["creator_handle"]
            record.median_views = fresh["median_views"]
            record.threshold_views = fresh["threshold_views"]
            record.videos = fresh["videos"]
            record.shortlisted_count = fresh["shortlisted_count"]
            record.dropped_count = fresh["dropped_count"]
            record.status = "done"
            record.error_message = None
            await db.commit()
            await publish_notification(
                workspace_id=workspace_id,
                level="success",
                title="Creator Analysis Ready",
                message=f"{record.creator_handle}: {record.shortlisted_count} shortlisted, {record.dropped_count} dropped.",
            )
        except Exception as exc:
            record.status = "error"
            record.error_message = str(exc)
            await db.commit()
            await publish_notification(
                workspace_id=workspace_id,
                level="error",
                title="Creator Analysis Failed",
                message=str(exc),
            )


@router.post("/analyze", response_model=OutlierAnalysisOut, status_code=status.HTTP_201_CREATED)
async def run_outlier_analysis(
    payload: OutlierAnalyzeRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> OutlierAnalysisOut:
    """Analyze last 20 Shorts of a creator profile and persist shortlisted & dropped videos."""
    if payload.background:
        if "instagram.com" in payload.creator_profile_url.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Instagram profile scraping requires cookies (YTDLP_COOKIES_FILE).",
            )
        handle = payload.creator_profile_url.rstrip("/").split("/")[-1] or "@creator"
        if not handle.startswith("@"):
            handle = f"@{handle}"
        record = OutlierAnalysis(
            workspace_id=auth.workspace_id,
            creator_profile_url=payload.creator_profile_url,
            creator_handle=handle,
            sample_size=payload.sample_size,
            median_views=0,
            threshold_views=0,
            videos=[],
            shortlisted_count=0,
            dropped_count=0,
            status="running",
        )
        db.add(record)
        await db.commit()
        await db.refresh(record)
        asyncio.create_task(_analyze_initial_background(record.id, auth.workspace_id))
        return OutlierAnalysisOut(
            id=record.id,
            creator_profile_url=record.creator_profile_url,
            creator_handle=record.creator_handle,
            sample_size=record.sample_size,
            median_views=0,
            threshold_views=0,
            videos=[],
            shortlisted_count=0,
            dropped_count=0,
            status="running",
            error_message=None,
            processing_steps=["Queued for background YouTube Shorts analysis"],
            created_at=record.created_at,
        )

    try:
        result = await analyze_creator_outliers(
            payload.creator_profile_url,
            payload.sample_size,
            db=db,
            workspace_id=auth.workspace_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    processing_steps = result.pop("processing_steps", [])
    record = OutlierAnalysis(workspace_id=auth.workspace_id, status="done", **result)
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
        status="done",
        error_message=None,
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
            fresh = await analyze_creator_outliers(
                record.creator_profile_url,
                20,
                db=db,
                workspace_id=workspace_id,
            )
            fresh_by_key = {(v.get("video_id") or v.get("url")): v for v in fresh["videos"]}

            # Update metrics of already existing videos and append non-overlapping new ones
            merged_map: dict[str, dict] = {}
            for existing in (record.videos or []):
                k = existing.get("video_id") or existing.get("url")
                if k:
                    merged_map[k] = fresh_by_key.get(k, existing)
            new_count = 0
            for k, fv in fresh_by_key.items():
                if k and k not in merged_map:
                    merged_map[k] = fv
                    new_count += 1

            merged = list(merged_map.values())
            views = [int(v.get("views") or 0) for v in merged]
            median_views = int(statistics.median(views)) if views else 0
            threshold_views = max(1, median_views * 3)
            for v in merged:
                vw = int(v.get("views") or 0)
                mult = round(vw / median_views, 2) if median_views > 0 else 0.0
                v["multiplier"] = mult
                if vw >= threshold_views:
                    v["status"] = "shortlisted"
                    v["drop_reason"] = None
                else:
                    v["status"] = "dropped"
                    v["drop_reason"] = f"{mult}x median views (below 3.0x outlier threshold of {threshold_views:,})"

            shortlisted = sum(1 for v in merged if v.get("status") == "shortlisted")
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
                message=f"Updated {len(merged) - new_count} existing & appended {new_count} new Shorts.",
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
    """Re-poll creator Shorts in background, updating existing metrics and appending new Shorts."""
    stmt = select(OutlierAnalysis).where(
        OutlierAnalysis.id == analysis_id,
        OutlierAnalysis.workspace_id == auth.workspace_id,
    )
    if (await db.execute(stmt)).scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OutlierAnalysis not found")

    asyncio.create_task(_reanalyze_background(analysis_id, auth.workspace_id))
    return {"status": "queued", "analysis_id": str(analysis_id)}


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_outlier_analysis(
    analysis_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a Creator Outlier analysis record."""
    stmt = select(OutlierAnalysis).where(
        OutlierAnalysis.id == analysis_id,
        OutlierAnalysis.workspace_id == auth.workspace_id,
    )
    record = (await db.execute(stmt)).scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="OutlierAnalysis not found")
    await db.delete(record)
    await db.commit()
