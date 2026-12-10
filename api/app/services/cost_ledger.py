import time
import uuid
from decimal import Decimal

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import TokenUsageLog

# Pricing per 1M tokens in USD (includes thinking/reasoning output rates)
MODEL_RATES_USD_PER_1M: dict[str, tuple[Decimal, Decimal]] = {
    "gemini-3.6-flash": (Decimal("0.30"), Decimal("2.50")),
    "gemini-3.5-flash": (Decimal("0.30"), Decimal("2.50")),
    "gemini-2.5-flash": (Decimal("0.30"), Decimal("2.50")),
    "gemini-3.5-flash-lite": (Decimal("0.10"), Decimal("0.40")),
    "gemini-2.5-flash-lite": (Decimal("0.10"), Decimal("0.40")),
    "gemini-2.5-pro": (Decimal("1.25"), Decimal("10.00")),
    "openrouter/auto": (Decimal("0.50"), Decimal("1.50")),
}

_FX_CACHE: dict[str, float] = {"rate": 0.0, "fetched_at": 0.0}
_FX_TTL_SECONDS = 6 * 3600


async def get_usd_to_inr_rate() -> Decimal:
    """Return live USD->INR FX rate (cached 6h), falling back to settings.USD_TO_INR_RATE."""
    now = time.time()
    if _FX_CACHE["rate"] > 0 and (now - _FX_CACHE["fetched_at"]) < _FX_TTL_SECONDS:
        return Decimal(str(_FX_CACHE["rate"]))

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get("https://open.er-api.com/v6/latest/USD")
            resp.raise_for_status()
            inr = resp.json().get("rates", {}).get("INR")
            if isinstance(inr, (int, float)) and inr > 0:
                _FX_CACHE["rate"] = float(inr)
                _FX_CACHE["fetched_at"] = now
                return Decimal(str(inr))
    except Exception:
        pass

    return Decimal(str(settings.USD_TO_INR_RATE))


def calculate_llm_cost_usd(model_name: str, input_tokens: int, output_tokens: int) -> Decimal:
    """Calculate USD cost for an LLM call."""
    in_rate, out_rate = MODEL_RATES_USD_PER_1M.get(
        model_name,
        MODEL_RATES_USD_PER_1M["gemini-2.5-flash"],
    )
    return (Decimal(input_tokens) * in_rate + Decimal(output_tokens) * out_rate) / Decimal(1_000_000)


def calculate_heygen_cost_usd(duration_seconds: int) -> Decimal:
    """Calculate USD cost for a HeyGen avatar render based on video duration."""
    minutes = Decimal(max(1, duration_seconds)) / Decimal(60)
    return minutes * Decimal(str(settings.HEYGEN_COST_PER_MIN_USD))


def usd_to_inr(usd: Decimal, fx_rate: Decimal) -> Decimal:
    return (usd * fx_rate).quantize(Decimal("0.0001"))


async def log_heygen_cost(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    duration_seconds: int,
    job_id: uuid.UUID | None = None,
    model_name: str = "heygen-avatar-v2",
) -> TokenUsageLog:
    """Log HeyGen rendering cost into token_usage_logs using current FX rate."""
    fx_rate = await get_usd_to_inr_rate()
    cost_usd = calculate_heygen_cost_usd(duration_seconds)
    cost_inr = usd_to_inr(cost_usd, fx_rate)

    entry = TokenUsageLog(
        workspace_id=workspace_id,
        job_id=job_id,
        step_name="heygen_avatar_render",
        model_name=model_name,
        input_tokens=duration_seconds,
        output_tokens=0,
        cost_inr=cost_inr,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry
