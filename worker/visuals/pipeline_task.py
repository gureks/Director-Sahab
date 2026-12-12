"""ARQ task for running micro-paced media waterfall + agentic HyperFrames/Remotion storyboard rendering."""

from __future__ import annotations

import asyncio
import os
import subprocess
from pathlib import Path
from typing import Any

from visuals.waterfall import apply_micropacing, resolve_segment_visual


def _compile_preview(segment_paths: list[Path], master_audio: Path | None, out_mp4: Path) -> bool:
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
    cmd.extend(["-movflags", "+faststart", str(out_mp4)])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode == 0 and out_mp4.is_file()


async def render_storyboard_visuals_task(
    ctx: dict[str, Any],
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Run micro-pacing -> real media waterfall + Vision QA -> agentic HyperFrames/Remotion -> compiled MP4."""
    _ = ctx
    out_dir = Path(payload["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_segments = list(payload.get("segments") or [])
    paced = apply_micropacing(raw_segments)

    sem = asyncio.Semaphore(4)

    async def _process_one(idx: int, seg: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        async with sem:
            seg_payload = {
                **seg,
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
    master_audio = Path(payload["master_audio_path"]) if payload.get("master_audio_path") else None
    compiled_ok = _compile_preview(segment_paths, master_audio, compiled_path)

    return {
        "segments": resolved_segments,
        "compiled_preview_path": str(compiled_path) if compiled_ok else None,
    }
