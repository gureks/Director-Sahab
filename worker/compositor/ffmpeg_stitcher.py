import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

CENTER_SEAM_Y = 960
OUTPUT_WIDTH = 1080
OUTPUT_HEIGHT = 1920
HALF_HEIGHT = 960


@dataclass(slots=True)
class SubtitleCue:
    start_ms: int
    end_ms: int
    text: str


def _format_ass_timestamp(ms: int) -> str:
    """Convert milliseconds to ASS timestamp format H:MM:SS.cc."""
    clamped = max(0, int(ms))
    total_cs = clamped // 10
    cs = total_cs % 100
    total_s = total_cs // 100
    sec = total_s % 60
    total_m = total_s // 60
    minute = total_m % 60
    hour = total_m // 60
    return f"{hour}:{minute:02d}:{sec:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")


def _escape_ffmpeg_filter_path(path: Path | str) -> str:
    raw = str(path)
    return raw.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _normalize_cues(cues: Sequence[SubtitleCue | dict[str, Any]]) -> list[SubtitleCue]:
    normalized: list[SubtitleCue] = []
    for cue in cues:
        if isinstance(cue, SubtitleCue):
            if cue.text.strip():
                normalized.append(cue)
        else:
            text = str(cue.get("text") or cue.get("spoken_text") or "").strip()
            if not text:
                continue
            start_ms = int(cue.get("start_ms", 0))
            end_ms = int(cue.get("end_ms", start_ms + 1500))
            normalized.append(SubtitleCue(start_ms=start_ms, end_ms=max(start_ms + 100, end_ms), text=text))
    return normalized


def generate_center_seam_ass(
    cues: Sequence[SubtitleCue | dict[str, Any]],
    output_path: Path | str,
    *,
    seam_y: int = CENTER_SEAM_Y,
) -> Path:
    """Generate an ASS subtitle file with kinetic pop-in captions anchored on the y=960 center seam."""
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    normalized = _normalize_cues(cues)

    header = "\n".join(
        [
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {OUTPUT_WIDTH}",
            f"PlayResY: {OUTPUT_HEIGHT}",
            "WrapStyle: 2",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            "Style: CenterSeam,Inter,64,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,"
            "-1,0,0,0,100,100,0,0,1,4,2,5,48,48,0,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = []
    center_x = OUTPUT_WIDTH // 2
    for cue in normalized:
        start_ts = _format_ass_timestamp(cue.start_ms)
        end_ts = _format_ass_timestamp(cue.end_ms)
        escaped = _escape_ass_text(cue.text)
        # Kinetic pop-in anchored directly on the y=960 split-screen seam
        kinetic_tag = (
            f"{{\\an5\\pos({center_x},{seam_y})"
            f"\\fscx85\\fscy85\\t(0,110,\\fscx106\\fscy106)\\t(110,200,\\fscx100\\fscy100)}}"
        )
        events.append(f"Dialogue: 0,{start_ts},{end_ts},CenterSeam,,0,0,0,,{kinetic_tag}{escaped}")

    dest.write_text(header + "\n" + "\n".join(events) + "\n", encoding="utf-8")
    return dest


def build_split_screen_ffmpeg_command(
    *,
    broll_path: Path | str,
    avatar_path: Path | str,
    output_path: Path | str,
    ass_path: Path | str | None = None,
    drawtext_caption: str | None = None,
    master_audio_path: Path | str | None = None,
    target_duration_ms: int | None = None,
    ffmpeg_bin: str = "ffmpeg",
) -> list[str]:
    """Build the FFmpeg command for 1080x1920 split-screen compositing, center-seam captions, anti-hash dither, and metadata stripping."""
    cmd: list[str] = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(broll_path),
        "-i",
        str(avatar_path),
    ]
    if master_audio_path is not None:
        cmd.extend(["-i", str(master_audio_path)])

    filter_steps = [
        f"[0:v]scale={OUTPUT_WIDTH}:{HALF_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={OUTPUT_WIDTH}:{HALF_HEIGHT},setsar=1[top]",
        f"[1:v]scale={OUTPUT_WIDTH}:{HALF_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={OUTPUT_WIDTH}:{HALF_HEIGHT},setsar=1[bot]",
        "[top][bot]vstack=inputs=2[stacked]",
    ]

    if ass_path is not None:
        escaped_ass = _escape_ffmpeg_filter_path(ass_path)
        filter_steps.append(f"[stacked]ass='{escaped_ass}'[subbed]")
        sub_label = "[subbed]"
    elif drawtext_caption:
        safe_text = drawtext_caption.replace("'", "\\'").replace(":", "\\:")
        filter_steps.append(
            f"[stacked]drawtext=text='{safe_text}':fontsize=58:fontcolor=white:"
            f"borderw=4:bordercolor=black:x=(w-text_w)/2:y={CENTER_SEAM_Y}-(text_h/2)[subbed]"
        )
        sub_label = "[subbed]"
    else:
        sub_label = "[stacked]"

    # Perceptual anti-hash dither (subtle temporal/uniform noise + micro eq shift)
    filter_steps.append(
        f"{sub_label}noise=alls=2:allf=t+u,eq=brightness=0.005:contrast=1.01:saturation=1.01[vout]"
    )

    audio_map = "2:a:0" if master_audio_path is not None else "1:a?"

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_steps),
            "-map",
            "[vout]",
            "-map",
            audio_map,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-map_metadata",
            "-1",
            "-shortest",
            *(["-t", f"{target_duration_ms / 1000.0:.3f}"] if target_duration_ms and target_duration_ms > 0 else []),
            str(output_path),
        ]
    )
    return cmd


def composite_split_screen(
    *,
    broll_path: Path | str,
    avatar_path: Path | str,
    output_path: Path | str,
    cues: Sequence[SubtitleCue | dict[str, Any]] | None = None,
    ass_path: Path | str | None = None,
    drawtext_caption: str | None = None,
    master_audio_path: Path | str | None = None,
    target_duration_ms: int | None = None,
    ffmpeg_bin: str = "ffmpeg",
    runner: Callable[..., Any] | None = None,
) -> Path:
    """Composite top 1080x960 B-roll + bottom 1080x960 avatar into a 1080x1920 vertical MP4."""
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    resolved_ass = Path(ass_path) if ass_path is not None else None
    if resolved_ass is None and cues:
        resolved_ass = dest.with_suffix(".ass")
        generate_center_seam_ass(cues, resolved_ass)

    cmd = build_split_screen_ffmpeg_command(
        broll_path=broll_path,
        avatar_path=avatar_path,
        output_path=dest,
        ass_path=resolved_ass,
        drawtext_caption=drawtext_caption,
        master_audio_path=master_audio_path,
        target_duration_ms=target_duration_ms,
        ffmpeg_bin=ffmpeg_bin,
    )

    exec_fn = runner if runner is not None else subprocess.run
    exec_fn(cmd, check=True, capture_output=True, text=True)
    return dest
