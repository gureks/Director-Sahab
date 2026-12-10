"""ARQ pipeline task for Voice Audition synthesis (3 hooks + body) and alignment."""

from __future__ import annotations

from typing import Any

from audio.aligner import align_audio_to_segments
from audio.voicestudio_client import VoiceStudioClient


async def run_voice_audition_task(
    ctx: dict[str, Any],
    job_id: str,
    hooks: list[str],
    body_text: str,
    voice_id: str,
    speech_rate: float = 1.15,
    phonetic_dictionary: dict[str, str] | None = None,
    language: str = "en",
    client: VoiceStudioClient | None = None,
) -> dict[str, Any]:
    """Synthesize 3 hook WAVs + body WAV, align body audio, and return artifact keys + segments."""
    tts_client = client or VoiceStudioClient()

    hook_artifacts: list[dict[str, Any]] = []
    for idx, hook_text in enumerate(hooks[:3]):
        hook_wav = await tts_client.synthesize_speech(
            text=hook_text,
            voice_id=voice_id,
            speed=speech_rate,
            language=language,
            phonetic_dictionary=phonetic_dictionary,
        )
        hook_artifacts.append(
            {
                "hook_index": idx,
                "storage_key": f"jobs/{job_id}/audio/hook_{idx}.wav",
                "bytes_len": len(hook_wav),
            }
        )

    body_wav = await tts_client.synthesize_speech(
        text=body_text,
        voice_id=voice_id,
        speed=speech_rate,
        language=language,
        phonetic_dictionary=phonetic_dictionary,
    )
    body_storage_key = f"jobs/{job_id}/audio/body.wav"

    timeline_segments = await align_audio_to_segments(
        audio_bytes=body_wav,
        spoken_text=body_text,
        base_url=tts_client.base_url,
        api_key=tts_client.api_key,
        language=language,
        transport=tts_client._transport,
    )

    return {
        "job_id": str(job_id),
        "status": "voice_audition_ready",
        "hook_artifacts": hook_artifacts,
        "body_artifact": {
            "storage_key": body_storage_key,
            "bytes_len": len(body_wav),
        },
        "timeline_segments": timeline_segments,
    }
