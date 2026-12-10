from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_instructional_feedback_compiler_updates_creator_and_revision(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    creators_resp = await client.get("/api/v1/creators", headers=auth_headers)
    creator_id = creators_resp.json()[0]["id"]

    with patch("app.services.ingestion.extract_source_text", new=AsyncMock(return_value="CUDA 13 release")):
        ingest = await client.post(
            "/api/v1/seeds/ingest",
            headers=auth_headers,
            json={"source_type": "direct_remix", "title": "CUDA 13", "creator_ids": [creator_id]},
        )
    job_id = ingest.json()["jobs"][0]["id"]

    fb_resp = await client.post(
        f"/api/v1/jobs/{job_id}/feedback",
        headers=auth_headers,
        json={
            "swipe_direction": "up",
            "raw_feedback": "Change the speed to 1.25x and pronounce CUDA as koo·daa",
        },
    )
    assert fb_resp.status_code == 201
    fb = fb_resp.json()
    assert fb["applied_to_memory"] is True
    assert fb["parsed_directives"]["rerun_from_stage"] == "VOICE_AUDITION"

    # Verify creator phonetic_dictionary and default_speech_rate were updated persistently
    updated_creators = await client.get("/api/v1/creators", headers=auth_headers)
    target = next(c for c in updated_creators.json() if c["id"] == creator_id)
    assert target["phonetic_dictionary"]["CUDA"] == "koo·daa"
    assert target["default_speech_rate"] == "1.25"
