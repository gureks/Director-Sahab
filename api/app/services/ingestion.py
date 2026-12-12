import uuid
from typing import Any

import httpx
import trafilatura
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import Creator, ProductionJob, TopicSeed
from app.services.llm_client import invoke_stateless_llm
from app.services.prompt_loader import load_prompt
from app.services.video_ingestion import VideoIngestionPackage, ingest_video_url, is_video_platform_url

PLACEHOLDER_FACT_MARKERS = (
    "no specific factual claim",
    "no verifiable factual claim",
    "no factual claim",
    "cannot access video",
    "unable to access",
)


def _has_placeholder_facts(facts: list[str]) -> bool:
    joined = " ".join(str(f or "") for f in facts).strip().lower()
    if not joined:
        return True
    return any(marker in joined for marker in PLACEHOLDER_FACT_MARKERS)

DELTA_PROOF_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "key_facts": {"type": "array", "items": {"type": "string"}},
        "delta_48h_metric": {"type": "string"},
        "fact_check_verdict": {"type": "string"},
        "verification_notes": {"type": "string"},
    },
    "required": ["title", "key_facts", "delta_48h_metric", "fact_check_verdict"],
}


async def extract_source_text(url: str | None, raw_text: str | None) -> str:
    """Extract clean article/page text from non-video URLs using trafilatura; NEVER scrape video URLs with trafilatura."""
    if url and is_video_platform_url(url):
        return (raw_text or "").strip()[:6000]
    if url:
        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                resp = await client.get(url, headers={"User-Agent": "DirectorSahabStudio/1.0"})
                resp.raise_for_status()
                extracted = trafilatura.extract(resp.text, include_comments=False)
                if extracted:
                    return extracted[:6000]
        except Exception:
            pass
    return (raw_text or url or "")[:6000]


async def run_delta_proof_fact_check(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    title: str | None,
    url: str | None,
    source_text: str,
) -> dict[str, Any]:
    """Mandatory 48-hour Delta-Proof fact-checking layer via stateless LLM."""
    if not settings.GEMINI_API_KEY:
        return {
            "title": title or (url or "Untitled Topic"),
            "key_facts": [source_text[:280]] if source_text else ["Source URL queued for review."],
            "delta_48h_metric": "Pending live GEMINI_API_KEY verification",
            "fact_check_verdict": "unverified_local_stub",
            "verification_notes": "Configure GEMINI_API_KEY in .env for live 48h Delta-Proof grounding.",
        }

    fallback_prompt = (
        "You are a technical fact-checker with live Google Search access. "
        "Verify the source below and return ONLY valid JSON with keys: "
        '"title" (string), "key_facts" (array of 3-5 strings), '
        '"delta_48h_metric" (string with a verified update/metric from the last 48h), '
        '"fact_check_verdict" ("verified" or "needs_caution"), "verification_notes" (string).\n\n'
        f"Title hint: {title or 'N/A'}\nURL: {url or 'N/A'}\nSource:\n{source_text}"
    )
    prompt = load_prompt(
        "delta_proof",
        fallback=fallback_prompt,
        title=title or "N/A",
        source_url=url or "N/A",
        source_text=source_text,
    )
    try:
        res = await invoke_stateless_llm(
            db=db,
            workspace_id=workspace_id,
            step_name="delta_proof_fact_check",
            prompt=prompt,
            response_schema=DELTA_PROOF_SCHEMA,
            use_google_search=True,
        )
    except Exception:
        res = await invoke_stateless_llm(
            db=db,
            workspace_id=workspace_id,
            step_name="delta_proof_fact_check",
            prompt=prompt,
            response_schema=DELTA_PROOF_SCHEMA,
            use_google_search=False,
        )
    out = res["output"]
    out["grounding_queries"] = res.get("grounding_queries", [])
    out["grounding_sources"] = res.get("grounding_sources", [])
    if res.get("grounding_queries"):
        out["verification_notes"] = (
            f"{out.get('verification_notes', '')} [Grounded via Google Search: {', '.join(res['grounding_queries'][:3])}]"
        ).strip()
    return out


async def ingest_topic_seed_and_fanout(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    source_type: str,
    url: str | None,
    title: str | None,
    raw_text: str | None,
    creator_ids: list[uuid.UUID],
) -> tuple[TopicSeed, list[tuple[ProductionJob, str]]]:
    """Run upstream extraction + Delta-Proof ONCE per TopicSeed, then fan out N ProductionJobs."""
    creators_stmt = select(Creator).where(
        Creator.workspace_id == workspace_id,
        Creator.id.in_(creator_ids),
    )
    creators = list((await db.execute(creators_stmt)).scalars().all())
    if not creators:
        raise ValueError("No valid creators found for workspace")

    video_pkg: VideoIngestionPackage | None = None
    if url and is_video_platform_url(url):
        video_pkg = await ingest_video_url(url=url, db=db, workspace_id=workspace_id)
        if not video_pkg.transcript and not (raw_text and raw_text.strip()):
            raise ValueError(
                f"Video ingestion failed for {url}: could not extract spoken transcript via yt-dlp/WhisperX or Gemini multimodal."
            )
        source_text = (
            f"Video Title: {video_pkg.title or title or 'Untitled'}\n"
            f"Transcript:\n{video_pkg.transcript or (raw_text or '')}\n"
            f"Description:\n{video_pkg.description[:800]}"
        ).strip()[:6000]
        title = title or video_pkg.title or None
    else:
        source_text = await extract_source_text(url, raw_text)

    delta = await run_delta_proof_fact_check(
        db=db,
        workspace_id=workspace_id,
        title=title,
        url=url,
        source_text=source_text,
    )

    key_facts = list(delta.get("key_facts") or [])
    if video_pkg is not None and _has_placeholder_facts(key_facts) and not video_pkg.transcript:
        raise ValueError(
            f"Video ingestion validation failed for {url}: extracted facts are empty or placeholder ('No specific factual claim')."
        )
    if _has_placeholder_facts(key_facts) and video_pkg is not None and video_pkg.transcript:
        key_facts = [video_pkg.transcript[:400]]

    resolved_title = title or delta.get("title") or (url or "Untitled Topic")
    extracted_facts_payload: dict[str, Any] = {
        "facts": key_facts,
        "raw_excerpt": source_text[:1500],
    }
    if video_pkg is not None:
        extracted_facts_payload.update(
            {
                "transcript": video_pkg.transcript,
                "reference_transcript": video_pkg.transcript,
                "beat_blueprint": video_pkg.beat_blueprint,
                "wpm": video_pkg.wpm,
                "avg_sentence_words": video_pkg.avg_sentence_words,
                "keyframes": [str(p) for p in video_pkg.keyframes],
            }
        )

    seed = TopicSeed(
        workspace_id=workspace_id,
        source_type=source_type,
        source_url=url,
        title=resolved_title,
        extracted_facts=extracted_facts_payload,
        delta_proof={
            "delta_48h_metric": delta.get("delta_48h_metric", ""),
            "fact_check_verdict": delta.get("fact_check_verdict", "verified"),
            "verification_notes": delta.get("verification_notes", ""),
        },
        shared_media_assets=[{"type": "source_url", "url": url}] if url else [],
    )
    db.add(seed)
    await db.flush()

    initial_stage = "SCRIPT_REVIEW" if source_type == "direct_remix" else "IDEA_INBOX"
    created_jobs: list[tuple[ProductionJob, str]] = []
    for creator in creators:
        job = ProductionJob(
            workspace_id=workspace_id,
            topic_seed_id=seed.id,
            creator_id=creator.id,
            stage=initial_stage,
            active_revision=1,
        )
        db.add(job)
        created_jobs.append((job, creator.handle))

    await db.commit()
    await db.refresh(seed)
    for job, _ in created_jobs:
        await db.refresh(job)

    return seed, created_jobs
