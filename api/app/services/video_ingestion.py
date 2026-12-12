"""Dual-mode video URL ingestion (yt-dlp + WhisperX/VoiceStudio ASR + FFmpeg keyframes + Gemini multimodal fallback)."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import re
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.llm_client import invoke_stateless_llm

VIDEO_HOST_MARKERS = ("youtube.com", "youtu.be", "instagram.com")


def is_video_platform_url(url: str | None) -> bool:
    """Return True for YouTube Shorts/Watch/youtu.be and Instagram Reel/Post URLs."""
    if not url:
        return False
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host == "youtu.be":
        return True
    if host in ("youtube.com", "m.youtube.com"):
        return True
    if host in ("instagram.com", "m.instagram.com"):
        return True
    return False


def normalize_youtube_watch_uri(url: str) -> str | None:
    """Convert youtube.com/shorts/<id> or youtu.be/<id> to canonical https://www.youtube.com/watch?v=<id>."""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().replace("www.", "")
    if host == "youtu.be":
        vid_id = parsed.path.strip("/").split("/")[0]
        return f"https://www.youtube.com/watch?v={vid_id}" if vid_id else None
    if host in ("youtube.com", "m.youtube.com"):
        if parsed.path.startswith("/shorts/"):
            vid_id = parsed.path.split("/shorts/", 1)[1].split("/")[0]
            return f"https://www.youtube.com/watch?v={vid_id}" if vid_id else None
        qs = parse_qs(parsed.query)
        if qs.get("v"):
            return f"https://www.youtube.com/watch?v={qs['v'][0]}"
    return None


@dataclass
class VideoIngestionPackage:
    url: str
    title: str
    transcript: str
    description: str = ""
    video_path: Path | None = None
    audio_path: Path | None = None
    keyframes: list[Path] = field(default_factory=list)
    scene_cuts_sec: list[float] = field(default_factory=list)
    word_timestamps: list[dict[str, Any]] = field(default_factory=list)
    wpm: float = 0.0
    avg_sentence_words: float = 0.0
    beat_blueprint: list[dict[str, Any]] = field(default_factory=list)
    youtube_watch_uri: str | None = None


def _download_video_sync(url: str, out_dir: Path) -> tuple[Path | None, dict[str, Any]]:
    """Download .mp4 via yt-dlp (-f bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4])."""
    from yt_dlp import YoutubeDL

    out_dir.mkdir(parents=True, exist_ok=True)
    out_tmpl = str(out_dir / "source_video.%(ext)s")
    opts: dict[str, Any] = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "merge_output_format": "mp4",
        "outtmpl": out_tmpl,
        "quiet": True,
        "no_warnings": True,
    }
    cookies = settings.YTDLP_COOKIES_FILE.strip()
    if cookies and os.path.exists(cookies):
        opts["cookiefile"] = cookies

    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True) or {}

    mp4 = out_dir / "source_video.mp4"
    if not mp4.is_file():
        candidates = sorted(out_dir.glob("source_video.*"))
        mp4 = candidates[0] if candidates else None
    return mp4, info


def _extract_audio_and_keyframes_sync(video_path: Path, out_dir: Path) -> tuple[Path | None, list[float], list[Path]]:
    """Extract 16kHz mono WAV + FFmpeg scene-cut keyframes."""
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_wav = out_dir / "source_audio.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000", str(audio_wav)],
        capture_output=True,
        text=True,
    )
    if not audio_wav.is_file() or audio_wav.stat().st_size == 0:
        audio_wav = None

    scene_proc = subprocess.run(
        ["ffmpeg", "-i", str(video_path), "-filter:v", "select='gt(scene,0.35)',showinfo", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    timestamps = [0.0]
    for match in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", scene_proc.stderr or ""):
        ts = round(float(match.group(1)), 2)
        if ts - timestamps[-1] >= 1.2:
            timestamps.append(ts)

    # Ensure at least 4 evenly spaced keyframes if scene detector finds very few cuts
    if len(timestamps) < 4:
        dur_proc = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
            ],
            capture_output=True,
            text=True,
        )
        try:
            dur = max(2.0, float((dur_proc.stdout or "8").strip()))
        except ValueError:
            dur = 8.0
        timestamps = [round(dur * f, 2) for f in (0.05, 0.25, 0.5, 0.75, 0.9)]

    frames: list[Path] = []
    for idx, ts in enumerate(timestamps[:8], start=1):
        frame_p = out_dir / f"ref_frame_{idx:02d}.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(video_path), "-vframes", "1", "-q:v", "3", str(frame_p)],
            capture_output=True,
            text=True,
        )
        if frame_p.is_file() and frame_p.stat().st_size > 0:
            frames.append(frame_p)

    return audio_wav, timestamps, frames


async def _transcribe_via_voicestudio_or_whisperx(audio_path: Path | None) -> tuple[str, list[dict[str, Any]]]:
    """Primary ASR: VoiceStudio /v1/audio/transcriptions (WhisperX/faster-whisper)."""
    if audio_path is None or not audio_path.is_file():
        return "", []
    base_url = settings.VOICESTUDIO_BASE_URL.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            with audio_path.open("rb") as fh:
                resp = await client.post(
                    f"{base_url}/v1/audio/transcriptions",
                    files={"file": (audio_path.name, fh, "audio/wav")},
                    data={"response_format": "verbose_json", "timestamp_granularities[]": "word"},
                )
            if resp.status_code == 200:
                data = resp.json()
                text = str(data.get("text") or "").strip()
                words = list(data.get("words") or [])
                if text:
                    return text, words
    except Exception:
        pass
    return "", []


async def _transcribe_and_blueprint_via_gemini_multimodal(
    *,
    db: AsyncSession | None,
    workspace_id: uuid.UUID | None,
    url: str,
    youtube_watch_uri: str | None,
    audio_path: Path | None,
    keyframes: list[Path],
    scene_cuts_sec: list[float],
) -> tuple[str, list[dict[str, Any]]]:
    """Fallback ASR (DEC-019 1A) + Beat-by-Beat Blueprint via Gemini multimodal video/audio/keyframes."""
    if not settings.GEMINI_API_KEY or db is None or workspace_id is None:
        return "", []

    extra_parts: list[dict[str, Any]] = []
    if youtube_watch_uri:
        extra_parts.append({"fileData": {"fileUri": youtube_watch_uri, "mimeType": "video/mp4"}})
    elif audio_path is not None and audio_path.is_file() and audio_path.stat().st_size < 18 * 1024 * 1024:
        extra_parts.append(
            {
                "inlineData": {
                    "mimeType": "audio/wav",
                    "data": base64.b64encode(audio_path.read_bytes()).decode("ascii"),
                }
            }
        )

    for kf in keyframes[:6]:
        if kf.is_file():
            extra_parts.append(
                {
                    "inlineData": {
                        "mimeType": "image/jpeg",
                        "data": base64.b64encode(kf.read_bytes()).decode("ascii"),
                    }
                }
            )

    if not extra_parts:
        return "", []

    schema = {
        "type": "object",
        "properties": {
            "transcript": {"type": "string"},
            "beat_blueprint": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "beat": {"type": "integer"},
                        "time": {"type": "string"},
                        "visual_type": {"type": "string"},
                        "hook_mechanic": {"type": "string"},
                    },
                    "required": ["beat", "time", "visual_type", "hook_mechanic"],
                },
            },
        },
        "required": ["transcript", "beat_blueprint"],
    }
    prompt = (
        f"Watch and listen carefully to this short-form video ({url}). "
        f"Detected scene cut timestamps (seconds): {scene_cuts_sec[:8]}. "
        "1. Provide an accurate, verbatim word-for-word spoken transcript (including product names, tools, models, and trends mentioned in speech or on-screen captions). "
        "2. Output a Beat-by-Beat Blueprint JSON array describing each visual beat's time range, visual_type, and hook_mechanic. "
        "Return strictly valid JSON."
    )
    try:
        res = await invoke_stateless_llm(
            db=db,
            workspace_id=workspace_id,
            step_name="video_multimodal_ingest",
            prompt=prompt,
            response_schema=schema,
            extra_parts=extra_parts,
        )
        out = res.get("output") or {}
        if isinstance(out, dict):
            return str(out.get("transcript") or "").strip(), list(out.get("beat_blueprint") or [])
    except Exception:
        pass
    return "", []


async def ingest_video_url(
    *,
    url: str,
    db: AsyncSession | None = None,
    workspace_id: uuid.UUID | None = None,
    scratch_root: Path | None = None,
) -> VideoIngestionPackage:
    """Download video via yt-dlp, extract audio + scene keyframes, transcribe via WhisperX or Gemini multimodal."""
    root = scratch_root or Path(os.getenv("SCRATCH_DIR", "/data/tmp"))
    slug = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    work_dir = root / "video_ingest" / slug
    yt_uri = normalize_youtube_watch_uri(url)

    video_path: Path | None = None
    info: dict[str, Any] = {}
    try:
        video_path, info = await asyncio.to_thread(_download_video_sync, url, work_dir)
    except Exception:
        video_path = None
        info = {}

    audio_path: Path | None = None
    cuts: list[float] = []
    keyframes: list[Path] = []
    if video_path is not None and video_path.is_file():
        audio_path, cuts, keyframes = await asyncio.to_thread(_extract_audio_and_keyframes_sync, video_path, work_dir)

    transcript, word_ts = await _transcribe_via_voicestudio_or_whisperx(audio_path)
    blueprint: list[dict[str, Any]] = []

    if not transcript or not blueprint:
        g_transcript, g_blueprint = await _transcribe_and_blueprint_via_gemini_multimodal(
            db=db,
            workspace_id=workspace_id,
            url=url,
            youtube_watch_uri=yt_uri,
            audio_path=audio_path,
            keyframes=keyframes,
            scene_cuts_sec=cuts,
        )
        if not transcript and g_transcript:
            transcript = g_transcript
        if g_blueprint:
            blueprint = g_blueprint

    words = [w for w in transcript.split() if w.strip()]
    sentences = [s.strip() for s in re.split(r"[.!?]+", transcript) if s.strip()]
    dur_sec = float(info.get("duration") or 0) or (cuts[-1] if cuts else 30.0)
    wpm = round((len(words) / max(dur_sec, 1.0)) * 60.0, 1) if words else 0.0
    avg_sent = round(len(words) / max(len(sentences), 1), 1) if words else 0.0

    return VideoIngestionPackage(
        url=url,
        title=str(info.get("title") or "").strip(),
        transcript=transcript,
        description=str(info.get("description") or "").strip(),
        video_path=video_path,
        audio_path=audio_path,
        keyframes=keyframes,
        scene_cuts_sec=cuts,
        word_timestamps=word_ts,
        wpm=wpm,
        avg_sentence_words=avg_sent,
        beat_blueprint=blueprint,
        youtube_watch_uri=yt_uri,
    )
