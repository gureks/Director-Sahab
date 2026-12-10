import os
import re
import uuid
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import ProductionJob, ScriptRevision, TimelineSegment, TopicSeed
from app.services.auto_pipeline import compile_job_preview_mp4, schedule_storyboard_visuals

router = APIRouter(prefix="/jobs", tags=["segments"])

ASSETS_ROOT = Path(os.getenv("LOCAL_ASSETS_DIR", "/data/tmp"))


class SegmentOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    revision_number: int
    line_index: int
    spoken_text: str
    start_ms: int
    end_ms: int
    asset_type: str
    asset_storage_key: str
    applied_style_id: uuid.UUID | None
    motion_preset: str

    model_config = {"from_attributes": True}


class SegmentUpdateRequest(BaseModel):
    spoken_text: str | None = None
    applied_style_id: uuid.UUID | None = None
    motion_preset: str | None = None
    asset_type: str | None = None
    asset_storage_key: str | None = None


class AlternativeCandidate(BaseModel):
    id: str
    source: str
    title: str
    preview_url: str
    download_url: str | None = None
    asset_type: str


class SwapAlternativeRequest(BaseModel):
    asset_type: str = Field(..., pattern="^(source_media|playwright_live|stock_openverse|hyperframes|user_upload)$")
    asset_storage_key: str = Field(..., min_length=1)


async def _get_job_or_404(db: AsyncSession, workspace_id: uuid.UUID, job_id: uuid.UUID) -> ProductionJob:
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


@router.get("/{job_id}/segments", response_model=list[SegmentOut])
async def list_job_segments(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[TimelineSegment]:
    """List timestamped timeline segments for the active revision of a ProductionJob."""
    job = await _get_job_or_404(db, auth.workspace_id, job_id)
    stmt = (
        select(TimelineSegment)
        .where(
            TimelineSegment.job_id == job.id,
            TimelineSegment.revision_number == job.active_revision,
        )
        .order_by(TimelineSegment.line_index.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


@router.patch("/{job_id}/segments/{line_index}", response_model=SegmentOut)
async def update_job_segment(
    job_id: uuid.UUID,
    line_index: int,
    payload: SegmentUpdateRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TimelineSegment:
    """Update spoken dialogue, style skill, motion preset, or visual asset on a segment."""
    job = await _get_job_or_404(db, auth.workspace_id, job_id)
    seg = (
        await db.execute(
            select(TimelineSegment).where(
                TimelineSegment.job_id == job.id,
                TimelineSegment.revision_number == job.active_revision,
                TimelineSegment.line_index == line_index,
            )
        )
    ).scalar_one_or_none()
    if seg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Segment not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(seg, field, value)

    await db.commit()
    await db.refresh(seg)
    return seg


@router.get("/{job_id}/segments/{line_index}/alternatives", response_model=list[AlternativeCandidate])
async def get_segment_alternatives(
    job_id: uuid.UUID,
    line_index: int,
    q: str | None = None,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[AlternativeCandidate]:
    """Fetch alternative scenes & images (shared_media_assets, Unsplash, Openverse) for a segment."""
    job = await _get_job_or_404(db, auth.workspace_id, job_id)
    seg = (
        await db.execute(
            select(TimelineSegment).where(
                TimelineSegment.job_id == job.id,
                TimelineSegment.revision_number == job.active_revision,
                TimelineSegment.line_index == line_index,
            )
        )
    ).scalar_one_or_none()
    seed = (
        await db.execute(select(TopicSeed).where(TopicSeed.id == job.topic_seed_id))
    ).scalar_one_or_none()

    query = (q or (seg.spoken_text if seg else "") or (seed.title if seed else "technology")).strip()
    keywords = " ".join(re.findall(r"[A-Za-z0-9]{3,}", query)[:5]) or "technology"

    candidates: list[AlternativeCandidate] = []
    if seed and isinstance(seed.shared_media_assets, list):
        for idx, item in enumerate(seed.shared_media_assets):
            if isinstance(item, dict) and item.get("storage_key"):
                candidates.append(
                    AlternativeCandidate(
                        id=f"seed-{idx}",
                        source="source_media",
                        title=str(item.get("label") or f"Source Asset {idx + 1}"),
                        preview_url=f"/api/assets/{item['storage_key']}",
                        download_url=str(item["storage_key"]),
                        asset_type="source_media",
                    )
                )

    async with httpx.AsyncClient(timeout=8.0) as client:
        if settings.UNSPLASH_ACCESS_KEY:
            try:
                r = await client.get(
                    "https://api.unsplash.com/search/photos",
                    params={"query": keywords, "per_page": 4, "orientation": "portrait"},
                    headers={"Authorization": f"Client-ID {settings.UNSPLASH_ACCESS_KEY}"},
                )
                if r.status_code == 200:
                    for item in r.json().get("results", []):
                        url = item.get("urls", {}).get("regular") or item.get("urls", {}).get("small")
                        if url:
                            candidates.append(
                                AlternativeCandidate(
                                    id=f"unsplash-{item.get('id')}",
                                    source="unsplash",
                                    title=str(item.get("alt_description") or keywords),
                                    preview_url=url,
                                    download_url=url,
                                    asset_type="stock_openverse",
                                )
                            )
            except Exception:
                pass

        try:
            r = await client.get(
                "https://api.openverse.org/v1/images/",
                params={"q": keywords, "page_size": 4},
            )
            if r.status_code == 200:
                for item in r.json().get("results", []):
                    url = item.get("url")
                    thumb = item.get("thumbnail") or url
                    if url:
                        candidates.append(
                            AlternativeCandidate(
                                id=f"openverse-{item.get('id')}",
                                source="openverse",
                                title=str(item.get("title") or keywords),
                                preview_url=thumb,
                                download_url=url,
                                asset_type="stock_openverse",
                            )
                        )
        except Exception:
            pass

    return candidates


@router.post("/{job_id}/segments/{line_index}/upload", response_model=SegmentOut)
async def upload_segment_clip(
    job_id: uuid.UUID,
    line_index: int,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TimelineSegment:
    """Upload a custom video/image override for a specific timeline segment (PRD §3.5)."""
    job = await _get_job_or_404(db, auth.workspace_id, job_id)
    seg = (
        await db.execute(
            select(TimelineSegment).where(
                TimelineSegment.job_id == job.id,
                TimelineSegment.revision_number == job.active_revision,
                TimelineSegment.line_index == line_index,
            )
        )
    ).scalar_one_or_none()
    if seg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Segment not found")

    ext = Path(file.filename or "clip.mp4").suffix.lower() or ".mp4"
    storage_key = f"uploads/{job.id}/seg_{line_index}_{uuid.uuid4().hex[:8]}{ext}"
    dest = ASSETS_ROOT / storage_key
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(await file.read())

    seg.asset_type = "user_upload"
    seg.asset_storage_key = storage_key
    await db.commit()
    await db.refresh(seg)

    all_segs = list(
        (
            await db.execute(
                select(TimelineSegment)
                .where(
                    TimelineSegment.job_id == job.id,
                    TimelineSegment.revision_number == job.active_revision,
                )
                .order_by(TimelineSegment.line_index.asc())
            )
        )
        .scalars()
        .all()
    )
    rev = (
        await db.execute(
            select(ScriptRevision).where(
                ScriptRevision.job_id == job.id,
                ScriptRevision.revision_number == job.active_revision,
            )
        )
    ).scalar_one_or_none()
    compiled = compile_job_preview_mp4(
        job.id,
        job.active_revision,
        [s.asset_storage_key for s in all_segs],
        rev.master_audio_key if rev else None,
    )
    if compiled:
        job.artifacts = {**(job.artifacts or {}), "compiled_preview_key": compiled, "top_preview_key": compiled}
        await db.commit()
    return seg


@router.post("/{job_id}/regenerate-visuals")
async def regenerate_job_visuals(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Trigger background storyboard & visual rendering for a job."""
    job = await _get_job_or_404(db, auth.workspace_id, job_id)
    schedule_storyboard_visuals(job.id, auth.workspace_id)
    return {"status": "scheduled", "job_id": str(job.id)}


@router.get("/{job_id}/assets")
async def list_job_extracted_and_visual_assets(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return all extracted seed assets & segment visuals with in-use status, keywords, and timestamps."""
    job = await _get_job_or_404(db, auth.workspace_id, job_id)
    seed = (
        await db.execute(select(TopicSeed).where(TopicSeed.id == job.topic_seed_id))
    ).scalar_one_or_none()
    segs = list(
        (
            await db.execute(
                select(TimelineSegment)
                .where(
                    TimelineSegment.job_id == job.id,
                    TimelineSegment.revision_number == job.active_revision,
                )
                .order_by(TimelineSegment.line_index.asc())
            )
        )
        .scalars()
        .all()
    )

    def _fmt(ms: int) -> str:
        s = ms / 1000.0
        return f"00:{s:05.2f}"

    usage_by_key: dict[str, list[str]] = {}
    for s in segs:
        usage_by_key.setdefault(s.asset_storage_key, []).append(f"{_fmt(s.start_ms)} - {_fmt(s.end_ms)}")

    assets_map: dict[str, dict[str, Any]] = {}
    if seed and isinstance(seed.shared_media_assets, list):
        for idx, item in enumerate(seed.shared_media_assets):
            if not isinstance(item, dict):
                continue
            key = str(item.get("storage_key") or item.get("url") or f"seed-{idx}")
            assets_map[key] = {
                "storage_key": key,
                "source": str(item.get("source") or "source_media"),
                "search_keyword": str(item.get("keyword") or seed.title[:40]),
                "metadata": item.get("metadata") or {"label": item.get("label", "Extracted Source Media")},
                "in_use": key in usage_by_key,
                "used_at_timestamps": usage_by_key.get(key, []),
            }

    for s in segs:
        kw = " ".join(re.findall(r"[A-Za-z0-9]{3,}", s.spoken_text)[:3]) or "visual"
        if s.asset_storage_key not in assets_map:
            assets_map[s.asset_storage_key] = {
                "storage_key": s.asset_storage_key,
                "source": s.asset_type,
                "search_keyword": kw,
                "metadata": {"motion_preset": s.motion_preset, "line_index": s.line_index},
                "in_use": True,
                "used_at_timestamps": usage_by_key.get(s.asset_storage_key, []),
            }
        else:
            assets_map[s.asset_storage_key]["in_use"] = True
            assets_map[s.asset_storage_key]["used_at_timestamps"] = usage_by_key.get(s.asset_storage_key, [])

    return list(assets_map.values())
