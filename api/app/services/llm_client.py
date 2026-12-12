import json
import uuid
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import ProductionJob, TokenUsageLog
from app.services.cost_ledger import (
    calculate_llm_cost_usd,
    get_usd_to_inr_rate,
    usd_to_inr,
)


async def invoke_stateless_llm(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    step_name: str,
    prompt: str,
    response_schema: dict[str, Any] | None = None,
    use_google_search: bool = False,
    extra_parts: list[dict[str, Any]] | None = None,
    job_id: uuid.UUID | None = None,
    creator_id: uuid.UUID | None = None,
    model_name: str | None = None,
) -> dict[str, Any]:
    """Invoke a stateless single-turn LLM call and log token usage + INR/USD cost."""
    chosen_model = model_name or settings.DEFAULT_LLM_MODEL

    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    generation_config: dict[str, Any] = {"temperature": 0.2}
    if response_schema is not None and not use_google_search:
        generation_config["responseMimeType"] = "application/json"
        generation_config["responseSchema"] = response_schema

    request_parts: list[dict[str, Any]] = []
    if extra_parts:
        request_parts.extend(extra_parts)
    request_parts.append({"text": prompt})

    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": request_parts}],
        "generationConfig": generation_config,
    }
    if use_google_search:
        payload["tools"] = [{"google_search": {}}]

    async def _call_model(target_model: str) -> dict[str, Any]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                url,
                params={"key": settings.GEMINI_API_KEY},
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    try:
        data = await _call_model(chosen_model)
    except httpx.HTTPError:
        if chosen_model != settings.FALLBACK_LLM_MODEL and settings.FALLBACK_LLM_MODEL:
            chosen_model = settings.FALLBACK_LLM_MODEL
            data = await _call_model(chosen_model)
        else:
            raise

    usage = data.get("usageMetadata", {})
    prompt_tokens = int(usage.get("promptTokenCount", 0))
    tool_prompt_tokens = int(usage.get("toolUsePromptTokenCount", 0))
    input_tokens = prompt_tokens + tool_prompt_tokens

    cand_tokens = int(usage.get("candidatesTokenCount", 0))
    thoughts_tokens = int(usage.get("thoughtsTokenCount", 0))
    output_tokens = cand_tokens + thoughts_tokens
    total_tokens = int(usage.get("totalTokenCount", 0))
    if output_tokens == 0 and total_tokens > input_tokens:
        output_tokens = total_tokens - input_tokens

    fx_rate = await get_usd_to_inr_rate()
    cost_usd = calculate_llm_cost_usd(chosen_model, input_tokens, output_tokens)
    cost_inr = usd_to_inr(cost_usd, fx_rate)

    candidates = data.get("candidates", [])
    raw_text = ""
    if candidates:
        parts = candidates[0].get("content", {}).get("parts", [])
        if parts:
            raw_text = parts[0].get("text", "")

    resolved_creator_id = creator_id
    if resolved_creator_id is None and job_id is not None:
        resolved_creator_id = (
            await db.execute(select(ProductionJob.creator_id).where(ProductionJob.id == job_id))
        ).scalar_one_or_none()

    log_entry = TokenUsageLog(
        workspace_id=workspace_id,
        job_id=job_id,
        creator_id=resolved_creator_id,
        step_name=step_name,
        model_name=chosen_model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_inr=cost_inr,
        prompt_text=prompt[:50000],
        output_text=raw_text[:50000],
    )
    db.add(log_entry)
    await db.commit()

    parsed: Any = raw_text
    if response_schema is not None and raw_text:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        parsed = json.loads(cleaned)

    grounding_meta = candidates[0].get("groundingMetadata", {}) if candidates else {}
    grounding_queries = grounding_meta.get("webSearchQueries", [])
    seen_uris: set[str] = set()
    grounding_sources: list[dict[str, str]] = []
    for chunk in grounding_meta.get("groundingChunks", []) or []:
        web = chunk.get("web") if isinstance(chunk, dict) else None
        if isinstance(web, dict) and web.get("uri"):
            uri = str(web["uri"])
            if uri not in seen_uris:
                seen_uris.add(uri)
                grounding_sources.append({
                    "title": str(web.get("title") or uri),
                    "uri": uri,
                })
            if len(grounding_sources) >= 8:
                break

    return {
        "model_name": chosen_model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": str(cost_usd.quantize(Decimal("0.0001"))),
        "cost_inr": str(cost_inr),
        "fx_rate_used": str(fx_rate),
        "grounding_queries": grounding_queries,
        "grounding_sources": grounding_sources,
        "output": parsed,
    }
