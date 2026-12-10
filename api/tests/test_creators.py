import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_cors_preflight_localhost_3001(client: AsyncClient) -> None:
    preflight = await client.options(
        "/api/v1/creators",
        headers={
            "Origin": "http://localhost:3001",
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:3001"


@pytest.mark.asyncio
async def test_seeded_creators_and_crud(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    # Seeded creators exist
    list_resp = await client.get("/api/v1/creators", headers=auth_headers)
    assert list_resp.status_code == 200
    handles = {c["handle"] for c in list_resp.json()}
    assert "@gurek.work" in handles
    assert "@artificial.gaurika" in handles

    # Empty heygen_look_pool rejected (1..N required)
    bad_resp = await client.post(
        "/api/v1/creators",
        headers=auth_headers,
        json={
            "handle": "@bad.creator",
            "display_name": "Bad",
            "brand_voice_prompt": "Test",
            "voicestudio_voice_id": "v1",
            "heygen_look_pool": [],
        },
    )
    assert bad_resp.status_code == 422

    # Valid creator with 1 look succeeds
    create_resp = await client.post(
        "/api/v1/creators",
        headers=auth_headers,
        json={
            "handle": "@tech.demo",
            "display_name": "Tech Demo",
            "brand_voice_prompt": "Crisp benchmarks.",
            "phonetic_dictionary": {"CUDA": "koo·daa"},
            "default_speech_rate": "1.25",
            "voicestudio_voice_id": "voice_demo_1",
            "heygen_look_pool": ["look_1"],
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    creator_id = created["id"]
    assert created["heygen_look_pool"] == ["look_1"]

    # Update creator
    patch_resp = await client.patch(
        f"/api/v1/creators/{creator_id}",
        headers=auth_headers,
        json={"heygen_look_pool": ["look_1", "look_2", "look_3", "look_4"]},
    )
    assert patch_resp.status_code == 200
    assert len(patch_resp.json()["heygen_look_pool"]) == 4

    # Delete creator
    del_resp = await client.delete(f"/api/v1/creators/{creator_id}", headers=auth_headers)
    assert del_resp.status_code == 204
