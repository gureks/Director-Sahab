import json
import uuid
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import TokenUsageLog

# Pricing per 1M tokens in USD (approximate list rates)
MODEL_RATES_USD_PER_1M: dict[str, tuple[Decimal, Decimal]] = {
    "gemini-2.5-flash": (Decimal("0.15"), Decimal("0.60")),
    "gemini-2.5-pro": (Decimal("1.25"), Decimal("10.00")),
    "claude-sonnet-4-20250514": (Decimal("3.00"), Decimal("15.00")),
}


def calculate_cost_inr(model_name: str, input_tokens: int, output_tokens: int) -> Decimal:
    """Calculate INR cost for an LLM call using configured USD_TO_INR_RATE."""
    in_rate, out_rate = MODEL_RATES_USD_PER_1M.get(
        model_name,
        MODEL_RATES_USD_PER_1M["gemini-2.5-flash"],
    )
    usd = (Decimal(input_tokens) * in_rate + Decimal(output_tokens) * out_rate) / Decimal(1_000_000)
    inr = usd * Decimal(str(settings.USD_TO_INR_RATE))
    return inr.quantize(Decimal("0.0001"))


async def invoke_stateless_llm(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    step_name: str,
    prompt: str,
    response_schema: dict[str, Any] | None = None,
    job_id: uuid.UUID | None = None,
    model_name: str | None = None,
) -> dict[str, Any]:
    """Invoke a stateless single-turn LLM call and log token usage + INR cost."""
    chosen_model = model_name or settings.DEFAULT_LLM_MODEL

    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{chosen_model}:generateContent"
    generation_config: dict[str, Any] = {"temperature": 0.2}
    if response_schema is not None:
        generation_config["responseMimeType"] = "application/json"
        generation_config["responseSchema"] = response_schema

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            url,
            params={"key": settings.GEMINI_API_KEY},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()

    usage = data.get("usageMetadata", {})
    input_tokens = int(usage.get("promptTokenCount", 0))
    output_tokens = int(usage.get("candidatesTokenCount", 0))
    cost_inr = calculate_cost_inr(chosen_model, input_tokens, output_tokens)

    log_entry = TokenUsageLog(
        workspace_id=workspace_id,
        job_id=job_id,
        step_name=step_name,
        model_name=chosen_model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_inr=cost_inr,
    )
    db.add(log_entry)
    await db.commit()

    candidates = data.get("candidates", [])
    raw_text = ""
    if candidates:
        parts = candidates[0].get("content", {}).get("parts", [])
        if parts:
            raw_text = parts[0].get("text", "")

    parsed: Any = raw_text
    if response_schema is not None and raw_text:
        parsed = json.loads(raw_text)

    return {
        "model_name": chosen_model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_inr": str(cost_inr),
        "output": parsed,
    }
