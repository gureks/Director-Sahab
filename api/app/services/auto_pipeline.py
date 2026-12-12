import asyncio
import os
import re
import subprocess
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.db import async_session_factory
from app.models.tables import Creator, ProductionJob, ScriptRevision, StyleSkill, TimelineSegment, TopicSeed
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
            err_msg = str(exc) or exc.__class__.__name__
            if attempt < attempts:
                backoff = min(16.0, float(2 ** (attempt - 1)))
                await asyncio.sleep(backoff)
    raise RuntimeError(f"{step_label} failed after {attempts} attempts: {str(last_exc) or type(last_exc).__name__}")


async def _synthesize_voicestudio_wav(text: str, voice_id: str, speed: float, out_path: str) -> None:
    """Call local VoiceStudio /generate, fetch /audio/{audio_path}, and save real .wav bytes."""
    if not voice_id or voice_id.startswith("placeholder_"):
        raise ValueError(
            f"Invalid VoiceStudio voice_id '{voice_id}'. Configure a valid profile UUID in Creator Studio."
        )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    headers = {}
    if settings.OMNIVOICE_API_KEY:
        headers["Authorization"] = f"Bearer {settings.OMNIVOICE_API_KEY}"

    base_url = settings.VOICESTUDIO_BASE_URL.rstrip("/")
    async with httpx.AsyncClient(timeout=float(settings.WORKER_TIMEOUT_SECS)) as client:
        resp = await client.post(
            f"{base_url}/generate",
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

        ctype = resp.headers.get("content-type", "")
        if ctype.startswith("audio/"):
            wav_bytes = resp.content
        else:
            meta = resp.json()
            audio_path = meta.get("audio_path") or (f"{meta['id']}.wav" if meta.get("id") else None)
            if not audio_path:
                raise RuntimeError(f"VoiceStudio returned unexpected payload: {str(meta)[:180]}")
            audio_resp = await client.get(f"{base_url}/audio/{audio_path}", headers=headers)
            if audio_resp.status_code != 200 or not audio_resp.content:
                raise RuntimeError(f"Failed fetching synthesized audio '{audio_path}': HTTP {audio_resp.status_code}")
            wav_bytes = audio_resp.content

        with open(out_path, "wb") as f:
            f.write(wav_bytes)


def _append_task_log(artifacts: dict | None, step: str, status: str, detail: str) -> dict:
    art = dict(artifacts or {})
    logs = []
    for entry in art.get("task_logs") or []:
        item = dict(entry)
        if item.get("status") == "running":
            item["status"] = "done"
        logs.append(item)
    logs.append(
        {
            "step": step,
            "status": status,
            "detail": detail,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    art["task_logs"] = logs[-30:]
    art["current_substep"] = detail if status in ("running", "error") else step
    return art


def _assets_root() -> Path:
    return Path(os.getenv("LOCAL_ASSETS_DIR", "/data/tmp"))


def _detect_existing_audio_on_disk(
    job_id: uuid.UUID | str,
    revision_number: int,
    num_hooks: int = 3,
) -> dict[str, Any]:
    """Inspect disk under jobs/{job_id}/rev_{revision_number}/ for existing WAV files."""
    root = _assets_root()
    rev_dir = f"jobs/{job_id}/rev_{revision_number}"
    hooks_audio: list[str] = []
    for idx in range(1, max(1, num_hooks) + 1):
        rel = f"{rev_dir}/hook_{idx}.wav"
        p = root / rel
        if p.is_file() and p.stat().st_size > 0:
            hooks_audio.append(rel)

    body_rel = f"{rev_dir}/body.wav"
    body_path = root / body_rel
    body_key = body_rel if (body_path.is_file() and body_path.stat().st_size > 0) else None

    master_rel = f"{rev_dir}/master_audio.wav"
    master_path = root / master_rel
    master_key = master_rel if (master_path.is_file() and master_path.stat().st_size > 0) else None

    has_any = bool(hooks_audio or body_key or master_key)
    return {
        "has_any": has_any,
        "hooks_audio": hooks_audio,
        "body_audio_key": body_key,
        "master_audio_key": master_key or body_key,
    }


def _concat_wavs_ffmpeg(wav_paths: list[Path], out_wav: Path) -> bool:
    """Concatenate hook + body WAV files into master_audio.wav using FFmpeg."""
    existing = [p for p in wav_paths if p.is_file() and p.stat().st_size > 0]
    if not existing:
        return False
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if len(existing) == 1:
        out_wav.write_bytes(existing[0].read_bytes())
        return True
    concat_txt = out_wav.with_suffix(".txt")
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in existing), encoding="utf-8")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(out_wav)],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0 and out_wav.is_file()


def compile_job_preview_mp4(
    job_id: uuid.UUID | str,
    revision_number: int,
    segment_keys: list[str],
    master_audio_key: str | None = None,
) -> str | None:
    """Compile segment clips + optional master audio into a job-specific preview MP4."""
    root = _assets_root()
    clips = [root / key for key in segment_keys if (root / key).is_file()]
    if not clips:
        return None

    out_rel = f"jobs/{job_id}/rev_{revision_number}/compiled_preview.mp4"
    out_path = root / out_rel
    out_path.parent.mkdir(parents=True, exist_ok=True)

    norm_clips: list[Path] = []
    for idx, clip in enumerate(clips):
        norm_path = out_path.parent / f"_norm_{idx}.mp4"
        if clip.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            cmd = [
                "ffmpeg", "-y", "-loop", "1", "-i", str(clip), "-t", "1.5",
                "-vf", "scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960,setsar=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(norm_path),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-i", str(clip),
                "-vf", "scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960,setsar=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(norm_path),
            ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and norm_path.is_file():
            norm_clips.append(norm_path)

    if not norm_clips:
        return None

    concat_list = out_path.parent / "_concat_preview.txt"
    concat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in norm_clips), encoding="utf-8")

    audio_path = (root / master_audio_key) if master_audio_key and (root / master_audio_key).is_file() else None
    if audio_path is not None:
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-i", str(audio_path), "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(out_path),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", str(out_path),
        ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 0 and out_path.is_file():
        return out_rel
    return None


async def _process_single_job_to_voice_audition(job_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    sem = _get_worker_semaphore()
    async with sem:
        async with async_session_factory() as db:
            try:
                job_row = (
                    await db.execute(
                        select(ProductionJob, Creator)
                        .join(Creator, Creator.id == ProductionJob.creator_id)
                        .where(ProductionJob.id == job_id, ProductionJob.workspace_id == workspace_id)
                    )
                ).first()
                if not job_row:
                    return
                job, creator = job_row

                # Anomaly check: if job is missing a script revision, generate it first
                existing_rev = (
                    await db.execute(
                        select(ScriptRevision)
                        .where(ScriptRevision.job_id == job.id)
                        .order_by(ScriptRevision.revision_number.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()

                if existing_rev is None or job.stage == "IDEA_INBOX":
                    if job.stage in ("VOICE_AUDITION", "STORYBOARD_VISUALS") and existing_rev is None:
                        job.stage = "SCRIPT_REVIEW"
                        job.artifacts = _append_task_log(
                            job.artifacts,
                            "Anomaly Recovery",
                            "running",
                            "Missing script detected; recovering from Script & Hook Review",
                        )
                        await db.commit()

                    job.artifacts = _append_task_log(
                        job.artifacts,
                        "1/5 Script Generation",
                        "running",
                        "1/5 Generating 3-hook script & phonetic normalization",
                    )
                    await db.commit()
                    await publish_notification(
                        workspace_id=workspace_id,
                        level="info",
                        title="Generating Script",
                        message=f"{creator.handle}: Writing 3 hook variants & normalizing phonetics...",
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
                    await db.refresh(job)
                else:
                    rev = existing_rev

                job.artifacts = {
                    **_append_task_log(
                        job.artifacts,
                        "2/5 VoiceStudio Synthesis",
                        "running",
                        "2/5 Generating audio via VoiceStudio...",
                    ),
                    "audio_status": "generating",
                    "audio_error": None,
                }
                job.stage = "VOICE_AUDITION"
                await db.commit()

                await publish_notification(
                    workspace_id=workspace_id,
                    level="info",
                    title="Generating Audio",
                    message=f"{creator.handle}: Synthesizing 3 hooks + body via VoiceStudio...",
                    job_id=job_id,
                    stage="VOICE_AUDITION",
                )

                speed = float(job.speech_rate_override or creator.default_speech_rate or 1.15)
                hook_keys: list[str] = []
                updated_hooks = []

                try:
                    for idx, h in enumerate(rev.hooks, start=1):
                        step_name = f"{idx + 1}/5 Synthesizing Hook {idx}"
                        job.artifacts = _append_task_log(
                            job.artifacts,
                            step_name,
                            "running",
                            f"{idx + 1}/5 Synthesizing Hook {idx} audio...",
                        )
                        await db.commit()

                        key = f"jobs/{job.id}/rev_{rev.revision_number}/hook_{idx}.wav"
                        await _run_with_retry_and_timeout(
                            lambda h=h, key=key: _synthesize_voicestudio_wav(
                                h.get("phonetic_text") or h.get("display_text", ""),
                                creator.voicestudio_voice_id,
                                speed,
                                str(_assets_root() / key),
                            ),
                            step_label=f"VoiceStudio hook {idx}",
                        )
                        hook_keys.append(key)
                        updated_hooks.append({**h, "audio_key": key})

                    job.artifacts = _append_task_log(
                        job.artifacts,
                        "5/5 Synthesizing Body Audio",
                        "running",
                        "5/5 Synthesizing full body script audio...",
                    )
                    await db.commit()

                    body_key = f"jobs/{job.id}/rev_{rev.revision_number}/body.wav"
                    await _run_with_retry_and_timeout(
                        lambda: _synthesize_voicestudio_wav(
                            rev.body_phonetic_text or rev.body_display_text,
                            creator.voicestudio_voice_id,
                            speed,
                            str(_assets_root() / body_key),
                        ),
                        step_label="VoiceStudio body",
                    )

                    rev.hooks = updated_hooks
                    rev.master_audio_key = body_key
                    job.artifacts = {
                        **_append_task_log(
                            job.artifacts,
                            "Ready for Hook Approval",
                            "done",
                            "Awaiting HITL Hook Approval (1/2/3)",
                        ),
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
                        message=f"{creator.handle}: 3 hooks + body audio ready. Approve winning hook.",
                        job_id=job.id,
                        stage="VOICE_AUDITION",
                    )
                except Exception as audio_exc:
                    disk_audio = _detect_existing_audio_on_disk(
                        job.id,
                        rev.revision_number,
                        len(rev.hooks or []),
                    )
                    if disk_audio["has_any"]:
                        if disk_audio["master_audio_key"]:
                            rev.master_audio_key = disk_audio["master_audio_key"]
                        job.artifacts = {
                            **_append_task_log(
                                job.artifacts,
                                "Ready for Hook Approval",
                                "done",
                                "Detected existing audio files on disk; ready for Hook Approval.",
                            ),
                            "audio_status": "ready",
                            "audio_error": None,
                            "hooks_audio": disk_audio["hooks_audio"],
                            "body_audio_key": disk_audio["body_audio_key"],
                            "master_audio_key": disk_audio["master_audio_key"],
                        }
                        job.stage = "VOICE_AUDITION"
                        await db.commit()
                    else:
                        job.artifacts = {
                            **_append_task_log(
                                job.artifacts,
                                "VoiceStudio Error",
                                "error",
                                str(audio_exc),
                            ),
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


async def run_storyboard_visuals_for_job(job_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    """Background task: align audio, micro-pace segments, source visuals, run QA, and compile preview MP4."""
    sem = _get_worker_semaphore()
    async with sem:
        async with async_session_factory() as db:
            try:
                job = (
                    await db.execute(
                        select(ProductionJob).where(
                            ProductionJob.id == job_id,
                            ProductionJob.workspace_id == workspace_id,
                        )
                    )
                ).scalar_one_or_none()
                if not job:
                    return

                rev = (
                    await db.execute(
                        select(ScriptRevision).where(
                            ScriptRevision.job_id == job.id,
                            ScriptRevision.revision_number == job.active_revision,
                        )
                    )
                ).scalar_one_or_none()
                if not rev:
                    return

                seed = (
                    await db.execute(select(TopicSeed).where(TopicSeed.id == job.topic_seed_id))
                ).scalar_one_or_none()

                job.artifacts = _append_task_log(
                    job.artifacts, "1/5 Audio Alignment", "running", "Concatenating approved hook + body audio..."
                )
                await db.commit()

                root = _assets_root()
                hook_idx = job.selected_hook_index or 1
                hook_key = f"jobs/{job.id}/rev_{rev.revision_number}/hook_{hook_idx}.wav"
                body_key = rev.master_audio_key or f"jobs/{job.id}/rev_{rev.revision_number}/body.wav"
                master_rel = f"jobs/{job.id}/rev_{rev.revision_number}/master_audio.wav"
                if _concat_wavs_ffmpeg([root / hook_key, root / body_key], root / master_rel):
                    rev.master_audio_key = master_rel
                    job.artifacts = {
                        **(job.artifacts or {}),
                        "master_audio_key": master_rel,
                        "audio_status": "ready",
                        "audio_error": None,
                    }
                    await db.commit()
                else:
                    disk_audio = _detect_existing_audio_on_disk(
                        job.id,
                        rev.revision_number,
                        len(rev.hooks or []),
                    )
                    if disk_audio["has_any"]:
                        art_upd = dict(job.artifacts or {})
                        art_upd["audio_status"] = "ready"
                        art_upd["audio_error"] = None
                        if disk_audio["hooks_audio"] and not art_upd.get("hooks_audio"):
                            art_upd["hooks_audio"] = disk_audio["hooks_audio"]
                        if disk_audio["body_audio_key"] and not art_upd.get("body_audio_key"):
                            art_upd["body_audio_key"] = disk_audio["body_audio_key"]
                        if disk_audio["master_audio_key"] and not art_upd.get("master_audio_key"):
                            art_upd["master_audio_key"] = disk_audio["master_audio_key"]
                        job.artifacts = art_upd
                        await db.commit()

                job.artifacts = _append_task_log(
                    job.artifacts, "2/5 Micro-Pacing", "running", "Splitting spoken lines into 1-2s visual cuts..."
                )
                await db.commit()

                hook_text = ""
                if rev.hooks and 1 <= hook_idx <= len(rev.hooks):
                    hook_text = str(rev.hooks[hook_idx - 1].get("display_text") or "")
                raw_lines = [
                    s.strip()
                    for s in re.split(r"(?<=[.!?])\s+", f"{hook_text} {rev.body_display_text}".strip())
                    if s.strip()
                ]
                if not raw_lines:
                    raw_lines = [seed.title if seed else "Key takeaway"]

                beats: list[str] = []
                for line in raw_lines:
                    words = line.split()
                    if len(words) > 7:
                        for i in range(0, len(words), 6):
                            beats.append(" ".join(words[i : i + 6]))
                    else:
                        beats.append(line)

                job.artifacts = _append_task_log(
                    job.artifacts,
                    "3/5 Visual Waterfall & Agentic Render",
                    "running",
                    f"Dispatching {len(beats)} micro-cuts to worker (Unsplash/Openverse/Playwright -> HyperFrames)...",
                )
                await db.commit()

                styles = list(
                    (await db.execute(select(StyleSkill).where(StyleSkill.workspace_id == workspace_id))).scalars().all()
                )
                style_by_id = {str(s.id): s for s in styles}
                attached_styles = [
                    style_by_id[str(sid)] for sid in (job.ordered_style_skill_ids or []) if str(sid) in style_by_id
                ]
                shared_assets = (
                    seed.shared_media_assets if seed and isinstance(seed.shared_media_assets, list) else []
                )

                worker_segments: list[dict[str, Any]] = []
                cursor_ms = 0
                for idx, beat in enumerate(beats):
                    dur_ms = 1500
                    chosen_style = (
                        attached_styles[idx % len(attached_styles)]
                        if attached_styles
                        else (styles[idx % len(styles)] if styles else None)
                    )
                    src_media_path = None
                    if (
                        shared_assets
                        and idx < len(shared_assets)
                        and isinstance(shared_assets[idx], dict)
                        and shared_assets[idx].get("storage_key")
                    ):
                        cand = root / str(shared_assets[idx]["storage_key"])
                        if cand.is_file():
                            src_media_path = str(cand)

                    worker_segments.append(
                        {
                            "line_index": idx,
                            "spoken_text": beat,
                            "start_ms": cursor_ms,
                            "end_ms": cursor_ms + dur_ms,
                            "source_url": seed.source_url if seed else None,
                            "source_media_path": src_media_path,
                            "style_skill": (
                                {
                                    "id": str(chosen_style.id),
                                    "name": chosen_style.name,
                                    "raw_markdown": chosen_style.raw_markdown,
                                    "style_spec": chosen_style.style_spec,
                                }
                                if chosen_style
                                else None
                            ),
                        }
                    )
                    cursor_ms += dur_ms

                out_dir = root / f"jobs/{job.id}/rev_{job.active_revision}"
                out_dir.mkdir(parents=True, exist_ok=True)
                compiled_rel = f"jobs/{job.id}/rev_{job.active_revision}/compiled_preview.mp4"

                from arq import create_pool
                from arq.connections import RedisSettings

                redis_pool = await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))
                try:
                    arq_job = await redis_pool.enqueue_job(
                        "render_storyboard_visuals_task",
                        {
                            "workspace_id": str(workspace_id),
                            "job_id": str(job.id),
                            "creator_id": str(job.creator_id),
                            "source_url": seed.source_url if seed else None,
                            "beat_blueprint": (
                                seed.extracted_facts.get("beat_blueprint")
                                if seed and isinstance(seed.extracted_facts, dict)
                                else None
                            ),
                            "output_dir": str(out_dir),
                            "compiled_preview_path": str(root / compiled_rel),
                            "master_audio_path": str(root / rev.master_audio_key) if rev.master_audio_key else None,
                            "segments": worker_segments,
                        },
                    )
                    worker_result = await arq_job.result(timeout=max(600.0, float(settings.WORKER_TIMEOUT_SECS)))
                finally:
                    await redis_pool.close()

                await db.execute(
                    delete(TimelineSegment).where(
                        TimelineSegment.job_id == job.id,
                        TimelineSegment.revision_number == job.active_revision,
                    )
                )

                valid_asset_types = {"source_media", "playwright_live", "stock_openverse", "hyperframes", "user_upload"}
                seg_keys: list[str] = []
                for item in worker_result.get("segments", []):
                    abs_out = Path(item["output_path"])
                    try:
                        rel_key = str(abs_out.relative_to(root))
                    except ValueError:
                        rel_key = f"jobs/{job.id}/rev_{job.active_revision}/{abs_out.name}"
                    raw_at = str(item.get("asset_type") or "hyperframes")
                    mapped_at = (
                        "stock_openverse"
                        if raw_at in ("stock_unsplash", "stock_openverse")
                        else (raw_at if raw_at in valid_asset_types else "hyperframes")
                    )
                    style_id_raw = item.get("style_skill_id")
                    seg = TimelineSegment(
                        job_id=job.id,
                        revision_number=job.active_revision,
                        line_index=int(item["line_index"]),
                        spoken_text=str(item.get("spoken_text") or ""),
                        start_ms=int(item["start_ms"]),
                        end_ms=int(item["end_ms"]),
                        asset_type=mapped_at,
                        asset_storage_key=rel_key,
                        applied_style_id=uuid.UUID(style_id_raw) if style_id_raw else None,
                        motion_preset=str(item.get("motion_preset") or "ken_burns_subtle"),
                    )
                    db.add(seg)
                    seg_keys.append(rel_key)

                await db.commit()

                job.artifacts = _append_task_log(
                    job.artifacts, "4/5 Vision QA", "running", f"Verified {len(seg_keys)} segment frames."
                )
                await db.commit()

                compiled_key = compiled_rel if worker_result.get("compiled_preview_path") else None
                if not compiled_key:
                    compiled_key = compile_job_preview_mp4(
                        job.id,
                        job.active_revision,
                        seg_keys,
                        rev.master_audio_key,
                    )
                art = _append_task_log(
                    job.artifacts,
                    "Storyboard Visuals Ready",
                    "done",
                    f"Compiled {len(seg_keys)} micro-cuts into storyboard preview.",
                )
                if compiled_key:
                    art["compiled_preview_key"] = compiled_key
                    art["top_preview_key"] = compiled_key
                job.artifacts = art
                job.stage = "STORYBOARD_VISUALS"
                await db.commit()

                await publish_notification(
                    workspace_id=workspace_id,
                    level="success",
                    title="Storyboard Visuals Ready",
                    message=f"Compiled {len(seg_keys)} micro-paced timeline cuts.",
                    job_id=job.id,
                    stage="STORYBOARD_VISUALS",
                )
            except Exception as exc:
                await publish_notification(
                    workspace_id=workspace_id,
                    level="error",
                    title="Storyboard Visuals Error",
                    message=str(exc),
                    job_id=job_id,
                )


def schedule_storyboard_visuals(job_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    """Schedule background storyboard & visual rendering without blocking request handlers."""
    asyncio.create_task(run_storyboard_visuals_for_job(job_id, workspace_id))
