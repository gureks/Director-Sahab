"""Vision QA pipeline for visual waterfall candidates.

Extracts a midpoint frame via FFmpeg, runs luminance/variance non-blank checks,
and optionally invokes Gemini Vision (`GEMINI_API_KEY`) to reject watermarks,
noisy stock tags, or semantic mismatches.
"""

from __future__ import annotations

import asyncio
import base64
import json
import math
import os
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.telemetry import extract_gemini_tokens, log_worker_llm_usage

GEMINI_VISION_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "{model}:generateContent"
)

_DEFAULT_VISION_QA_PROMPT = (
    "You are a strict visual QA reviewer for a vertical video pipeline.\n"
    "Inspect this frame against the spoken context below.\n"
    "Reject if you see watermarks (e.g. Shutterstock, Getty, iStock, Adobe Stock), "
    "noisy stock overlay tags, corrupt/blank frames, or a clear semantic mismatch.\n"
    "Spoken context: {{prompt_context}}\n"
    'Respond strictly in JSON: {"passed": true|false, "reason": "short explanation"}'
)


def _find_prompts_dir() -> Path:
    env_dir = os.getenv("PROMPTS_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    for candidate in (
        Path("/app/prompts"),
        Path(__file__).resolve().parents[2] / "prompts",
    ):
        if candidate.is_dir():
            return candidate
    return Path("/app/prompts")


def _load_prompt(name: str, fallback: str = "", **variables: object) -> str:
    """Load an editable prompt template from `PROMPTS_DIR/<name>.md` and substitute `{{var}}`."""
    path = _find_prompts_dir() / f"{name}.md"
    if path.is_file():
        lines = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("#")
        ]
        template = "\n".join(lines).strip()
    else:
        template = fallback

    for key, val in variables.items():
        template = template.replace(f"{{{{{key}}}}}", str(val if val is not None else ""))
    return template

SubprocessRunner = Callable[[list[str]], Awaitable[tuple[int, bytes, bytes]]]


@dataclass(frozen=True)
class VisionQAResult:
    """Outcome of Vision QA inspection on a visual candidate."""

    passed: bool
    reason: str
    mean_luminance: float
    luminance_stddev: float
    gemini_verdict: str | None = None
    frame_path: str | None = None


async def default_subprocess_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
    """Execute a subprocess and return (returncode, stdout, stderr)."""
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return proc.returncode or 0, stdout, stderr


def build_midpoint_ffmpeg_command(
    input_path: Path | str,
    output_path: Path | str,
    duration_ms: int | None = None,
) -> list[str]:
    """Build the FFmpeg command to extract 1 frame at the midpoint (-ss)."""
    midpoint_s = (duration_ms / 2000.0) if (duration_ms is not None and duration_ms > 0) else 0.5
    return [
        "ffmpeg",
        "-y",
        "-ss",
        f"{midpoint_s:.3f}",
        "-i",
        str(input_path),
        "-vframes",
        "1",
        "-q:v",
        "2",
        str(output_path),
    ]


async def extract_middle_frame(
    input_path: Path | str,
    duration_ms: int | None = None,
    output_path: Path | str | None = None,
    runner: SubprocessRunner | None = None,
) -> Path:
    """Extract the midpoint frame of a video/media asset via FFmpeg."""
    out = Path(output_path) if output_path else Path(tempfile.mkstemp(suffix=".png")[1])
    cmd = build_midpoint_ffmpeg_command(input_path, out, duration_ms=duration_ms)
    exec_fn = runner or default_subprocess_runner
    rc, _, stderr = await exec_fn(cmd)
    if rc != 0:
        raise RuntimeError(f"FFmpeg midpoint extraction failed ({rc}): {stderr.decode(errors='replace')}")
    return out


def compute_frame_stats(frame_source: bytes | Path | str) -> tuple[float, float]:
    """Return (mean_luminance, luminance_stddev) in 0..255 scale."""
    raw_bytes = Path(frame_source).read_bytes() if isinstance(frame_source, (Path, str)) else frame_source
    if not raw_bytes:
        return 0.0, 0.0

    try:
        from io import BytesIO
        from PIL import Image, ImageStat  # type: ignore[import-not-found]

        with Image.open(BytesIO(raw_bytes)) as img:
            gray = img.convert("L")
            stat = ImageStat.Stat(gray)
            return float(stat.mean[0]), float(stat.stddev[0])
    except Exception:
        # Lightweight deterministic fallback when Pillow is unavailable or input is raw bytes.
        sample = raw_bytes[:16384]
        n = len(sample)
        mean = sum(sample) / n
        variance = sum((b - mean) ** 2 for b in sample) / n
        return float(mean), float(math.sqrt(variance))


async def analyze_frame_with_gemini(
    image_bytes: bytes,
    prompt_context: str,
    api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    mime_type: str = "image/png",
) -> tuple[bool, str]:
    """Run Gemini Vision QA to detect watermarks, stock tags, or semantic mismatches."""
    resolved_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "").strip()
    if not resolved_key:
        return True, "gemini_skipped_no_api_key"

    encoded = base64.b64encode(image_bytes).decode("ascii")
    instruction = _load_prompt(
        "vision_qa",
        fallback=_DEFAULT_VISION_QA_PROMPT,
        prompt_context=prompt_context,
    )
    payload: dict[str, Any] = {
        "contents": [
            {
                "parts": [
                    {"text": instruction},
                    {"inline_data": {"mime_type": mime_type, "data": encoded}},
                ]
            }
        ],
        "generationConfig": {"responseMimeType": "application/json"},
    }

    models_to_try = [
        (os.getenv("GEMINI_MODEL") or os.getenv("DEFAULT_LLM_MODEL") or "gemini-2.5-flash").strip(),
        (os.getenv("GEMINI_FALLBACK_MODEL") or os.getenv("FALLBACK_LLM_MODEL") or "gemini-2.5-flash").strip(),
    ]
    seen: list[str] = []
    for m in models_to_try:
        if m not in seen:
            seen.append(m)

    data: dict[str, Any] | None = None
    last_err: Exception | None = None
    async with httpx.AsyncClient(timeout=15.0, transport=transport) as client:
        for model_name in seen:
            try:
                resp = await client.post(
                    GEMINI_VISION_URL_TEMPLATE.format(model=model_name),
                    params={"key": resolved_key},
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as exc:
                last_err = exc
                continue

    if data is None:
        return True, f"gemini_unavailable_luminance_only:{last_err}"

    text = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
    )
    in_tok, out_tok = extract_gemini_tokens(data)
    await log_worker_llm_usage(
        step_name="vision_qa",
        model_name=seen[0] if seen else "gemini-2.5-flash",
        prompt_text=str(payload["contents"][0]["parts"][0].get("text", "")),
        output_text=text,
        input_tokens=in_tok,
        output_tokens=out_tok,
        workspace_id=os.getenv("_CURRENT_WORKSPACE_ID") or None,
        job_id=os.getenv("_CURRENT_JOB_ID") or None,
        creator_id=os.getenv("_CURRENT_CREATOR_ID") or None,
    )
    try:
        parsed = json.loads(text)
        passed = bool(parsed.get("passed", True))
        reason = str(parsed.get("reason", "gemini_checked"))
        return passed, reason
    except Exception:
        lowered = text.lower()
        if '"passed": false' in lowered or "watermark" in lowered or "mismatch" in lowered:
            return False, f"gemini_rejected:{text[:120]}"
        return True, "gemini_checked"


async def run_vision_qa(
    media_path: Path | str | None = None,
    image_bytes: bytes | None = None,
    spoken_text: str = "",
    duration_ms: int | None = None,
    min_stddev: float = 4.0,
    min_luminance: float = 3.0,
    max_luminance: float = 252.0,
    gemini_api_key: str | None = None,
    runner: SubprocessRunner | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    frame_stats_fn: Callable[[bytes | Path | str], tuple[float, float]] | None = None,
) -> VisionQAResult:
    """Validate a visual candidate via midpoint extraction, luminance/variance, and Gemini QA."""
    extracted_frame: Path | None = None
    inspect_target: bytes | Path | str

    if image_bytes is not None:
        inspect_target = image_bytes
        raw_bytes = image_bytes
    elif media_path is not None:
        path = Path(media_path)
        if path.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"}:
            extracted_frame = await extract_middle_frame(
                path, duration_ms=duration_ms, runner=runner
            )
            inspect_target = extracted_frame
            raw_bytes = extracted_frame.read_bytes() if extracted_frame.exists() else b""
        else:
            inspect_target = path
            raw_bytes = path.read_bytes() if path.exists() else b""
    else:
        return VisionQAResult(
            passed=False,
            reason="no_media_provided",
            mean_luminance=0.0,
            luminance_stddev=0.0,
        )

    stats_fn = frame_stats_fn or compute_frame_stats
    mean_lum, stddev_lum = stats_fn(inspect_target)

    if stddev_lum < min_stddev:
        return VisionQAResult(
            passed=False,
            reason="blank_or_uniform_frame",
            mean_luminance=mean_lum,
            luminance_stddev=stddev_lum,
            frame_path=str(extracted_frame) if extracted_frame else None,
        )

    if mean_lum < min_luminance or mean_lum > max_luminance:
        return VisionQAResult(
            passed=False,
            reason="extreme_luminance_blank",
            mean_luminance=mean_lum,
            luminance_stddev=stddev_lum,
            frame_path=str(extracted_frame) if extracted_frame else None,
        )

    gemini_ok, gemini_reason = await analyze_frame_with_gemini(
        image_bytes=raw_bytes,
        prompt_context=spoken_text,
        api_key=gemini_api_key,
        transport=transport,
    )
    if not gemini_ok:
        return VisionQAResult(
            passed=False,
            reason=f"gemini_rejected:{gemini_reason}",
            mean_luminance=mean_lum,
            luminance_stddev=stddev_lum,
            gemini_verdict=gemini_reason,
            frame_path=str(extracted_frame) if extracted_frame else None,
        )

    return VisionQAResult(
        passed=True,
        reason="ok",
        mean_luminance=mean_lum,
        luminance_stddev=stddev_lum,
        gemini_verdict=gemini_reason,
        frame_path=str(extracted_frame) if extracted_frame else None,
    )
