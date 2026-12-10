"""Audio-to-text alignment with VoiceStudio /transcribe primary and WhisperX fallback."""

from __future__ import annotations

import logging
import os
import re
import tempfile
from typing import Any

import httpx

from audio.voicestudio_client import VoiceStudioClient

logger = logging.getLogger(__name__)


def _split_sentences(spoken_text: str) -> list[str]:
    """Split script text into clean non-empty sentences for deterministic fallback timing."""
    cleaned = spoken_text.strip()
    if not cleaned:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", cleaned) if p.strip()]
    return parts or [cleaned]


def _proportional_fallback(
    spoken_text: str,
    total_duration_ms: int = 0,
) -> list[dict[str, Any]]:
    """Generate deterministic proportional sentence timestamps when ASR is unavailable."""
    sentences = _split_sentences(spoken_text)
    if not sentences:
        return []

    total_chars = sum(len(s) for s in sentences)
    if total_duration_ms <= 0:
        total_duration_ms = max(len(sentences) * 1500, total_chars * 65)

    segments: list[dict[str, Any]] = []
    cursor_ms = 0
    for idx, sentence in enumerate(sentences):
        if idx == len(sentences) - 1:
            end_ms = total_duration_ms
        else:
            share = len(sentence) / max(total_chars, 1)
            duration_ms = max(300, int(round(total_duration_ms * share)))
            end_ms = min(total_duration_ms, cursor_ms + duration_ms)

        segments.append(
            {
                "line_index": idx,
                "spoken_text": sentence,
                "start_ms": cursor_ms,
                "end_ms": max(cursor_ms + 1, end_ms),
                "source": "proportional_fallback",
            }
        )
        cursor_ms = segments[-1]["end_ms"]

    return segments


def _align_with_whisperx(
    audio_bytes: bytes,
    spoken_text: str,
    language: str = "en",
) -> list[dict[str, Any]]:
    """Lazy-import whisperx (compute_type='int8') for local forced alignment."""
    import whisperx  # type: ignore[import-not-found]

    device = "cpu"
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        audio = whisperx.load_audio(tmp_path)
        model = whisperx.load_model("base", device, compute_type="int8")
        result = model.transcribe(audio, batch_size=4)

        align_model, metadata = whisperx.load_align_model(
            language_code=result.get("language", language),
            device=device,
        )
        aligned = whisperx.align(
            result.get("segments", []),
            align_model,
            metadata,
            audio,
            device,
            return_char_alignments=False,
        )

        raw_segments = aligned.get("segments", [])
        if not raw_segments:
            return _proportional_fallback(spoken_text)

        return [
            {
                "line_index": idx,
                "spoken_text": str(seg.get("text", "")).strip(),
                "start_ms": int(round(float(seg.get("start", 0.0)) * 1000)),
                "end_ms": int(round(float(seg.get("end", 0.0)) * 1000)),
                "source": "whisperx",
            }
            for idx, seg in enumerate(raw_segments)
        ]
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


async def align_audio_to_segments(
    audio_bytes: bytes,
    spoken_text: str,
    base_url: str | None = None,
    api_key: str | None = None,
    language: str = "en",
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Align audio bytes to millisecond timeline segments.

    Primary: VoiceStudio POST /transcribe (mode="accurate").
    Fallback: lazy-imported whisperx (compute_type="int8"), then proportional timing.
    """
    client = VoiceStudioClient(
        base_url=base_url,
        api_key=api_key,
        transport=transport,
    )

    try:
        payload = await client.transcribe_audio(
            audio_bytes=audio_bytes,
            mode="accurate",
            language=language,
        )
        raw_segments = payload.get("segments") or []
        if raw_segments:
            return [
                {
                    "line_index": idx,
                    "spoken_text": str(seg.get("text", "")).strip(),
                    "start_ms": int(round(float(seg.get("start", 0.0)) * 1000)),
                    "end_ms": int(round(float(seg.get("end", 0.0)) * 1000)),
                    "source": "voicestudio",
                }
                for idx, seg in enumerate(raw_segments)
            ]
    except Exception as exc:
        logger.warning("VoiceStudio /transcribe unavailable (%s); falling back to WhisperX", exc)

    try:
        return _align_with_whisperx(audio_bytes, spoken_text, language=language)
    except Exception as exc:
        logger.info("WhisperX alignment unavailable (%s); using proportional fallback", exc)
        return _proportional_fallback(spoken_text)
