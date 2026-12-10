import asyncio
import statistics
from typing import Any
from urllib.parse import urlparse

from yt_dlp import YoutubeDL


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
        seg in parsed.path.lower() for seg in ("/shorts", "/videos", "/streams", "/playlist")
    ):
        normalized = url.rstrip("/") + "/shorts"
        steps.append(f"Normalized YouTube channel URL to Shorts tab: {normalized}")
        return normalized, steps

    steps.append(f"Using target URL: {url}")
    return url, steps


def _fetch_channel_entries_sync(profile_url: str, sample_size: int) -> tuple[str, list[dict[str, Any]], list[str]]:
    target_url, steps = _normalize_profile_url(profile_url)
    if "instagram.com" in target_url.lower():
        raise ValueError(
            "Instagram profile scraping requires authenticated session cookies and is blocked anonymously. "
            "Use a YouTube channel/Shorts URL (e.g. https://www.youtube.com/@mkbhd/shorts) for Outlier Analysis, "
            "or paste a single Reel URL in Idea Intake (Direct Link Remix)."
        )

    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "playlistend": sample_size,
        "ignoreerrors": True,
    }
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(target_url, download=False) or {}

    entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]

    # If YouTube returned channel tabs (e.g. Videos/Shorts/Live), pick Shorts or Videos tab
    if entries and all(e.get("_type") in ("playlist", "url") and not e.get("view_count") for e in entries[:3]):
        tab = next((e for e in entries if "shorts" in str(e.get("url", "")).lower()), entries[0])
        tab_url = tab.get("url")
        if tab_url:
            steps.append(f"Resolved channel tab -> {tab_url}")
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(str(tab_url), download=False) or {}
            entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]

    # Fallback to /videos if /shorts was empty
    if not entries and target_url.endswith("/shorts"):
        fallback_url = target_url[: -len("/shorts")] + "/videos"
        steps.append(f"No Shorts found; falling back to {fallback_url}")
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(fallback_url, download=False) or {}
        entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]

    # Enrich missing view_count entries (capped to sample_size)
    enriched: list[dict[str, Any]] = []
    detail_opts = {"quiet": True, "no_warnings": True, "ignoreerrors": True}
    with YoutubeDL(detail_opts) as detail_ydl:
        for e in entries[:sample_size]:
            if e.get("view_count") is None and (e.get("url") or e.get("id")):
                vurl = e.get("url") or f"https://www.youtube.com/watch?v={e['id']}"
                full = detail_ydl.extract_info(str(vurl), download=False) or {}
                if full:
                    e = {**e, **full}
            enriched.append(e)

    handle = info.get("uploader_id") or info.get("channel") or info.get("title") or profile_url
    steps.append(f"Fetched {len(enriched)} uploads for {handle}")
    return str(handle), enriched, steps


async def analyze_creator_outliers(
    profile_url: str,
    sample_size: int = 20,
) -> dict[str, Any]:
    """Fetch last N uploads via yt-dlp, compute median views, and classify >=3x outliers."""
    fetched = await asyncio.to_thread(_fetch_channel_entries_sync, profile_url, sample_size)
    if len(fetched) == 2:
        handle, entries = fetched  # backwards-compatible with 2-tuple test mocks
        steps = [f"Fetched {len(entries)} uploads for {handle}"]
    else:
        handle, entries, steps = fetched

    if not entries:
        raise ValueError("No videos found for this creator profile URL.")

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
    steps.append(f"Classified {shortlisted} shortlisted outliers and {dropped} dropped videos")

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
