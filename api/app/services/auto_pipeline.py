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
_WORKER_SEMAPHORE: asyncio.Semaphore | None = None


def _get_worker_semaphore() -> asyncio.Semaphore:
    global _WORKER_SEMAPHORE
    if _WORKER_SEMAPHORE is None:
        _WORKER_SEMAPHORE = asyncio.Semaphore(max(1, settings.MAX_PARALLEL_WORKERS))
    return _WORKER_SEMAPHORE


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


async def _run_with_retry_and_timeout(coro_factory, *, step_label: str) -> Any:
    """Execute an async step with exponential backoff retry and timeout."""
    attempts = max(1, settings.WORKER_RETRY_ATTEMPTS)
    timeout_secs = max(10, settings.WORKER_TIMEOUT_SECS)
    last_exc: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            return await asyncio.wait_for(coro_factory(), timeout=timeout_secs)
        except Exception as exc:
            last_exc = exc
            if attempt < attempts:
                backoff = min(16.0, float(2 ** (attempt - 1)))
                await asyncio.sleep(backoff)
    raise RuntimeError(f"{step_label} failed after {attempts} attempts: {last_exc}")


async def _synthesize_voicestudio_wav(text: str, voice_id: str, speed: float, out_path: str) -> None:
    """Call local VoiceStudio /generate and save .wav bytes; raises on invalid voice_id or HTTP error."""
    if not voice_id or voice_id.startswith("placeholder_"):
        raise ValueError(
            f"Invalid VoiceStudio voice_id '{voice_id}'. Configure a valid profile UUID in Creator Studio."
        )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    headers = {}
    if settings.OMNIVOICE_API_KEY:
        headers["Authorization"] = f"Bearer {settings.OMNIVOICE_API_KEY}"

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
        if resp.status_code != 200 or not resp.content:
            detail = resp.text[:200] if resp.text else f"HTTP {resp.status_code}"
            raise RuntimeError(f"VoiceStudio synthesis error ({resp.status_code}): {detail}")

        with open(out_path, "wb") as f:
            f.write(resp.content)


async def _process_single_job_to_voice_audition(job_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    sem = _get_worker_semaphore()
    async with sem:
        async with async_session_factory() as db:
            try:
                await publish_notification(
                    workspace_id=workspace_id,
                    level="info",
                    title="Generating Script",
                    message="Writing 3 hook variants & normalizing phonetics...",
                    job_id=job_id,
                    stage="SCRIPT_REVIEW",
                )
                rev: ScriptRevision = await _run_with_retry_and_timeout(
                    lambda: generate_script_revision(
                        db=db,
                        workspace_id=workspace_id,
                        job_id=job_id,
                    ),
                    step_label="Script generation",
                )

                row = (
                    await db.execute(
                        select(ProductionJob, Creator)
                        .join(Creator, Creator.id == ProductionJob.creator_id)
                        .where(ProductionJob.id == job_id)
                    )
                ).first()
                if not row:
                    return
                job, creator = row

                job.artifacts = {**(job.artifacts or {}), "audio_status": "synthesizing", "audio_error": None}
                await db.commit()

                await publish_notification(
                    workspace_id=workspace_id,
                    level="info",
                    title="VoiceStudio Synthesis",
                    message=f"Rendering 3 hooks + body audio for {creator.handle}...",
                    job_id=job_id,
                    stage="VOICE_AUDITION",
                )

                speed = float(job.speech_rate_override or creator.default_speech_rate or 1.15)
                hook_keys: list[str] = []
                updated_hooks = []

                try:
                    for idx, h in enumerate(rev.hooks, start=1):
                        key = f"jobs/{job.id}/rev_{rev.revision_number}/hook_{idx}.wav"
                        await _run_with_retry_and_timeout(
                            lambda h=h, key=key: _synthesize_voicestudio_wav(
                                h.get("phonetic_text") or h.get("display_text", ""),
                                creator.voicestudio_voice_id,
                                speed,
                                f"/data/tmp/{key}",
                            ),
                            step_label=f"VoiceStudio hook {idx}",
                        )
                        hook_keys.append(key)
                        updated_hooks.append({**h, "audio_key": key})

                    body_key = f"jobs/{job.id}/rev_{rev.revision_number}/body.wav"
                    await _run_with_retry_and_timeout(
                        lambda: _synthesize_voicestudio_wav(
                            rev.body_phonetic_text or rev.body_display_text,
                            creator.voicestudio_voice_id,
                            speed,
                            f"/data/tmp/{body_key}",
                        ),
                        step_label="VoiceStudio body",
                    )

                    rev.hooks = updated_hooks
                    rev.master_audio_key = body_key
                    job.artifacts = {
                        **(job.artifacts or {}),
                        "audio_status": "ready",
                        "audio_error": None,
                        "hooks_audio": hook_keys,
                        "body_audio_key": body_key,
                    }
                    job.stage = "VOICE_AUDITION"
                    await db.commit()

                    await publish_notification(
                        workspace_id=workspace_id,
                        level="success",
                        title="Ready for Voice Audition",
                        message=f"{creator.handle}: 3 hooks + body synthesized. Approve winning hook.",
                        job_id=job.id,
                        stage="VOICE_AUDITION",
                    )
                except Exception as audio_exc:
                    job.artifacts = {
                        **(job.artifacts or {}),
                        "audio_status": "error",
                        "audio_error": str(audio_exc),
                    }
                    job.stage = "VOICE_AUDITION"
                    await db.commit()
                    await publish_notification(
                        workspace_id=workspace_id,
                        level="error",
                        title=f"VoiceStudio Error ({creator.handle})",
                        message=str(audio_exc),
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


async def run_auto_pipeline_to_voice_audition(
    job_ids: list[uuid.UUID],
    workspace_id: uuid.UUID,
) -> None:
    """Run jobs concurrently bounded by MAX_PARALLEL_WORKERS semaphore."""
    await asyncio.gather(
        *[_process_single_job_to_voice_audition(jid, workspace_id) for jid in job_ids]
    )
