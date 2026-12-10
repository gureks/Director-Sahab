from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_connectors_crud_poll_and_dashboard_scoring(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    # Seeded connectors present
    list_resp = await client.get("/api/v1/connectors", headers=auth_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) >= 3

    # Create custom RSS connector
    create_resp = await client.post(
        "/api/v1/connectors",
        headers=auth_headers,
        json={
            "name": "Test AI Feed",
            "connector_type": "rss",
            "endpoint_url": "https://example.com/feed.xml",
            "is_active": True,
            "poll_interval_mins": 60,
        },
    )
    assert create_resp.status_code == 201
    cid = create_resp.json()["id"]

    now = datetime.now(timezone.utc)
    mocked_items = [
        {
            "title": "NVIDIA launches new AI GPU Agent benchmark",
            "url": "https://example.com/nvidia-ai",
            "summary": "Fast LLM inference.",
            "published_at": now - timedelta(hours=2),
            "engagement": 300,
        },
        {
            "title": "Old gardening tips",
            "url": "https://example.com/old-garden",
            "summary": "Water plants weekly.",
            "published_at": now - timedelta(hours=72),
            "engagement": 10,
        },
    ]

    with patch("app.api.v1.connectors.fetch_connector_raw_items", new=AsyncMock(return_value=mocked_items)):
        poll_resp = await client.post(f"/api/v1/connectors/{cid}/poll", headers=auth_headers)
        assert poll_resp.status_code == 200
        polled = poll_resp.json()
        assert len(polled) == 2
        assert polled[0]["status"] == "shortlisted"
        assert polled[1]["status"] == "dropped"
        assert "48h" in polled[1]["drop_reason"]

    dash_resp = await client.get("/api/v1/connectors/items", headers=auth_headers)
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["total_scraped"] == 2
    assert dash["shortlisted_count"] == 1
    assert dash["dropped_count"] == 1
