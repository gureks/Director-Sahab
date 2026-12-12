import asyncio
import os
import statistics
import uuid
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession
from yt_dlp import YoutubeDL

from app.core.config import settings
from app.services.llm_client import invoke_stateless_llm
from app.services.prompt_loader import load_prompt


def _normalize_profile_url(profile_url: str) -> tuple[str, list[str]]:
    """Normalize a creator URL (e.g. @handle -> /shorts) and record trace steps."""
    url = profile_url.strip()
    steps: list[str] = []
    parsed = urlparse(url)
    host = parsed.netloc.lower()

    if "instagram.com" in host:
        steps.append("Detected Instagram profile URL")
        return url, steps

    if ("youtube.com" in host or "youtu.be" in host) and not any(
        seg in parsed.path.lower() for seg in ("/shorts", "/streams", "/playlist")
    ):
        base = url.rstrip("/")
        if base.endswith("/videos"):
            base = base[: -len("/videos")]
        normalized = base + "/shorts"
        steps.append(f"Normalized YouTube URL to Shorts feed: {normalized}")
        return normalized, steps

    steps.append(f"Using Shorts target URL: {url}")
    return url, steps


def _fetch_channel_entries_sync(profile_url: str, sample_size: int) -> tuple[str, list[dict[str, Any]], list[str]]:
    target_url, steps = _normalize_profile_url(profile_url)
    is_ig = "instagram.com" in target_url.lower()
    cookies_path = settings.YTDLP_COOKIES_FILE.strip()
    has_cookies = bool(cookies_path and os.path.exists(cookies_path))

    if is_ig and not has_cookies:
        raise ValueError(
            "Instagram profile scraping requires session cookies (YTDLP_COOKIES_FILE in .env). "
            "Export Instagram cookies.txt via your browser, mount it in .env, or use a YouTube Shorts URL."
        )

    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "playlistend": sample_size,
        "ignoreerrors": True,
    }
    if has_cookies:
        opts["cookiefile"] = cookies_path
        steps.append("Loaded YTDLP_COOKIES_FILE for authenticated extraction")

    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(target_url, download=False) or {}

    entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]

    # Only recurse if yt-dlp returned channel playlist tabs (NOT individual _type == 'url' Shorts)
    if entries and all(e.get("_type") == "playlist" for e in entries[:3]):
        tab = next((e for e in entries if "shorts" in str(e.get("url", "")).lower()), entries[0])
        tab_url = tab.get("url")
        if tab_url:
            steps.append(f"Resolved Shorts tab -> {tab_url}")
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(str(tab_url), download=False) or {}
            entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]

    # Enrich missing view_count entries (capped to sample_size)
    enriched: list[dict[str, Any]] = []
    detail_opts: dict[str, Any] = {"quiet": True, "no_warnings": True, "ignoreerrors": True}
    if has_cookies:
        detail_opts["cookiefile"] = cookies_path

    with YoutubeDL(detail_opts) as detail_ydl:
        for e in entries[:sample_size]:
            if e.get("view_count") is None and (e.get("url") or e.get("id")):
                vurl = e.get("url") or f"https://www.youtube.com/shorts/{e['id']}"
                full = detail_ydl.extract_info(str(vurl), download=False) or {}
                if full:
                    e = {**e, **full}
            # Keep Shorts focus (<= 90s or /shorts/ URL or unknown duration from /shorts tab)
            dur = int(e.get("duration") or 0)
            url_str = str(e.get("url") or e.get("webpage_url") or "")
            if dur == 0 or dur <= 90 or "/shorts/" in url_str:
                enriched.append(e)

    handle = info.get("uploader_id") or info.get("channel") or info.get("title") or profile_url
    steps.append(f"Fetched {len(enriched)} Shorts for {handle}")
    return str(handle), enriched, steps


def _normalize_published_date(raw: Any) -> str | None:
    """Convert yt-dlp upload_date ('YYYYMMDD') or unix timestamp to ISO 'YYYY-MM-DD'."""
    if not raw:
        return None
    s = str(raw).strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    if s.isdigit():
        from datetime import datetime, timezone

        return datetime.fromtimestamp(int(s), tz=timezone.utc).strftime("%Y-%m-%d")
    return s


async def analyze_creator_outliers(
    profile_url: str,
    sample_size: int = 20,
    db: AsyncSession | None = None,
    workspace_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Fetch last N Shorts via yt-dlp, compute median views, and classify >=3x outliers."""
    fetched = await asyncio.to_thread(_fetch_channel_entries_sync, profile_url, sample_size)
    if len(fetched) == 2:
        handle, entries = fetched
        steps = [f"Fetched {len(entries)} Shorts for {handle}"]
    else:
        handle, entries, steps = fetched

    if not entries:
        raise ValueError("No Shorts found for this creator profile URL.")

    view_counts = [int(e.get("view_count") or 0) for e in entries]
    median_views = int(statistics.median(view_counts)) if view_counts else 0
    threshold_views = max(1, median_views * 3)
    steps.append(f"Computed median={median_views:,} views, 3x outlier threshold={threshold_views:,} views")

    analyzed_videos: list[dict[str, Any]] = []
    shortlisted = 0
    dropped = 0

    for entry in entries:
        views = int(entry.get("view_count") or 0)
        multiplier = round(views / median_views, 2) if median_views > 0 else 0.0
        title = str(entry.get("title") or "Untitled Short")
        vid_id = str(entry.get("id") or "")
        url = entry.get("url") or entry.get("webpage_url") or profile_url
        if vid_id and not str(url).startswith("http"):
            url = f"https://www.youtube.com/shorts/{vid_id}"

        embed_url = f"https://www.youtube.com/embed/{vid_id}" if vid_id and "youtube" in str(url).lower() else None
        duration_sec = int(entry.get("duration") or 0)
        is_outlier = views >= threshold_views

        if is_outlier:
            status = "shortlisted"
            drop_reason = None
            shortlisted += 1
        else:
            status = "dropped"
            drop_reason = f"{multiplier}x median views (below 3.0x outlier threshold of {threshold_views:,})"
            dropped += 1

        hook_formula = f"Short Hook Pattern: '{title[:70]}'"
        if is_outlier:
            outlier_prompt = load_prompt(
                "outlier_analysis",
                fallback=(
                    f"Analyze why this YouTube Short outperformed {handle}'s median views: "
                    f"{title} ({views:,} views, {multiplier}x median)."
                ),
                creator_handle=handle,
                video_title=title,
                views=f"{views:,}",
                median_views=f"{median_views:,}",
                outlier_ratio=multiplier,
            )
            summary = (
                f"Views: {views:,} ({multiplier}x median, {duration_sec}s). "
                "Outlier Short ready for Delta-Proof remix."
            )
            if db is not None and workspace_id is not None and settings.GEMINI_API_KEY and shortlisted <= 3:
                try:
                    llm_res = await invoke_stateless_llm(
                        db=db,
                        workspace_id=workspace_id,
                        step_name="outlier_analysis",
                        prompt=outlier_prompt,
                    )
                    llm_out = str(llm_res.get("output") or "").strip()
                    if llm_out:
                        summary = llm_out[:500]
                except Exception:
                    pass
        else:
            summary = (
                f"Views: {views:,} ({multiplier}x median, {duration_sec}s). "
                f"Dropped: {drop_reason}"
            )

        analyzed_videos.append(
            {
                "video_id": vid_id,
                "title": title,
                "url": str(url),
                "embed_url": embed_url,
                "views": views,
                "multiplier": multiplier,
                "duration_sec": duration_sec,
                "published_at": _normalize_published_date(entry.get("upload_date") or entry.get("timestamp")),
                "status": status,
                "drop_reason": drop_reason,
                "hook_formula": hook_formula,
                "summary": summary,
            }
        )

    analyzed_videos.sort(key=lambda v: v["views"], reverse=True)
    steps.append(f"Classified {shortlisted} shortlisted Shorts and {dropped} dropped Shorts")

    return {
        "creator_profile_url": profile_url,
        "creator_handle": handle,
        "sample_size": len(entries),
        "median_views": median_views,
        "threshold_views": threshold_views,
        "videos": analyzed_videos,
        "shortlisted_count": shortlisted,
        "dropped_count": dropped,
        "processing_steps": steps,
    }
