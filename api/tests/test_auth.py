import pytest
from httpx import AsyncClient

from app.core.config import settings


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_login_success_and_me(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": settings.ADMIN_EMAIL, "password": settings.ADMIN_PASSWORD},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == settings.ADMIN_EMAIL
    assert data["role"] == "owner"

    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == settings.ADMIN_EMAIL


@pytest.mark.asyncio
async def test_env_cors_and_allowed_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "DOMAIN_NAME", "studio.example.com")
    monkeypatch.setattr(settings, "CORS_ORIGINS", "https://app.example.com")
    monkeypatch.setattr(settings, "ALLOWED_HOSTS", "api.example.com")
    assert "https://studio.example.com" in settings.cors_origin_list
    assert "https://app.example.com" in settings.cors_origin_list
    assert "studio.example.com" in settings.allowed_host_list
    assert "api.example.com" in settings.allowed_host_list


@pytest.mark.asyncio
async def test_login_invalid_and_unauthenticated_guard(client: AsyncClient) -> None:
    bad = await client.post(
        "/api/v1/auth/login",
        json={"email": settings.ADMIN_EMAIL, "password": "wrong-password"},
    )
    assert bad.status_code == 401

    unauth = await client.get("/api/v1/creators")
    assert unauth.status_code == 401
