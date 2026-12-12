import re
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import Creator, FeedbackEvent, ProductionJob, ScriptRevision, TopicSeed
from app.services.llm_client import invoke_stateless_llm
from app.services.phonetic_normalizer import normalize_tts_script
from app.services.prompt_loader import load_prompt

SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "hooks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "display_text": {"type": "string"},
                    "hook_framework": {"type": "string"},
                    "attention_score": {"type": "integer"},
                },
                "required": ["display_text", "hook_framework", "attention_score"],
            },
        },
        "body_script": {"type": "string"},
        "closing_cta": {"type": "string"},
        "cta_keyword": {"type": "string"},
    },
    "required": ["hooks", "body_script"],
}

PLACEHOLDER_GUARD_MARKERS = (
    "no specific factual claim",
    "no verifiable factual claim",
    "no factual claim",
)


def resolve_platform_cta_rule(creator: Creator) -> str:
    """Resolve platform CTA rule from creator.platform_cta_configs stored in Postgres."""
    cfg = creator.platform_cta_configs or {}
    if not isinstance(cfg, dict) or not cfg:
        return "End with a concise 1-sentence CTA inviting viewers to comment a relevant keyword or follow for more breakdowns."
    parts: list[str] = []
    for platform, val in cfg.items():
        if isinstance(val, dict):
            rule = val.get("cta_rule") or val.get("rule") or val.get("cta") or val.get("template")
            kw = val.get("keyword") or val.get("cta_keyword")
            if rule:
                parts.append(f"{platform}: {rule}" + (f" (keyword: {kw})" if kw else ""))
            else:
                parts.append(f"{platform}: {val}")
        elif val:
            parts.append(f"{platform}: {val}")
    return " | ".join(parts) if parts else "End with a concise 1-sentence closing CTA."


def validate_seed_facts_for_scriptwriting(seed: TopicSeed) -> None:
    """Hard guard: fail fast if extracted transcript/facts are empty or placeholder text."""
    ef = seed.extracted_facts if isinstance(seed.extracted_facts, dict) else {}
    facts = ef.get("facts") or []
    transcript = str(ef.get("transcript") or ef.get("reference_transcript") or "").strip()
    raw_excerpt = str(ef.get("raw_excerpt") or "").strip()
    joined_facts = " ".join(str(f or "") for f in facts).strip()
    joined_lower = joined_facts.lower()

    if any(m in joined_lower for m in PLACEHOLDER_GUARD_MARKERS) and not transcript:
        raise ValueError(
            "Ingestion error: extracted facts contain placeholder text ('No specific factual claim') and no transcript was captured."
        )
    if not joined_facts and not transcript and not raw_excerpt:
        raise ValueError(
            "Ingestion error: extracted transcript and facts are empty. Re-ingest a valid source before generating a script."
        )

DEFAULT_FRAMEWORKS = ["Contrarian Benchmark", "Curiosity Gap", "48h Urgency Delta"]


def apply_phonetic_dictionary(text: str, phonetic_dict: dict[str, str]) -> str:
    """Deterministically normalize TTS text and apply creator-specific phonetic overrides."""
    return normalize_tts_script(text, phonetic_dict)


def format_persona_context(creator: Creator) -> str:
    """Build a structured persona conditioning block from Creator.persona_profile."""
    p = creator.persona_profile or {}
    if not isinstance(p, dict) or not p:
        return ""
    lines: list[str] = []
    for key, label in [
        ("role", "Role"),
        ("positioning", "Positioning"),
        ("mission", "Mission"),
        ("target_audience", "Target Audience"),
        ("pacing_cadence", "Pacing & Cadence"),
        ("tone_across_situations", "Situational Tone"),
        ("hook_formula", "Hook Formula"),
        ("engagement_question", "Engagement Question"),
    ]:
        val = p.get(key)
        if val:
            lines.append(f"{label}: {val}")
    for key, label in [
        ("voice_attributes", "Voice Attributes"),
        ("catchphrases", "Catchphrases (weave naturally when fitting)"),
        ("frequent_vocabulary", "Preferred Vocabulary"),
        ("taboo_words", "STRICTLY BANNED TABOO WORDS (NEVER USE)"),
    ]:
        vals = p.get(key)
        if isinstance(vals, list) and vals:
            lines.append(f"{label}: {', '.join(str(v) for v in vals if v)}")
    return "\n".join(lines)


async def generate_script_revision(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    job_id: uuid.UUID,
) -> ScriptRevision:
    """Generate 3 hook variants with framework + attention score, apply phonetics, and save ScriptRevision."""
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

    prev_rev = (
        await db.execute(
            select(ScriptRevision)
            .where(ScriptRevision.job_id == job.id)
            .order_by(ScriptRevision.revision_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    recent_fb = list(
        (
            await db.execute(
                select(FeedbackEvent)
                .where(FeedbackEvent.job_id == job.id)
                .order_by(FeedbackEvent.created_at.desc())
                .limit(3)
            )
        )
        .scalars()
        .all()
    )

    selected_hook_context = ""
    if prev_rev and job.selected_hook_index and 1 <= job.selected_hook_index <= len(prev_rev.hooks):
        chosen = prev_rev.hooks[job.selected_hook_index - 1]
        selected_hook_context = (
            f"Previously selected winning hook #{job.selected_hook_index} "
            f"(Framework: {chosen.get('hook_framework', 'N/A')}, Score: {chosen.get('attention_score', 'N/A')}): "
            f"{chosen.get('display_text', '')}\nPreserve and sharpen this winning hook framework."
        )

    feedback_context = (
        "Recent director feedback: " + "; ".join(f.raw_feedback for f in recent_fb)
        if recent_fb
        else ""
    )

    validate_seed_facts_for_scriptwriting(seed)
    platform_cta_rule = resolve_platform_cta_rule(creator)

    if not settings.GEMINI_API_KEY:
        raw_hooks = [
            {
                "display_text": f"{seed.title} just changed everything in the last 48 hours.",
                "hook_framework": DEFAULT_FRAMEWORKS[0],
                "attention_score": 88,
            },
            {
                "display_text": f"Stop scrolling — {seed.title} benchmark numbers are out.",
                "hook_framework": DEFAULT_FRAMEWORKS[1],
                "attention_score": 84,
            },
            {
                "display_text": f"Here is why {seed.title} matters for your stack today.",
                "hook_framework": DEFAULT_FRAMEWORKS[2],
                "attention_score": 81,
            },
        ]
        raw_body = (
            f"{seed.delta_proof.get('delta_48h_metric', '')}. "
            + " ".join(seed.extracted_facts.get("facts", [])[:2])
        ).strip() or f"Breakdown of {seed.title}."
    else:
        persona_block = format_persona_context(creator)
        beat_blueprint = seed.extracted_facts.get("beat_blueprint") if isinstance(seed.extracted_facts, dict) else None
        reference_transcript = (
            seed.extracted_facts.get("reference_transcript") if isinstance(seed.extracted_facts, dict) else None
        )
        blueprint_block = (
            f"\nReference Beat Blueprint (mirror structural rhythm): {beat_blueprint}"
            if beat_blueprint
            else ""
        )
        ref_transcript_block = (
            f"\nReference Transcript (style/pacing reference only): {reference_transcript}"
            if reference_transcript
            else ""
        )
        fallback_prompt = (
            f"Creator persona: {creator.display_name} ({creator.handle})\n"
            f"Brand voice: {creator.brand_voice_prompt}\n"
            f"{persona_block}\n"
            f"Topic: {seed.title}\n"
            f"Facts: {seed.extracted_facts.get('facts', [])}\n"
            f"48h Delta-Proof: {seed.delta_proof.get('delta_48h_metric', '')}\n"
            f"Platform CTA Rule: {platform_cta_rule}\n"
            f"{selected_hook_context}\n{feedback_context}{blueprint_block}{ref_transcript_block}\n\n"
            "Write 3 distinct punchy 3-second opening hooks (each with display_text, hook_framework, and attention_score 0-100) "
            "and a concise 35-second spoken body script ending with the platform CTA."
        )
        prompt = load_prompt(
            "scriptwriter",
            fallback=fallback_prompt,
            creator_display_name=creator.display_name,
            creator_handle=creator.handle,
            brand_voice_prompt=creator.brand_voice_prompt or "",
            persona_block=persona_block,
            topic_title=seed.title,
            extracted_facts=seed.extracted_facts.get("facts", []),
            delta_48h_metric=seed.delta_proof.get("delta_48h_metric", ""),
            platform_cta_rule=platform_cta_rule,
            selected_hook_context=selected_hook_context,
            feedback_context=feedback_context,
            beat_blueprint=beat_blueprint or [],
            reference_transcript=reference_transcript or "",
        )
        res = await invoke_stateless_llm(
            db=db,
            workspace_id=workspace_id,
            job_id=job.id,
            creator_id=creator.id,
            step_name="generate_persona_script",
            prompt=prompt,
            response_schema=SCRIPT_SCHEMA,
        )
        out: dict[str, Any] = res["output"]
        raw_hooks = (out.get("hooks") or [])[:3]
        while len(raw_hooks) < 3:
            idx = len(raw_hooks)
            raw_hooks.append(
                {
                    "display_text": f"Hook {idx + 1}: {seed.title}",
                    "hook_framework": DEFAULT_FRAMEWORKS[idx % 3],
                    "attention_score": 80,
                }
            )
        raw_body = str(out.get("body_script") or out.get("body") or seed.title)

    phonetic_dict = creator.phonetic_dictionary or {}
    hooks_payload = []
    for idx, h in enumerate(raw_hooks[:3]):
        text = h.get("display_text") if isinstance(h, dict) else str(h)
        framework = h.get("hook_framework") if isinstance(h, dict) else DEFAULT_FRAMEWORKS[idx % 3]
        score = int(h.get("attention_score", 85)) if isinstance(h, dict) else 85
        hooks_payload.append(
            {
                "display_text": text,
                "phonetic_text": apply_phonetic_dictionary(text, phonetic_dict),
                "hook_framework": framework,
                "attention_score": score,
                "audio_key": None,
            }
        )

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
