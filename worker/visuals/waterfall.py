"""High-velocity micro-pacing & strict visual waterfall with Vision QA.

Enforces the 1-2s visual cut rule (no static hold > 2000ms) and resolves each
visual cut through either:
- Agentic HyperFrames / Remotion renderer (when a StyleSkill preset is active), or
- Strict photographic/live-capture waterfall:
  Unsplash -> Openverse -> Wikimedia/Internet Archive -> Playwright Live Screencapture
  (with highlight ring/box injection) -> 1080x960 dark blank-frame fallback.
"""

from __future__ import annotations

import math
import os
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from visuals.agentic_renderer import (
    ALL_STYLE_PRESETS,
    TARGET_HEIGHT,
    TARGET_WIDTH,
    extract_preset_name,
    render_agentic_segment,
)
from research.harvester import is_software_or_repo_url
from visuals.segment_processor import process_uploaded_segment
from visuals.vision_qa import SubprocessRunner, VisionQAResult, default_subprocess_runner, run_vision_qa

UNSPLASH_SEARCH_URL = "https://api.unsplash.com/search/photos"
OPENVERSE_SEARCH_URL = "https://api.openverse.org/v1/images/"
WIKIMEDIA_API_URL = "https://commons.wikimedia.org/w/api.php"
INTERNET_ARCHIVE_SEARCH_URL = "https://archive.org/advancedsearch.php"

PlaywrightCaptureFn = Callable[[str, str, Path], Awaitable[Path | bytes]]


@dataclass(frozen=True)
class WaterfallResolution:
    """Resolved visual asset for a single micro-paced sub-cut."""

    line_index: int
    sub_index: int
    start_ms: int
    end_ms: int
    source: str
    asset_type: str
    output_path: str
    width: int = TARGET_WIDTH
    height: int = TARGET_HEIGHT
    attempted_sources: list[str] = field(default_factory=list)
    rejected_reasons: dict[str, str] = field(default_factory=dict)


def subdivide_segment_for_micropacing(
    segment: dict[str, Any],
    max_hold_ms: int = 2000,
    min_hold_ms: int = 1000,
) -> list[dict[str, Any]]:
    """Subdivide any segment > max_hold_ms into 1000-2000ms visual sub-cuts."""
    start_ms = int(segment["start_ms"])
    end_ms = int(segment["end_ms"])
    duration_ms = max(0, end_ms - start_ms)

    if duration_ms <= max_hold_ms:
        copy = dict(segment)
        copy.setdefault("sub_index", 0)
        copy.setdefault("parent_line_index", segment.get("line_index", 0))
        return [copy]

    num_cuts = math.ceil(duration_ms / max_hold_ms)
    base_len = duration_ms // num_cuts
    remainder = duration_ms % num_cuts

    # Clamp safeguard: if base_len < min_hold_ms (only possible when duration_ms < num_cuts * min_hold_ms),
    # reduce num_cuts if duration_ms allows >= min_hold_ms per cut.
    if base_len < min_hold_ms and duration_ms >= min_hold_ms:
        num_cuts = max(1, duration_ms // min_hold_ms)
        if duration_ms / num_cuts > max_hold_ms:
            num_cuts = math.ceil(duration_ms / max_hold_ms)
        base_len = duration_ms // num_cuts
        remainder = duration_ms % num_cuts

    cuts: list[dict[str, Any]] = []
    cursor = start_ms
    for idx in range(num_cuts):
        cut_duration = base_len + (1 if idx < remainder else 0)
        cut_end = cursor + cut_duration
        cut = dict(segment)
        cut["start_ms"] = cursor
        cut["end_ms"] = cut_end
        cut["sub_index"] = idx
        cut["parent_line_index"] = segment.get("line_index", 0)
        cuts.append(cut)
        cursor = cut_end

    return cuts


def apply_micropacing(
    segments: list[dict[str, Any]],
    max_hold_ms: int = 2000,
    min_hold_ms: int = 1000,
) -> list[dict[str, Any]]:
    """Apply the 1-2s visual cut rule across all timeline segments."""
    paced: list[dict[str, Any]] = []
    for seg in segments:
        paced.extend(
            subdivide_segment_for_micropacing(
                seg, max_hold_ms=max_hold_ms, min_hold_ms=min_hold_ms
            )
        )
    return paced


def _has_style_skill_preset(segment: dict[str, Any]) -> bool:
    style_skill = segment.get("style_skill")
    motion_preset = str(segment.get("motion_preset") or "").strip().lower()
    if style_skill is not None:
        return True
    if motion_preset and motion_preset in ALL_STYLE_PRESETS:
        return True
    return bool(segment.get("applied_style_id"))


async def _fetch_unsplash_candidate(
    query: str,
    access_key: str,
    client: httpx.AsyncClient,
) -> bytes | None:
    if not access_key:
        return None
    resp = await client.get(
        UNSPLASH_SEARCH_URL,
        params={"query": query, "per_page": 1, "orientation": "portrait"},
        headers={"Authorization": f"Client-ID {access_key}"},
    )
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if not results:
        return None
    img_url = results[0].get("urls", {}).get("regular") or results[0].get("urls", {}).get("full")
    if not img_url:
        return None
    dl = await client.get(str(img_url))
    dl.raise_for_status()
    return dl.content


async def _fetch_openverse_candidate(
    query: str,
    client: httpx.AsyncClient,
) -> bytes | None:
    resp = await client.get(
        OPENVERSE_SEARCH_URL,
        params={"q": query, "page_size": 1},
    )
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if not results:
        return None
    img_url = results[0].get("url") or results[0].get("thumbnail")
    if not img_url:
        return None
    dl = await client.get(str(img_url))
    dl.raise_for_status()
    return dl.content


async def _fetch_wikimedia_or_archive_candidate(
    query: str,
    client: httpx.AsyncClient,
) -> bytes | None:
    # Try Wikimedia Commons first, then Internet Archive.
    wm_resp = await client.get(
        WIKIMEDIA_API_URL,
        params={
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 6,
            "gsrlimit": 1,
            "prop": "imageinfo",
            "iiprop": "url",
            "format": "json",
        },
    )
    if wm_resp.status_code == 200:
        pages = (wm_resp.json().get("query") or {}).get("pages") or {}
        for page in pages.values():
            info = (page.get("imageinfo") or [{}])[0]
            url = info.get("url")
            if url:
                dl = await client.get(str(url))
                dl.raise_for_status()
                return dl.content

    ia_resp = await client.get(
        INTERNET_ARCHIVE_SEARCH_URL,
        params={
            "q": f"{query} AND mediatype:image",
            "fl[]": "identifier",
            "rows": 1,
            "output": "json",
        },
    )
    if ia_resp.status_code == 200:
        docs = (ia_resp.json().get("response") or {}).get("docs") or []
        if docs:
            ident = docs[0].get("identifier")
            if ident:
                dl = await client.get(f"https://archive.org/services/img/{ident}")
                if dl.status_code == 200 and dl.content:
                    return dl.content

    return None


async def capture_playwright_highlighted_screenshot(
    target_url: str,
    highlight_text: str,
    output_path: Path,
) -> Path:
    """Capture 1080x960 live screenshot via Playwright, injecting a highlight ring/box."""
    from playwright.async_api import async_playwright  # type: ignore[import-not-found]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            page = await browser.new_page(viewport={"width": TARGET_WIDTH, "height": TARGET_HEIGHT})
            await page.goto(target_url, wait_until="domcontentloaded", timeout=15000)
            await page.evaluate(
                """(needle) => {
                    const terms = (needle || '').split(/\\s+/).filter(Boolean).slice(0, 4);
                    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
                    let target = null;
                    while (walker.nextNode()) {
                        const el = walker.currentNode;
                        const txt = (el.innerText || '').toLowerCase();
                        if (txt && terms.some(t => txt.includes(t.toLowerCase()))) {
                            target = el;
                            break;
                        }
                    }
                    const elToRing = target || document.querySelector('h1, p, article') || document.body;
                    if (elToRing) {
                        elToRing.style.border = '2px solid #F59E0B';
                        elToRing.style.background = 'rgba(245, 158, 11, 0.18)';
                        elToRing.style.borderRadius = '8px';
                        elToRing.scrollIntoView({ block: 'center', behavior: 'instant' });
                    }
                }""",
                highlight_text,
            )
            await page.screenshot(path=str(output_path))
        finally:
            await browser.close()
    return output_path


async def _create_blank_frame_mp4(
    output_path: Path,
    duration_ms: int,
    runner: SubprocessRunner,
) -> None:
    """Render a 1080x960 solid dark fallback frame MP4."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration_s = f"{max(0.1, duration_ms / 1000.0):.3f}"
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=0x0B0D14:s={TARGET_WIDTH}x{TARGET_HEIGHT}:r=30",
        "-t",
        duration_s,
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(output_path),
    ]
    rc, _, stderr = await runner(cmd)
    if rc != 0:
        raise RuntimeError(f"Blank frame fallback FFmpeg failed ({rc}): {stderr.decode(errors='replace')}")


def pick_semantic_style_for_dialogue(spoken_text: str) -> str:
    """Choose the best claude-animate-skill semantically for the spoken line when stock media fails."""
    lower = (spoken_text or "").lower()
    if any(k in lower for k in ("%", "percent", "ms", "tok/s", "benchmark", "latency", "cost", "gb", "vram", "times", "3x", "2x")):
        return "graph"
    if any(k in lower for k in ("map", "route", "country", "city", "region", "global", "server", "deploy")):
        return "map-route"
    if any(k in lower for k in ("architecture", "layer", "pipeline", "gpu", "cpu", "stack", "hardware", "kernel")):
        return "breakdown"
    if any(k in lower for k in ("user", "developer", "founder", "team", "people", "someone", "human")):
        return "stick-figure"
    if any(k in lower for k in ("what if", "imagine", "insane", "future", "world", "earth")):
        return "zachdfilms"
    return "minimal-graphics"


async def resolve_segment_visual(
    segment: dict[str, Any],
    output_dir: Path | str,
    unsplash_access_key: str | None = None,
    gemini_api_key: str | None = None,
    higgsfield_api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    runner: SubprocessRunner | None = None,
    playwright_capture_fn: PlaywrightCaptureFn | None = None,
    vision_qa_fn: Callable[..., Awaitable[VisionQAResult]] | None = None,
) -> WaterfallResolution:
    """Resolve a visual cut: ALWAYS run real media waterfall + Vision QA first, then wrap in StyleSkill if active."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    line_index = int(segment.get("line_index", 0))
    sub_index = int(segment.get("sub_index", 0))
    start_ms = int(segment["start_ms"])
    end_ms = int(segment["end_ms"])
    duration_ms = max(100, end_ms - start_ms)
    spoken_text = str(segment.get("spoken_text") or "")
    query = str(segment.get("visual_query") or spoken_text or "technology")
    target_url = str(segment.get("source_url") or segment.get("target_url") or "")
    out_mp4 = out_dir / f"seg_{line_index}_{sub_index}.mp4"
    exec_fn = runner or default_subprocess_runner
    qa_fn = vision_qa_fn or run_vision_qa

    has_skill = _has_style_skill_preset(segment)
    active_skill = segment.get("style_skill") or segment.get("motion_preset")
    skip_stock_photos = bool(segment.get("skip_stock_photos")) or is_software_or_repo_url(target_url)

    attempted: list[str] = []
    rejected: dict[str, str] = {}
    resolved_unsplash_key = (
        unsplash_access_key
        if unsplash_access_key is not None
        else os.getenv("UNSPLASH_ACCESS_KEY", "").strip()
    )

    resolved_media_path: Path | None = None
    resolved_source: str | None = None
    resolved_asset_type: str | None = None

    # 0. Pre-extracted source media asset if provided
    pre_media = segment.get("source_media_path")
    if pre_media and Path(str(pre_media)).is_file():
        attempted.append("source_media")
        resolved_media_path = Path(str(pre_media))
        resolved_source = "source_media"
        resolved_asset_type = "source_media"

    if resolved_media_path is None and skip_stock_photos:
        rejected["stock_photos"] = "suppressed_for_software_repo"

    if resolved_media_path is None and not skip_stock_photos:
        async with httpx.AsyncClient(timeout=15.0, transport=transport) as client:
            # Strict Waterfall: 1. Unsplash -> 2. Openverse -> 3. Wikimedia/Archive -> 4. Playwright
            tiers: list[tuple[str, str, Callable[[], Awaitable[bytes | Path | None]]]] = [
                (
                    "unsplash",
                    "stock_unsplash",
                    lambda: _fetch_unsplash_candidate(query, resolved_unsplash_key, client),
                ),
                (
                    "openverse",
                    "stock_openverse",
                    lambda: _fetch_openverse_candidate(query, client),
                ),
                (
                    "wikimedia_archive",
                    "source_media",
                    lambda: _fetch_wikimedia_or_archive_candidate(query, client),
                ),
            ]

            for tier_name, asset_type, fetcher in tiers:
                attempted.append(tier_name)
                try:
                    candidate = await fetcher()
                except Exception as exc:
                    rejected[tier_name] = f"fetch_error:{exc}"
                    continue

                if not candidate:
                    rejected[tier_name] = "no_results"
                    continue

                img_bytes = candidate.read_bytes() if isinstance(candidate, Path) else candidate
                qa_res = await qa_fn(
                    image_bytes=img_bytes,
                    spoken_text=spoken_text,
                    gemini_api_key=gemini_api_key,
                    runner=exec_fn,
                    transport=transport,
                )
                if not qa_res.passed:
                    rejected[tier_name] = qa_res.reason
                    continue

                saved_img = out_dir / f"raw_{line_index}_{sub_index}_{tier_name}.png"
                saved_img.write_bytes(img_bytes)
                resolved_media_path = saved_img
                resolved_source = tier_name
                resolved_asset_type = asset_type
                break

    # 4. Playwright Live Screencapture (with amber highlight ring)
    if resolved_media_path is None and target_url:
        attempted.append("playwright_live")
        capture_fn = playwright_capture_fn or capture_playwright_highlighted_screenshot
        try:
            shot_path = out_dir / f"pw_{line_index}_{sub_index}.png"
            captured = await capture_fn(target_url, spoken_text, shot_path)
            img_bytes = (
                captured
                if isinstance(captured, bytes)
                else (Path(captured).read_bytes() if Path(captured).exists() else b"")
            )
            qa_res = await qa_fn(
                image_bytes=img_bytes if img_bytes else None,
                media_path=captured if not img_bytes else None,
                spoken_text=spoken_text,
                gemini_api_key=gemini_api_key,
                runner=exec_fn,
                transport=transport,
            )
            if qa_res.passed:
                if isinstance(captured, bytes):
                    shot_path.write_bytes(captured)
                    resolved_media_path = shot_path
                elif isinstance(captured, Path):
                    resolved_media_path = captured
                resolved_source = "playwright_live"
                resolved_asset_type = "playwright_live"
            else:
                rejected["playwright_live"] = qa_res.reason
        except Exception as exc:
            rejected["playwright_live"] = f"capture_error:{exc}"

    if resolved_media_path is not None:
        if has_skill or segment.get("wrap_with_agentic"):
            chosen_skill = active_skill or pick_semantic_style_for_dialogue(spoken_text)
            render_res = await render_agentic_segment(
                spoken_text=spoken_text,
                style_skill=chosen_skill,
                duration_ms=duration_ms,
                output_path=out_mp4,
                higgsfield_api_key=higgsfield_api_key,
                runner=exec_fn,
                transport=transport,
                media_asset_path=resolved_media_path,
                gemini_api_key=gemini_api_key,
                vision_qa_fn=qa_fn,
                workspace_id=segment.get("workspace_id"),
                job_id=segment.get("job_id"),
                creator_id=segment.get("creator_id"),
            )
            return WaterfallResolution(
                line_index=line_index,
                sub_index=sub_index,
                start_ms=start_ms,
                end_ms=end_ms,
                source=f"{resolved_source}+{render_res.renderer}",
                asset_type=resolved_asset_type or "hyperframes",
                output_path=render_res.output_path,
                attempted_sources=attempted,
                rejected_reasons=rejected,
            )

        await process_uploaded_segment(
            input_path=resolved_media_path,
            output_path=out_mp4,
            duration_ms=duration_ms,
            is_image=resolved_media_path.suffix.lower() not in {".mp4", ".mov", ".webm", ".mkv"},
            runner=exec_fn,
        )
        return WaterfallResolution(
            line_index=line_index,
            sub_index=sub_index,
            start_ms=start_ms,
            end_ms=end_ms,
            source=resolved_source or "stock_openverse",
            asset_type=resolved_asset_type or "stock_openverse",
            output_path=str(out_mp4),
            attempted_sources=attempted,
            rejected_reasons=rejected,
        )

    # 5. Semantic Skill Fallback when no media asset passed QA and semantic fallback is enabled
    if has_skill or segment.get("enable_semantic_fallback"):
        semantic_skill = active_skill or pick_semantic_style_for_dialogue(spoken_text)
        attempted.append(f"semantic_skill:{extract_preset_name(semantic_skill)}")
        render_res = await render_agentic_segment(
            spoken_text=spoken_text,
            style_skill=semantic_skill,
            duration_ms=duration_ms,
            output_path=out_mp4,
            higgsfield_api_key=higgsfield_api_key,
            runner=exec_fn,
            transport=transport,
            gemini_api_key=gemini_api_key,
            vision_qa_fn=qa_fn,
        )
        return WaterfallResolution(
            line_index=line_index,
            sub_index=sub_index,
            start_ms=start_ms,
            end_ms=end_ms,
            source=f"semantic:{render_res.preset}",
            asset_type="hyperframes" if render_res.renderer != "remotion" else "remotion",
            output_path=render_res.output_path,
            attempted_sources=attempted,
            rejected_reasons=rejected,
        )

    # 6. Blank frame fallback (1080x960 solid dark frame)
    attempted.append("blank_fallback")
    await _create_blank_frame_mp4(out_mp4, duration_ms=duration_ms, runner=exec_fn)
    return WaterfallResolution(
        line_index=line_index,
        sub_index=sub_index,
        start_ms=start_ms,
        end_ms=end_ms,
        source="blank_fallback",
        asset_type="blank_fallback",
        output_path=str(out_mp4),
        attempted_sources=attempted,
        rejected_reasons=rejected,
    )
