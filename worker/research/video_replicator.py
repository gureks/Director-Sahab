"""Video-to-Video Replication: Beat Blueprint & Transcript Extractor."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
from pathlib import Path
from typing import Any

import httpx

from app.telemetry import extract_gemini_tokens, log_worker_llm_usage


async def _default_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return proc.returncode or 0, stdout, stderr


async def detect_scene_cut_timestamps(
    video_path: Path,
    threshold: float = 0.35,
    runner: Any = None,
) -> list[float]:
    """Run FFmpeg scene-change filter (`select='gt(scene,0.35)',showinfo`) to detect cut timestamps."""
    exec_fn = runner or _default_runner
    cmd = [
        "ffmpeg",
        "-i",
        str(video_path),
        "-filter:v",
        f"select='gt(scene,{threshold})',showinfo",
        "-f",
        "null",
        "-",
    ]
    _, _, stderr = await exec_fn(cmd)
    log_text = stderr.decode("utf-8", errors="replace")
    timestamps = [0.0]
    for match in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", log_text):
        ts = round(float(match.group(1)), 2)
        if ts - timestamps[-1] >= 0.8:
            timestamps.append(ts)
    return timestamps


async def extract_scene_keyframes(
    video_path: Path,
    timestamps: list[float],
    out_dir: Path,
    runner: Any = None,
) -> list[Path]:
    """Extract 1 keyframe per detected cut (`ref_frame_01.jpg`, ...)."""
    exec_fn = runner or _default_runner
    out_dir.mkdir(parents=True, exist_ok=True)
    frames: list[Path] = []
    for idx, ts in enumerate(timestamps[:12], start=1):
        frame_path = out_dir / f"ref_frame_{idx:02d}.jpg"
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{ts:.2f}",
            "-i",
            str(video_path),
            "-vframes",
            "1",
            str(frame_path),
        ]
        rc, _, _ = await exec_fn(cmd)
        if rc == 0 and frame_path.is_file():
            frames.append(frame_path)
    return frames


async def generate_beat_blueprint(
    keyframes: list[Path],
    timestamps: list[float],
    transcript_text: str,
    gemini_api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Run a single batched Gemini Vision call across keyframes to output Beat-by-Beat Blueprint JSON."""
    api_key = (gemini_api_key if gemini_api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
    if not api_key or not keyframes:
        blueprint = []
        for i, ts in enumerate(timestamps):
            end_ts = timestamps[i + 1] if i + 1 < len(timestamps) else round(ts + 2.5, 2)
            blueprint.append(
                {
                    "beat": i + 1,
                    "time": f"{ts:.1f}s-{end_ts:.1f}s",
                    "visual_type": "live_article_highlight" if i == 0 else "technical_visual",
                    "hook_mechanic": "contrarian_claim" if i == 0 else "technical_mechanism",
                }
            )
        return blueprint

    parts: list[dict[str, Any]] = [
        {
            "text": (
                "Analyze these sequential keyframes from a reference short-form video and output ONLY a JSON array "
                "of visual beats matching this schema: "
                '[{"beat": 1, "time": "0.0s-2.8s", "visual_type": "live_article_highlight|github_code_zoom|bar_chart_comparison|talking_head_cut", '
                '"hook_mechanic": "contrarian_claim|technical_mechanism|hard_benchmark|cta"}].\n'
                f"Transcript: {transcript_text[:2000]}"
            )
        }
    ]
    for kf in keyframes[:8]:
        if kf.is_file():
            parts.append(
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": base64.b64encode(kf.read_bytes()).decode("ascii"),
                    }
                }
            )

    model = (os.getenv("GEMINI_MODEL") or os.getenv("DEFAULT_LLM_MODEL") or "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    async with httpx.AsyncClient(timeout=30.0, transport=transport) as client:
        resp = await client.post(
            url,
            params={"key": api_key},
            json={"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json"}},
        )
        resp.raise_for_status()
        data = resp.json()

    raw = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "[]")
    )
    in_tok, out_tok = extract_gemini_tokens(data)
    await log_worker_llm_usage(
        step_name="video_replicator_blueprint",
        model_name=model,
        prompt_text=str(parts[0].get("text", "")),
        output_text=raw,
        input_tokens=in_tok,
        output_tokens=out_tok,
        workspace_id=os.getenv("_CURRENT_WORKSPACE_ID") or None,
        job_id=os.getenv("_CURRENT_JOB_ID") or None,
    )
    parsed = json.loads(raw)
    return parsed if isinstance(parsed, list) else []


async def build_video_replication_package(
    video_path: Path,
    out_dir: Path,
    transcript_words: list[dict[str, Any]] | None = None,
    transcript_text: str = "",
    gemini_api_key: str | None = None,
    runner: Any = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Build structured Reference Package (WPM, sentence length, scene cuts, Beat Blueprint JSON)."""
    words = transcript_words or []
    total_words = len(words) if words else len(transcript_text.split())
    duration_s = (
        max(1.0, float(words[-1].get("end", 1.0)))
        if words and "end" in words[-1]
        else max(1.0, total_words / 2.5)
    )
    wpm = round((total_words / duration_s) * 60.0, 1)
    sentences = [s.strip() for s in re.split(r"[.!?]+", transcript_text) if s.strip()]
    avg_sentence_words = round(total_words / max(1, len(sentences)), 1)

    cuts = await detect_scene_cut_timestamps(video_path, runner=runner)
    keyframes = await extract_scene_keyframes(video_path, cuts, out_dir, runner=runner)
    blueprint = await generate_beat_blueprint(
        keyframes=keyframes,
        timestamps=cuts,
        transcript_text=transcript_text,
        gemini_api_key=gemini_api_key,
        transport=transport,
    )

    return {
        "transcript": transcript_text,
        "word_count": total_words,
        "wpm": wpm,
        "avg_sentence_words": avg_sentence_words,
        "scene_cuts_sec": cuts,
        "keyframes": [str(k) for k in keyframes],
        "beat_blueprint": blueprint,
    }
