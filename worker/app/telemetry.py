"""Centralized worker-to-API LLM telemetry logger."""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)


def extract_gemini_tokens(data: dict[str, Any]) -> tuple[int, int]:
    """Parse (input_tokens, output_tokens) from a Gemini generateContent response."""
    usage = data.get("usageMetadata") or {}
    in_tok = int(usage.get("promptTokenCount", 0)) + int(usage.get("toolUsePromptTokenCount", 0))
    out_tok = int(usage.get("candidatesTokenCount", 0)) + int(usage.get("thoughtsTokenCount", 0))
    total = int(usage.get("totalTokenCount", 0))
    if out_tok == 0 and total > in_tok:
        out_tok = total - in_tok
    return in_tok, out_tok


async def log_worker_llm_usage(
    *,
    step_name: str,
    model_name: str,
    prompt_text: str,
    output_text: str,
    input_tokens: int,
    output_tokens: int,
    workspace_id: str | None = None,
    job_id: str | None = None,
    creator_id: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bool:
    """POST worker LLM invocation details to API /api/v1/ledger/worker-log."""
    if not workspace_id:
        return False
    api_base = os.getenv("API_INTERNAL_URL", "http://api:8000").rstrip("/")
    secret = os.getenv("JWT_SECRET", "").strip()
    if not secret:
        return False
    try:
        async with httpx.AsyncClient(timeout=10.0, transport=transport) as client:
            resp = await client.post(
                f"{api_base}/api/v1/ledger/worker-log",
                headers={"X-Worker-Secret": secret},
                json={
                    "workspace_id": str(workspace_id),
                    "job_id": str(job_id) if job_id else None,
                    "creator_id": str(creator_id) if creator_id else None,
                    "step_name": step_name,
                    "model_name": model_name,
                    "input_tokens": int(input_tokens),
                    "output_tokens": int(output_tokens),
                    "prompt_text": prompt_text[:50000],
                    "output_text": output_text[:50000],
                },
            )
            return resp.status_code in (200, 201)
    except Exception as exc:
        logger.debug("Worker LLM telemetry log skipped: %s", exc)
        return False
