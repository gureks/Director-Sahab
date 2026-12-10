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
from app.models.tables import ProductionJob, TimelineSegment, TopicSeed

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
    return seg
