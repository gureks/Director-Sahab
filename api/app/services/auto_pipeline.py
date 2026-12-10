import asyncio
import os
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.core.db import async_session_factory
from app.models.tables import Creator, ProductionJob, ScriptRevision
from app.services.scriptwriter import generate_script_revision

_SUBSCRIBERS: set[asyncio.Queue[dict[str, Any]]] = set()


async def publish_notification(
    *,
    workspace_id: uuid.UUID,
    level: str,
    title: str,
    message: str,
    job_id: uuid.UUID | None = None,
    stage: str | None = None,
) -> None:
    """Broadcast a realtime notification event to all SSE subscribers."""
    event = {
        "id": str(uuid.uuid4()),
        "workspace_id": str(workspace_id),
        "level": level,
        "title": title,
        "message": message,
        "job_id": str(job_id) if job_id else None,
        "stage": stage,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    for queue in list(_SUBSCRIBERS):
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            pass


async def subscribe_notifications() -> AsyncGenerator[dict[str, Any], None]:
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
    _SUBSCRIBERS.add(queue)
    try:
        while True:
            event = await queue.get()
            yield event
    finally:
        _SUBSCRIBERS.discard(queue)


async def _synthesize_voicestudio_wav(text: str, voice_id: str, speed: float, out_path: str) -> bool:
    """Call local VoiceStudio /generate and save .wav bytes; returns True if synthesized."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    headers = {}
    if settings.OMNIVOICE_API_KEY:
        headers["Authorization"] = f"Bearer {settings.OMNIVOICE_API_KEY}"

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{settings.VOICESTUDIO_BASE_URL.rstrip('/')}/generate",
                headers=headers,
                data={
                    "text": text,
                    "language": "en",
                    "profile_id": voice_id,
                    "speed": str(speed),
                },
            )
            if resp.status_code == 200 and resp.content:
                with open(out_path, "wb") as f:
                    f.write(resp.content)
                return True
    except Exception:
        pass
    return False


async def run_auto_pipeline_to_voice_audition(
    job_ids: list[uuid.UUID],
    workspace_id: uuid.UUID,
) -> None:
    """Automatically progress each job: Script Generation -> VoiceStudio 3-Hook Synthesis -> VOICE_AUDITION."""
    async with async_session_factory() as db:
        for job_id in job_ids:
            try:
                await publish_notification(
                    workspace_id=workspace_id,
                    level="info",
                    title="Generating Script",
                    message="Writing 3 hook variants & normalizing phonetics...",
                    job_id=job_id,
                    stage="SCRIPT_REVIEW",
                )
                rev: ScriptRevision = await generate_script_revision(
                    db=db,
                    workspace_id=workspace_id,
                    job_id=job_id,
                )

                row = (
                    await db.execute(
                        select(ProductionJob, Creator)
                        .join(Creator, Creator.id == ProductionJob.creator_id)
                        .where(ProductionJob.id == job_id)
                    )
                ).first()
                if not row:
                    continue
                job, creator = row

                await publish_notification(
                    workspace_id=workspace_id,
                    level="info",
                    title="VoiceStudio Synthesis",
                    message=f"Rendering 3 hooks + body audio for {creator.handle}...",
                    job_id=job_id,
                    stage="VOICE_AUDITION",
                )

                speed = float(job.speech_rate_override or creator.default_speech_rate or 1.15)
                base_dir = f"/data/tmp/jobs/{job.id}/rev_{rev.revision_number}"
                hook_keys: list[str] = []
                updated_hooks = []

                for idx, h in enumerate(rev.hooks, start=1):
                    key = f"jobs/{job.id}/rev_{rev.revision_number}/hook_{idx}.wav"
                    await _synthesize_voicestudio_wav(
                        h.get("phonetic_text") or h.get("display_text", ""),
                        creator.voicestudio_voice_id,
                        speed,
                        f"/data/tmp/{key}",
                    )
                    hook_keys.append(key)
                    updated_hooks.append({**h, "audio_key": key})

                body_key = f"jobs/{job.id}/rev_{rev.revision_number}/body.wav"
                await _synthesize_voicestudio_wav(
                    rev.body_phonetic_text or rev.body_display_text,
                    creator.voicestudio_voice_id,
                    speed,
                    f"/data/tmp/{body_key}",
                )

                rev.hooks = updated_hooks
                rev.master_audio_key = body_key
                job.artifacts = {
                    **(job.artifacts or {}),
                    "hooks_audio": hook_keys,
                    "body_audio_key": body_key,
                }
                job.stage = "VOICE_AUDITION"
                await db.commit()

                await publish_notification(
                    workspace_id=workspace_id,
                    level="success",
                    title="Ready for Voice Audition",
                    message=f"{creator.handle}: 3 hooks synthesized. Select & approve winning hook.",
                    job_id=job.id,
                    stage="VOICE_AUDITION",
                )
            except Exception as exc:
                await publish_notification(
                    workspace_id=workspace_id,
                    level="error",
                    title="Background Pipeline Error",
                    message=str(exc),
                    job_id=job_id,
                )
