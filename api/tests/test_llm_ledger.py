from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import Workspace
from app.services.cost_ledger import (
    calculate_heygen_cost_usd,
    calculate_llm_cost_usd,
    log_heygen_cost,
    usd_to_inr,
)
from app.services.llm_client import invoke_stateless_llm


@pytest.mark.asyncio
async def test_llm_and_heygen_cost_ledger(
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

    with (
        patch("app.services.cost_ledger.get_usd_to_inr_rate", new=AsyncMock(return_value=Decimal("92.69"))),
        patch("app.services.llm_client.get_usd_to_inr_rate", new=AsyncMock(return_value=Decimal("92.69"))),
        patch("app.api.v1.ledger.get_usd_to_inr_rate", new=AsyncMock(return_value=Decimal("92.69"))),
        patch("app.services.llm_client.httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)),
    ):
        result = await invoke_stateless_llm(
            db=db_session,
            workspace_id=ws.id,
            step_name="phase1_smoke",
            prompt="Return ok",
            response_schema={"type": "object"},
        )
        await log_heygen_cost(db=db_session, workspace_id=ws.id, duration_seconds=30)

        expected_llm_inr = usd_to_inr(calculate_llm_cost_usd("gemini-2.5-flash", 1000, 500), Decimal("92.69"))
        expected_heygen_inr = usd_to_inr(calculate_heygen_cost_usd(30), Decimal("92.69"))

        assert Decimal(result["cost_inr"]) == expected_llm_inr

        summary = await client.get("/api/v1/ledger/summary", headers=auth_headers)
        assert summary.status_code == 200
        data = summary.json()
        assert data["total_calls"] == 2
        assert Decimal(data["llm_cost_inr"]) == expected_llm_inr
        assert Decimal(data["heygen_cost_inr"]) == expected_heygen_inr
        assert Decimal(data["total_cost_inr"]) == expected_llm_inr + expected_heygen_inr
        assert Decimal(data["fx_rate_used"]) == Decimal("92.69")

        logs = await client.get("/api/v1/ledger/logs", headers=auth_headers)
        assert logs.status_code == 200
        assert len(logs.json()) == 2
