from __future__ import annotations

import sys
import types
from typing import Any

import httpx
import pytest

from app.worker import WorkerSettings
from audio.aligner import align_audio_to_segments
from audio.pipeline import run_voice_audition_task
from audio.voicestudio_client import (
    DEFAULT_VOICESTUDIO_BASE_URL,
    VoiceStudioClient,
    apply_pronunciation_overrides,
)


def _decode_multipart_fields(request: httpx.Request) -> dict[str, str]:
    """Extract simple text fields from a multipart/form-data httpx.Request body."""
    body = request.content.decode("utf-8", errors="replace")
    fields: dict[str, str] = {}
    for part in body.split("\r\n--"):
        if 'name="' not in part or "\r\n\r\n" not in part:
            continue
        header, value = part.split("\r\n\r\n", 1)
        name_start = header.index('name="') + 6
        name_end = header.index('"', name_start)
        field_name = header[name_start:name_end]
        if 'filename="' in header:
            fields[field_name] = "<binary>"
        else:
            fields[field_name] = value.rstrip("\r\n")
    return fields


def test_apply_pronunciation_overrides() -> None:
    text = "NVIDIA released a new API for LLM inference, not nvidia_other."
    phonetic_dict = {"NVIDIA": "en·vi·dee·aa", "API": "ay·pee·eye", "LLM": "el·el·em"}
    result = apply_pronunciation_overrides(text, phonetic_dict)
    assert result == "en·vi·dee·aa released a new ay·pee·eye for el·el·em inference, not nvidia_other."
    assert apply_pronunciation_overrides("Plain text", None) == "Plain text"
    assert apply_pronunciation_overrides("Plain text", {}) == "Plain text"


@pytest.mark.asyncio
async def test_voicestudio_client_synthesize_speech(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VOICESTUDIO_BASE_URL", raising=False)
    monkeypatch.setenv("OMNIVOICE_API_KEY", "test-omnivoice-key")

    captured: list[dict[str, Any]] = []
    fake_wav = b"RIFF\x24\x00\x00\x00WAVEfmt "

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(
            {
                "url": str(request.url),
                "auth": request.headers.get("authorization"),
                "content_type": request.headers.get("content-type", ""),
                "fields": _decode_multipart_fields(request),
            }
        )
        return httpx.Response(200, content=fake_wav, headers={"content-type": "audio/wav"})

    client = VoiceStudioClient(transport=httpx.MockTransport(handler))
    assert client.base_url == DEFAULT_VOICESTUDIO_BASE_URL

    audio_bytes = await client.synthesize_speech(
        text="CUDA makes NVIDIA fast.",
        voice_id="voice-creator-01",
        speed=1.25,
        language="en",
        phonetic_dictionary={"CUDA": "koo·daa", "NVIDIA": "en·vi·dee·aa"},
    )

    assert audio_bytes == fake_wav
    assert len(captured) == 1
    req = captured[0]
    assert req["url"] == f"{DEFAULT_VOICESTUDIO_BASE_URL}/generate"
    assert req["auth"] == "Bearer test-omnivoice-key"
    assert "multipart/form-data" in req["content_type"]
    assert req["fields"]["text"] == "koo·daa makes en·vi·dee·aa fast."
    assert req["fields"]["profile_id"] == "voice-creator-01"
    assert req["fields"]["speed"] == "1.25"
    assert req["fields"]["language"] == "en"


@pytest.mark.asyncio
async def test_align_audio_primary_voicestudio_transcribe() -> None:
    captured_fields: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/transcribe"
        captured_fields.append(_decode_multipart_fields(request))
        return httpx.Response(
            200,
            json={
                "text": "First line. Second line.",
                "segments": [
                    {"start": 0.0, "end": 1.25, "text": "First line."},
                    {"start": 1.25, "end": 2.8, "text": "Second line."},
                ],
                "language": "en",
            },
        )

    segments = await align_audio_to_segments(
        audio_bytes=b"RIFFWAVE",
        spoken_text="First line. Second line.",
        base_url="http://localhost:3900",
        api_key="secret",
        transport=httpx.MockTransport(handler),
    )

    assert captured_fields[0]["mode"] == "accurate"
    assert captured_fields[0]["audio"] == "<binary>"
    assert segments == [
        {
            "line_index": 0,
            "spoken_text": "First line.",
            "start_ms": 0,
            "end_ms": 1250,
            "source": "voicestudio",
        },
        {
            "line_index": 1,
            "spoken_text": "Second line.",
            "start_ms": 1250,
            "end_ms": 2800,
            "source": "voicestudio",
        },
    ]


@pytest.mark.asyncio
async def test_align_audio_whisperx_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "ASR offline"})

    observed_compute_type: list[str] = []

    class FakeModel:
        def transcribe(self, audio: Any, batch_size: int = 4) -> dict[str, Any]:
            return {
                "language": "en",
                "segments": [{"start": 0.0, "end": 1.5, "text": "Fallback line."}],
            }

    fake_whisperx = types.ModuleType("whisperx")
    fake_whisperx.load_audio = lambda path: [0.0, 0.1]  # type: ignore[attr-defined]

    def fake_load_model(name: str, device: str, compute_type: str = "int8") -> FakeModel:
        observed_compute_type.append(compute_type)
        return FakeModel()

    fake_whisperx.load_model = fake_load_model  # type: ignore[attr-defined]
    fake_whisperx.load_align_model = lambda language_code, device: ("align", {})  # type: ignore[attr-defined]
    fake_whisperx.align = lambda segs, model, meta, audio, device, return_char_alignments=False: {  # type: ignore[attr-defined]
        "segments": [{"start": 0.1, "end": 1.4, "text": "Fallback line."}]
    }
    monkeypatch.setitem(sys.modules, "whisperx", fake_whisperx)

    segments = await align_audio_to_segments(
        audio_bytes=b"RIFFWAVE",
        spoken_text="Fallback line.",
        base_url="http://localhost:3900",
        transport=httpx.MockTransport(failing_handler),
    )

    assert observed_compute_type == ["int8"]
    assert segments == [
        {
            "line_index": 0,
            "spoken_text": "Fallback line.",
            "start_ms": 100,
            "end_ms": 1400,
            "source": "whisperx",
        }
    ]


@pytest.mark.asyncio
async def test_align_audio_proportional_fallback_when_no_asr(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    monkeypatch.setitem(sys.modules, "whisperx", None)

    segments = await align_audio_to_segments(
        audio_bytes=b"RIFFWAVE",
        spoken_text="Sentence one. Sentence two is slightly longer!",
        base_url="http://localhost:3900",
        transport=httpx.MockTransport(failing_handler),
    )

    assert len(segments) == 2
    assert segments[0]["source"] == "proportional_fallback"
    assert segments[0]["start_ms"] == 0
    assert segments[0]["end_ms"] == segments[1]["start_ms"]
    assert segments[1]["end_ms"] > segments[1]["start_ms"]


@pytest.mark.asyncio
async def test_run_voice_audition_task_and_worker_registration() -> None:
    assert run_voice_audition_task in WorkerSettings.functions

    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/generate":
            fields = _decode_multipart_fields(request)
            return httpx.Response(200, content=f"WAV:{fields['text']}".encode("utf-8"))
        if request.url.path == "/transcribe":
            return httpx.Response(
                200,
                json={
                    "segments": [
                        {"start": 0.0, "end": 1.0, "text": "Body line 1."},
                        {"start": 1.0, "end": 2.2, "text": "Body line 2."},
                    ]
                },
            )
        return httpx.Response(404)

    client = VoiceStudioClient(
        base_url="http://localhost:3900",
        api_key="key-123",
        transport=httpx.MockTransport(handler),
    )

    result = await run_voice_audition_task(
        ctx={},
        job_id="job-abc-123",
        hooks=["Hook A", "Hook B", "Hook C"],
        body_text="Body line 1. Body line 2.",
        voice_id="voice-1",
        speech_rate=1.15,
        phonetic_dictionary={"Hook": "hʊk"},
        client=client,
    )

    assert calls == ["/generate", "/generate", "/generate", "/generate", "/transcribe"]
    assert result["job_id"] == "job-abc-123"
    assert result["status"] == "voice_audition_ready"
    assert [h["storage_key"] for h in result["hook_artifacts"]] == [
        "jobs/job-abc-123/audio/hook_0.wav",
        "jobs/job-abc-123/audio/hook_1.wav",
        "jobs/job-abc-123/audio/hook_2.wav",
    ]
    assert result["body_artifact"]["storage_key"] == "jobs/job-abc-123/audio/body.wav"
    assert len(result["timeline_segments"]) == 2
    assert result["timeline_segments"][0]["start_ms"] == 0
    assert result["timeline_segments"][1]["end_ms"] == 2200
