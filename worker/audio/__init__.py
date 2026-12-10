"""Audio synthesis and millisecond alignment package for Director Sahab worker."""

from audio.aligner import align_audio_to_segments
from audio.pipeline import run_voice_audition_task
from audio.voicestudio_client import VoiceStudioClient, apply_pronunciation_overrides

__all__ = [
    "VoiceStudioClient",
    "align_audio_to_segments",
    "apply_pronunciation_overrides",
    "run_voice_audition_task",
]
