import re
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import Creator, FeedbackEvent, ProductionJob
from app.services.llm_client import invoke_stateless_llm
from app.services.prompt_loader import load_prompt

FEEDBACK_SCHEMA = {
    "type": "object",
    "properties": {
        "directives": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string"},
                    "value": {"type": "number"},
                    "token": {"type": "string"},
                    "phonetic": {"type": "string"},
                    "line_index": {"type": "integer"},
                    "instruction": {"type": "string"},
                    "scope": {"type": "string"},
                },
            },
        },
        "rerun_from_stage": {"type": "string"},
    },
    "required": ["directives", "rerun_from_stage"],
}


def _heuristic_parse_feedback(raw_feedback: str) -> dict[str, Any]:
    """Deterministic parser for common speed & phonetic directives (offline/test fallback)."""
    directives: list[dict[str, Any]] = []
    rerun_stage = "SCRIPT_REVIEW"

    speed_match = re.search(r"(\d\.\d+)\s*x", raw_feedback, re.IGNORECASE)
    if speed_match:
        directives.append(
            {
                "type": "SET_SPEECH_RATE",
                "value": float(speed_match.group(1)),
                "scope": "job_and_creator_default",
            }
        )
        rerun_stage = "VOICE_AUDITION"

    phonetic_match = re.search(
        r"(?:pronounce|pronunciation\s+as)\s+([A-Za-z0-9_-]+)\s+as\s+([^\s,.;]+)",
        raw_feedback,
        re.IGNORECASE,
    )
    if phonetic_match:
        directives.append(
            {
                "type": "UPSERT_PHONETIC_RULE",
                "token": phonetic_match.group(1),
                "phonetic": phonetic_match.group(2),
                "scope": "creator_dictionary",
            }
        )
        rerun_stage = "VOICE_AUDITION"

    if not directives:
        directives.append({"type": "EDITORIAL_NOTE", "instruction": raw_feedback})

    return {"directives": directives, "rerun_from_stage": rerun_stage}


async def compile_and_apply_feedback(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
    raw_feedback: str,
    swipe_direction: str | None = None,
) -> FeedbackEvent:
    """Classify feedback into structured directives, mutate creator/job state, and log memory."""
    stmt = (
        select(ProductionJob, Creator)
        .join(Creator, Creator.id == ProductionJob.creator_id)
        .where(ProductionJob.id == job_id, ProductionJob.workspace_id == workspace_id)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise ValueError("ProductionJob not found")

    job, creator = row

    if settings.GEMINI_API_KEY:
        fallback_prompt = (
            "Classify this video director feedback into deterministic directives "
            "(SET_SPEECH_RATE, UPSERT_PHONETIC_RULE, REPLACE_SEGMENT_VISUAL, REWRITE_LINE) "
            "and choose rerun_from_stage (SCRIPT_REVIEW, VOICE_AUDITION, STORYBOARD_VISUALS).\n"
            f"Feedback: {raw_feedback}"
        )
        prompt = load_prompt(
            "feedback_compiler",
            fallback=fallback_prompt,
            raw_feedback=raw_feedback,
            creator_handle=creator.handle,
            current_speech_rate=float(job.speech_rate_override or creator.default_speech_rate or 1.15),
            phonetic_dictionary=creator.phonetic_dictionary or {},
        )
        res = await invoke_stateless_llm(
            db=db,
            workspace_id=workspace_id,
            job_id=job.id,
            step_name="compile_instructional_feedback",
            prompt=prompt,
            response_schema=FEEDBACK_SCHEMA,
        )
        parsed: dict[str, Any] = res["output"]
    else:
        parsed = _heuristic_parse_feedback(raw_feedback)

    phonetic_dict = dict(creator.phonetic_dictionary or {})
    mutated_audio = False

    for d in parsed.get("directives", []):
        dtype = d.get("type")
        if dtype == "SET_SPEECH_RATE" and d.get("value") is not None:
            rate = Decimal(str(round(float(d["value"]), 2)))
            job.speech_rate_override = rate
            if d.get("scope") == "job_and_creator_default":
                creator.default_speech_rate = rate
            mutated_audio = True
        elif dtype == "UPSERT_PHONETIC_RULE" and d.get("token") and d.get("phonetic"):
            phonetic_dict[str(d["token"])] = str(d["phonetic"])
            creator.phonetic_dictionary = phonetic_dict
            mutated_audio = True

    if mutated_audio or swipe_direction == "up":
        job.active_revision += 1

    event = FeedbackEvent(
        job_id=job.id,
        creator_id=creator.id,
        stage=job.stage,
        swipe_direction=swipe_direction,
        raw_feedback=raw_feedback,
        parsed_directives=parsed,
        applied_to_memory=True,
    )
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return event
