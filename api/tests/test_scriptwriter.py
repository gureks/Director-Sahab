from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_scriptwriter_3_hooks_and_phonetic_normalization(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    creators_resp = await client.get("/api/v1/creators", headers=auth_headers)
    creator_id = creators_resp.json()[0]["id"]

    with patch("app.services.ingestion.extract_source_text", new=AsyncMock(return_value="NVIDIA CUDA update")):
        ingest = await client.post(
            "/api/v1/seeds/ingest",
            headers=auth_headers,
            json={"source_type": "direct_remix", "title": "NVIDIA CUDA 13", "creator_ids": [creator_id]},
        )
    job_id = ingest.json()["jobs"][0]["id"]

    script_resp = await client.post(f"/api/v1/jobs/{job_id}/generate-script", headers=auth_headers)
    assert script_resp.status_code == 201
    rev = script_resp.json()
    assert rev["revision_number"] == 1
    assert len(rev["hooks"]) == 3
    assert "en·vi·dee·aa" in rev["hooks"][0]["phonetic_text"]

    revs = await client.get(f"/api/v1/jobs/{job_id}/revisions", headers=auth_headers)
    assert revs.status_code == 200
    assert len(revs.json()) == 1
