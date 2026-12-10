import uuid
from typing import Any

import httpx
import trafilatura
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import Creator, ProductionJob, TopicSeed
from app.services.llm_client import invoke_stateless_llm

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
    """Extract clean article/page text from URL using trafilatura, falling back to raw_text."""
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

    prompt = (
        "You are a technical fact-checker. Analyze the source below and extract:\n"
        "1. A concise factual title\n"
        "2. 3-5 verifiable key technical facts\n"
        "3. A fresh 48-hour Delta-Proof metric, release, or benchmark update\n"
        "4. fact_check_verdict ('verified' or 'needs_caution') and brief verification_notes.\n\n"
        f"Title hint: {title or 'N/A'}\nURL: {url or 'N/A'}\nSource:\n{source_text}"
    )
    res = await invoke_stateless_llm(
        db=db,
        workspace_id=workspace_id,
        step_name="delta_proof_fact_check",
        prompt=prompt,
        response_schema=DELTA_PROOF_SCHEMA,
    )
    return res["output"]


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

    source_text = await extract_source_text(url, raw_text)
    delta = await run_delta_proof_fact_check(
        db=db,
        workspace_id=workspace_id,
        title=title,
        url=url,
        source_text=source_text,
    )

    resolved_title = title or delta.get("title") or (url or "Untitled Topic")
    seed = TopicSeed(
        workspace_id=workspace_id,
        source_type=source_type,
        source_url=url,
        title=resolved_title,
        extracted_facts={"facts": delta.get("key_facts", []), "raw_excerpt": source_text[:1000]},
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
