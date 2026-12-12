"""ARQ task for running micro-paced media waterfall + agentic HyperFrames/Remotion storyboard rendering."""

from __future__ import annotations

import asyncio
import os
import subprocess
from pathlib import Path
from typing import Any

from research.harvester import harvest_source_assets, is_software_or_repo_url
from visuals.waterfall import apply_micropacing, resolve_segment_visual


def probe_audio_duration_ms(audio_path: Path | None) -> int | None:
    """Return exact audio duration in milliseconds using ffprobe, or None if unavailable."""
    if audio_path is None or not audio_path.is_file():
        return None
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    try:
        secs = float((proc.stdout or "").strip())
        return max(100, round(secs * 1000))
    except (TypeError, ValueError):
        return None


def clamp_segments_to_duration(
    segments: list[dict[str, Any]],
    target_duration_ms: int,
) -> list[dict[str, Any]]:
    """Scale/clamp segment [start_ms, end_ms] windows so total duration equals target_duration_ms."""
    if not segments or target_duration_ms <= 0:
        return list(segments)

    total_raw = sum(max(100, int(s.get("end_ms", 0)) - int(s.get("start_ms", 0))) for s in segments)
    if total_raw <= 0:
        total_raw = len(segments) * 1500

    scale = target_duration_ms / float(total_raw)
    adjusted: list[dict[str, Any]] = []
    cursor = 0
    for idx, seg in enumerate(segments):
        orig_dur = max(100, int(seg.get("end_ms", 0)) - int(seg.get("start_ms", 0)))
        if idx == len(segments) - 1:
            new_end = target_duration_ms
        else:
            new_dur = max(300, round(orig_dur * scale))
            remaining_min = (len(segments) - 1 - idx) * 300
            new_end = min(cursor + new_dur, max(cursor + 300, target_duration_ms - remaining_min))
        copy = dict(seg)
        copy["start_ms"] = cursor
        copy["end_ms"] = max(cursor + 100, new_end)
        adjusted.append(copy)
        cursor = copy["end_ms"]
    return adjusted


def _compile_preview(
    segment_paths: list[Path],
    master_audio: Path | None,
    out_mp4: Path,
    target_duration_ms: int | None = None,
) -> bool:
    existing = [p for p in segment_paths if p.is_file() and p.stat().st_size > 0]
    if not existing:
        return False
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    norm_paths: list[Path] = []
    for idx, p in enumerate(existing):
        norm_p = out_mp4.parent / f"_norm30_{idx}.mp4"
        n_proc = subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(p),
                "-r", "30", "-video_track_timescale", "30000",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(norm_p),
            ],
            capture_output=True,
            text=True,
        )
        if n_proc.returncode == 0 and norm_p.is_file():
            norm_paths.append(norm_p)
    if not norm_paths:
        return False

    concat_file = out_mp4.parent / "_concat_worker_preview.txt"
    concat_file.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_paths), encoding="utf-8")

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file)]
    if master_audio is not None and master_audio.is_file():
        cmd.extend(["-i", str(master_audio), "-r", "30", "-vsync", "cfr", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"])
    else:
        cmd.extend(["-r", "30", "-vsync", "cfr", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an"])
    if target_duration_ms is not None and target_duration_ms > 0:
        cmd.extend(["-t", f"{target_duration_ms / 1000.0:.3f}"])
    cmd.extend(["-movflags", "+faststart", str(out_mp4)])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode == 0 and out_mp4.is_file()


async def render_storyboard_visuals_task(
    ctx: dict[str, Any],
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Run micro-pacing -> 3-stage source harvest + waterfall + Vision QA -> agentic render -> clamped MP4."""
    _ = ctx
    if payload.get("workspace_id"):
        os.environ["_CURRENT_WORKSPACE_ID"] = str(payload["workspace_id"])
    if payload.get("job_id"):
        os.environ["_CURRENT_JOB_ID"] = str(payload["job_id"])
    if payload.get("creator_id"):
        os.environ["_CURRENT_CREATOR_ID"] = str(payload["creator_id"])
    out_dir = Path(payload["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    master_audio = Path(payload["master_audio_path"]) if payload.get("master_audio_path") else None
    approved_audio_ms = probe_audio_duration_ms(master_audio)
    target_duration_ms = (approved_audio_ms + 300) if approved_audio_ms else None

    raw_segments = list(payload.get("segments") or [])
    if target_duration_ms is not None and raw_segments:
        raw_segments = clamp_segments_to_duration(raw_segments, target_duration_ms)

    source_url = str(
        payload.get("source_url")
        or (raw_segments[0].get("source_url") if raw_segments else "")
        or ""
    ).strip()
    harvested_assets: list[Any] = []
    is_repo_source = is_software_or_repo_url(source_url)
    if source_url:
        try:
            harvest_res = await harvest_source_assets(source_url, out_dir / "harvested")
            harvested_assets = list(harvest_res.assets)
            is_repo_source = harvest_res.is_software_repo
        except Exception:
            harvested_assets = []

    beat_blueprint = list(payload.get("beat_blueprint") or [])
    enriched_segments: list[dict[str, Any]] = []
    for idx, seg in enumerate(raw_segments):
        copy = dict(seg)
        copy["skip_stock_photos"] = bool(copy.get("skip_stock_photos")) or is_repo_source
        if not copy.get("source_media_path") and harvested_assets:
            asset = harvested_assets[idx % len(harvested_assets)]
            copy["source_media_path"] = asset.path
            if asset.heading and not copy.get("visual_query"):
                copy["visual_query"] = f"{asset.heading} {copy.get('spoken_text', '')}".strip()
        if beat_blueprint:
            beat = beat_blueprint[idx % len(beat_blueprint)]
            if isinstance(beat, dict):
                copy["beat_visual_type"] = beat.get("visual_type")
                copy["beat_hook_mechanic"] = beat.get("hook_mechanic")
        enriched_segments.append(copy)

    paced = apply_micropacing(enriched_segments)

    sem = asyncio.Semaphore(4)

    async def _process_one(idx: int, seg: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        async with sem:
            seg_payload = {
                **seg,
                "workspace_id": payload.get("workspace_id"),
                "job_id": payload.get("job_id"),
                "creator_id": payload.get("creator_id"),
                "line_index": idx,
                "sub_index": 0,
                "enable_semantic_fallback": True,
                "wrap_with_agentic": True,
            }
            res = await resolve_segment_visual(
                segment=seg_payload,
                output_dir=out_dir,
                unsplash_access_key=os.getenv("UNSPLASH_ACCESS_KEY", "").strip() or None,
                gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip() or None,
                higgsfield_api_key=os.getenv("HIGGSFIELD_API_KEY", "").strip() or None,
            )
            item = {
                "line_index": idx,
                "spoken_text": seg.get("spoken_text", ""),
                "start_ms": res.start_ms,
                "end_ms": res.end_ms,
                "asset_type": res.asset_type,
                "output_path": res.output_path,
                "source": res.source,
                "attempted_sources": res.attempted_sources,
                "rejected_reasons": res.rejected_reasons,
                "style_skill_id": (seg.get("style_skill") or {}).get("id")
                if isinstance(seg.get("style_skill"), dict)
                else None,
                "motion_preset": (
                    (seg.get("style_skill") or {}).get("style_spec", {}).get("motion_preset", "ken_burns_subtle")
                    if isinstance(seg.get("style_skill"), dict)
                    else "ken_burns_subtle"
                ),
            }
            return idx, item

    pairs = await asyncio.gather(*[_process_one(idx, seg) for idx, seg in enumerate(paced)])
    pairs.sort(key=lambda p: p[0])
    resolved_segments = [item for _, item in pairs]
    segment_paths = [Path(item["output_path"]) for item in resolved_segments]

    compiled_path = Path(payload.get("compiled_preview_path") or (out_dir / "compiled_preview.mp4"))
    compiled_ok = _compile_preview(segment_paths, master_audio, compiled_path, target_duration_ms=target_duration_ms)

    return {
        "segments": resolved_segments,
        "compiled_preview_path": str(compiled_path) if compiled_ok else None,
        "approved_audio_duration_ms": approved_audio_ms,
        "target_duration_ms": target_duration_ms,
    }
