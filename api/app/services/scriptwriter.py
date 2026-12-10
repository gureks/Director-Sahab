import re
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import Creator, ProductionJob, ScriptRevision, TopicSeed
from app.services.llm_client import invoke_stateless_llm

SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "hooks": {
            "type": "array",
            "items": {"type": "string"},
        },
        "body": {"type": "string"},
    },
    "required": ["hooks", "body"],
}


def apply_phonetic_dictionary(text: str, phonetic_dict: dict[str, str]) -> str:
    """Deterministically replace tokens with creator-specific phonetic spellings."""
    result = text
    for token, phonetic in phonetic_dict.items():
        if not token or not phonetic:
            continue
        pattern = re.compile(rf"\b{re.escape(token)}\b", re.IGNORECASE)
        result = pattern.sub(phonetic, result)
    return result


async def generate_script_revision(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
) -> ScriptRevision:
    """Generate 3 hook variants + body script, apply phonetic normalization, and save ScriptRevision."""
    stmt = (
        select(ProductionJob, Creator, TopicSeed)
        .join(Creator, Creator.id == ProductionJob.creator_id)
        .join(TopicSeed, TopicSeed.id == ProductionJob.topic_seed_id)
        .where(ProductionJob.id == job_id, ProductionJob.workspace_id == workspace_id)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise ValueError("ProductionJob not found")

    job, creator, seed = row

    if not settings.GEMINI_API_KEY:
        raw_hooks = [
            f"{seed.title} just changed everything in the last 48 hours.",
            f"Stop scrolling — {seed.title} benchmark numbers are out.",
            f"Here is why {seed.title} matters for your stack today.",
        ]
        raw_body = (
            f"{seed.delta_proof.get('delta_48h_metric', '')}. "
            + " ".join(seed.extracted_facts.get("facts", [])[:2])
        ).strip() or f"Breakdown of {seed.title}."
    else:
        prompt = (
            f"Creator persona: {creator.display_name} ({creator.handle})\n"
            f"Brand voice: {creator.brand_voice_prompt}\n"
            f"Topic: {seed.title}\n"
            f"Facts: {seed.extracted_facts.get('facts', [])}\n"
            f"48h Delta-Proof: {seed.delta_proof.get('delta_48h_metric', '')}\n\n"
            "Write 3 distinct punchy 3-second opening hooks and a concise 35-second spoken body script."
        )
        res = await invoke_stateless_llm(
            db=db,
            workspace_id=workspace_id,
            job_id=job.id,
            step_name="generate_persona_script",
            prompt=prompt,
            response_schema=SCRIPT_SCHEMA,
        )
        out: dict[str, Any] = res["output"]
        raw_hooks = (out.get("hooks") or [])[:3]
        while len(raw_hooks) < 3:
            raw_hooks.append(f"Hook {len(raw_hooks) + 1}: {seed.title}")
        raw_body = str(out.get("body") or seed.title)

    phonetic_dict = creator.phonetic_dictionary or {}
    hooks_payload = [
        {
            "display_text": h,
            "phonetic_text": apply_phonetic_dictionary(h, phonetic_dict),
            "audio_key": None,
        }
        for h in raw_hooks[:3]
    ]
    body_phonetic = apply_phonetic_dictionary(raw_body, phonetic_dict)

    max_rev_stmt = select(func.coalesce(func.max(ScriptRevision.revision_number), 0)).where(
        ScriptRevision.job_id == job.id
    )
    next_rev = int((await db.execute(max_rev_stmt)).scalar_one()) + 1

    revision = ScriptRevision(
        job_id=job.id,
        revision_number=next_rev,
        hooks=hooks_payload,
        body_display_text=raw_body,
        body_phonetic_text=body_phonetic,
    )
    db.add(revision)

    job.active_revision = next_rev
    if job.stage == "IDEA_INBOX":
        job.stage = "SCRIPT_REVIEW"

    await db.commit()
    await db.refresh(revision)
    return revision
