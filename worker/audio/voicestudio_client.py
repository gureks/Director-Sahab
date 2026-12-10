"""Async HTTP client for local/host VoiceStudio TTS and ASR endpoints."""

from __future__ import annotations

import os
import re
from typing import Any

import httpx

DEFAULT_VOICESTUDIO_BASE_URL = "http://host.docker.internal:3900"


DEFAULT_TECH_PHONETICS: dict[str, str] = {
    "API": "A P I",
    "APIs": "A P I s",
    "GPU": "G P U",
    "GPUs": "G P U s",
    "CPU": "C P U",
    "LLM": "L L M",
    "LLMs": "L L M s",
    "CLI": "C L I",
    "SDK": "S D K",
    "UI": "U I",
    "UX": "U X",
    "AI": "A I",
    "TTS": "T T S",
    "STT": "S T T",
    "RAG": "rag",
    "MCP": "M C P",
    "JSON": "jay-son",
    "YAML": "yam-ul",
    "SQL": "sequel",
    "HTTP": "H T T P",
    "HTTPS": "H T T P S",
    "URL": "U R L",
    "URLs": "U R L s",
    "VRAM": "V ram",
    "CUDA": "koo-dah",
    "FFmpeg": "F F mpeg",
}


def apply_pronunciation_overrides(
    text: str,
    phonetic_dictionary: dict[str, str] | None,
) -> str:
    """Deterministically normalize TTS text and apply creator-specific phonetic rules."""
    if not text:
        return text

    result = text.strip()
    result = re.sub(r"[*`#]+", "", result)
    result = re.sub(r"(?<!\w)_+|_+(?!\w)", "", result)
    result = result.replace("—", ", ").replace("–", ", ").replace("--", ", ")

    custom = phonetic_dictionary or {}
    custom_lower = {k.lower() for k in custom if k}

    for token, phonetic in custom.items():
        if not token or not phonetic:
            continue
        pattern = re.compile(rf"\b{re.escape(token)}\b", re.IGNORECASE)
        result = pattern.sub(phonetic, result)

    for token, phonetic in DEFAULT_TECH_PHONETICS.items():
        if token.lower() in custom_lower:
            continue
        pattern = re.compile(rf"\b{re.escape(token)}\b")
        result = pattern.sub(phonetic, result)

    result = re.sub(r"\$(\d+(?:\.\d+)?)\s*[kK]\b", r"\1 thousand dollars", result)
    result = re.sub(r"\$(\d+(?:\.\d+)?)\s*[mM]\b", r"\1 million dollars", result)
    result = re.sub(r"\$(\d+(?:\.\d+)?)\b", r"\1 dollars", result)
    result = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", result)
    result = re.sub(r"\b(\d+(?:\.\d+)?)[xX]\b", r"\1 times", result)
    result = re.sub(r"\b(\d+)ms\b", r"\1 milliseconds", result, flags=re.IGNORECASE)
    result = re.sub(r"\b(\d+)h\b", r"\1 hours", result, flags=re.IGNORECASE)
    result = re.sub(r"\bvs\.?\b", "versus", result, flags=re.IGNORECASE)
    result = re.sub(r"\s+([,.!?])", r"\1", result)
    result = re.sub(r"\s{2,}", " ", result).strip()
    return result


class VoiceStudioClient:
    """Async client for VoiceStudio OpenAPI (:3900) synthesis and transcription."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        raw_base_url = base_url or os.getenv("VOICESTUDIO_BASE_URL") or DEFAULT_VOICESTUDIO_BASE_URL
        self.base_url = raw_base_url.rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("OMNIVOICE_API_KEY", "")
        self.timeout = timeout
        self._transport = transport

    def _auth_headers(self) -> dict[str, str]:
        if not self.api_key:
            return {}
        return {"Authorization": f"Bearer {self.api_key}"}

    async def synthesize_speech(
        self,
        text: str,
        voice_id: str | None = None,
        speed: float = 1.15,
        language: str = "en",
        phonetic_dictionary: dict[str, str] | None = None,
    ) -> bytes:
        """Synthesize speech via POST /generate (multipart/form-data) and return WAV bytes."""
        processed_text = apply_pronunciation_overrides(text, phonetic_dictionary)

        form_fields: dict[str, tuple[None, str]] = {
            "text": (None, processed_text),
            "language": (None, language),
            "speed": (None, str(speed)),
        }
        if voice_id:
            form_fields["profile_id"] = (None, voice_id)

        async with httpx.AsyncClient(
            timeout=self.timeout,
            transport=self._transport,
            headers=self._auth_headers(),
        ) as client:
            response = await client.post(
                f"{self.base_url}/generate",
                files=form_fields,
            )
            response.raise_for_status()
            return response.content

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mode: str = "accurate",
        language: str | None = "en",
        filename: str = "audio.wav",
    ) -> dict[str, Any]:
        """Transcribe audio via POST /transcribe (multipart/form-data) for segment timing."""
        form_fields: dict[str, tuple[str | None, Any]] = {
            "audio": (filename, audio_bytes, "audio/wav"),
            "mode": (None, mode),
        }
        if language:
            form_fields["language"] = (None, language)

        async with httpx.AsyncClient(
            timeout=self.timeout,
            transport=self._transport,
            headers=self._auth_headers(),
        ) as client:
            response = await client.post(
                f"{self.base_url}/transcribe",
                files=form_fields,
            )
            response.raise_for_status()
            return response.json()
