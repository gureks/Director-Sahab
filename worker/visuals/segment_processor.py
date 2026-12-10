"""Custom upload & single-segment FFmpeg re-render processor.

Applies 1080x960 center-crop scaling and exact millisecond duration matching
(-t <duration_s>) for user-uploaded images/videos or single-segment re-renders.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

TARGET_WIDTH = 1080
TARGET_HEIGHT = 960
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}

SubprocessRunner = Callable[[list[str]], Awaitable[tuple[int, bytes, bytes]]]


async def _default_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return proc.returncode or 0, stdout, stderr


def build_segment_ffmpeg_command(
    input_path: Path | str,
    output_path: Path | str,
    duration_ms: int,
    width: int = TARGET_WIDTH,
    height: int = TARGET_HEIGHT,
    is_image: bool | None = None,
) -> list[str]:
    """Build FFmpeg command for 1080x960 center-crop and exact ms duration matching."""
    if duration_ms <= 0:
        raise ValueError(f"duration_ms must be positive, got {duration_ms}")

    src = Path(input_path)
    image_mode = is_image if is_image is not None else (src.suffix.lower() in IMAGE_EXTENSIONS)
    duration_s = f"{duration_ms / 1000.0:.3f}"
    vf_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height}:(iw-{width})/2:(ih-{height})/2,setsar=1"
    )

    cmd = ["ffmpeg", "-y"]
    if image_mode:
        cmd.extend(["-loop", "1"])
    cmd.extend(
        [
            "-i",
            str(src),
            "-t",
            duration_s,
            "-vf",
            vf_filter,
            "-r",
            "30",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )
    return cmd


async def process_uploaded_segment(
    input_path: Path | str,
    output_path: Path | str,
    duration_ms: int,
    width: int = TARGET_WIDTH,
    height: int = TARGET_HEIGHT,
    is_image: bool | None = None,
    runner: SubprocessRunner | None = None,
) -> dict[str, Any]:
    """Center-crop and duration-match a custom uploaded asset to 1080x960 MP4."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_segment_ffmpeg_command(
        input_path=input_path,
        output_path=out,
        duration_ms=duration_ms,
        width=width,
        height=height,
        is_image=is_image,
    )
    exec_fn = runner or _default_runner
    rc, _, stderr = await exec_fn(cmd)
    if rc != 0:
        raise RuntimeError(f"FFmpeg segment processing failed ({rc}): {stderr.decode(errors='replace')}")

    return {
        "output_path": str(out),
        "width": width,
        "height": height,
        "duration_ms": duration_ms,
        "command": cmd,
    }
