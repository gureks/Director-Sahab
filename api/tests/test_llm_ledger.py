from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import Workspace
from app.services.llm_client import calculate_cost_inr, invoke_stateless_llm


@pytest.mark.asyncio
async def test_llm_wrapper_logs_tokens_and_ledger(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake-test-key")
    ws = (await db_session.execute(select(Workspace).limit(1))).scalar_one()

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 500},
        "candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}],
    }

    with patch("app.services.llm_client.httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        result = await invoke_stateless_llm(
            db=db_session,
            workspace_id=ws.id,
            step_name="phase1_smoke",
            prompt="Return ok",
            response_schema={"type": "object"},
        )

    expected_cost = calculate_cost_inr("gemini-2.5-flash", 1000, 500)
    assert result["model_name"] == "gemini-2.5-flash"
    assert result["input_tokens"] == 1000
    assert result["output_tokens"] == 500
    assert Decimal(result["cost_inr"]) == expected_cost
    assert result["output"] == {"ok": True}

    summary = await client.get("/api/v1/ledger/summary", headers=auth_headers)
    assert summary.status_code == 200
    assert summary.json()["total_calls"] == 1
    assert Decimal(summary.json()["total_cost_inr"]) == expected_cost

    logs = await client.get("/api/v1/ledger/logs", headers=auth_headers)
    assert logs.status_code == 200
    assert len(logs.json()) == 1
    assert logs.json()[0]["step_name"] == "phase1_smoke"
