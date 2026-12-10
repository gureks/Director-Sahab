import asyncio
import statistics
from typing import Any

from yt_dlp import YoutubeDL


def _fetch_channel_entries_sync(profile_url: str, sample_size: int) -> tuple[str, list[dict[str, Any]]]:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "playlistend": sample_size,
        "ignoreerrors": True,
    }
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(profile_url, download=False) or {}
    handle = info.get("uploader_id") or info.get("channel") or info.get("title") or profile_url
    entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]
    return str(handle), entries[:sample_size]


async def analyze_creator_outliers(
    profile_url: str,
    sample_size: int = 20,
) -> dict[str, Any]:
    """Fetch last N uploads via yt-dlp, compute median views, and classify >=3x outliers."""
    handle, entries = await asyncio.to_thread(_fetch_channel_entries_sync, profile_url, sample_size)
    if not entries:
        raise ValueError("No videos found for this creator profile URL.")

    view_counts = [int(e.get("view_count") or 0) for e in entries]
    median_views = int(statistics.median(view_counts)) if view_counts else 0
    threshold_views = max(1, median_views * 3)

    analyzed_videos: list[dict[str, Any]] = []
    shortlisted = 0
    dropped = 0

    for entry in entries:
        views = int(entry.get("view_count") or 0)
        multiplier = round(views / median_views, 2) if median_views > 0 else 0.0
        title = str(entry.get("title") or "Untitled Video")
        vid_id = str(entry.get("id") or "")
        url = entry.get("url") or entry.get("webpage_url") or profile_url
        if vid_id and not str(url).startswith("http"):
            url = f"https://www.youtube.com/watch?v={vid_id}"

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

        hook_formula = f"Curiosity/Contrast Hook: '{title[:65]}'"
        summary = (
            f"Views: {views:,} ({multiplier}x median). "
            + ("Outlier candidate ready for Delta-Proof remix." if is_outlier else f"Dropped: {drop_reason}")
        )

        analyzed_videos.append(
            {
                "video_id": vid_id,
                "title": title,
                "url": str(url),
                "views": views,
                "multiplier": multiplier,
                "duration_sec": duration_sec,
                "published_at": entry.get("upload_date"),
                "status": status,
                "drop_reason": drop_reason,
                "hook_formula": hook_formula,
                "summary": summary,
            }
        )

    analyzed_videos.sort(key=lambda v: v["views"], reverse=True)
    return {
        "creator_profile_url": profile_url,
        "creator_handle": handle,
        "sample_size": len(entries),
        "median_views": median_views,
        "threshold_views": threshold_views,
        "videos": analyzed_videos,
        "shortlisted_count": shortlisted,
        "dropped_count": dropped,
    }
