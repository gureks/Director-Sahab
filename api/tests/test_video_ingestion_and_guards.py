"""Unit tests for dual-mode video URL routing, scriptwriter hard guards, CTA resolution, and worker telemetry."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.services.ingestion import extract_source_text
from app.services.scriptwriter import resolve_platform_cta_rule, validate_seed_facts_for_scriptwriting
from app.services.video_ingestion import is_video_platform_url, normalize_youtube_watch_uri


def test_video_platform_url_detection_and_normalization() -> None:
    assert is_video_platform_url("https://www.youtube.com/shorts/xxbEhOfhGg4") is True
    assert is_video_platform_url("https://youtu.be/xxbEhOfhGg4") is True
    assert is_video_platform_url("https://www.instagram.com/reel/ABC123/") is True
    assert is_video_platform_url("https://github.com/tiann/iDroid") is False
    assert normalize_youtube_watch_uri("https://www.youtube.com/shorts/xxbEhOfhGg4") == (
        "https://www.youtube.com/watch?v=xxbEhOfhGg4"
    )
    assert normalize_youtube_watch_uri("https://youtu.be/xxbEhOfhGg4") == (
        "https://www.youtube.com/watch?v=xxbEhOfhGg4"
    )


@pytest.mark.asyncio
async def test_extract_source_text_never_scrapes_youtube_with_trafilatura(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def boom(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("trafilatura must never be called for YouTube/Instagram URLs")

    monkeypatch.setattr("app.services.ingestion.trafilatura.extract", boom)
    res = await extract_source_text("https://www.youtube.com/shorts/xxbEhOfhGg4", "")
    assert res == ""
    assert called is False


def test_scriptwriter_hard_guard_rejects_empty_or_placeholder_facts() -> None:
    empty_seed = SimpleNamespace(extracted_facts={"facts": [], "raw_excerpt": ""})
    with pytest.raises(ValueError, match="empty"):
        validate_seed_facts_for_scriptwriting(empty_seed)  # type: ignore[arg-type]

    placeholder_seed = SimpleNamespace(
        extracted_facts={"facts": ["No specific factual claim found in page"], "raw_excerpt": "YouTube"}
    )
    with pytest.raises(ValueError, match="placeholder"):
        validate_seed_facts_for_scriptwriting(placeholder_seed)  # type: ignore[arg-type]

    valid_seed = SimpleNamespace(
        extracted_facts={"facts": ["Seedance 2.5 UNO car trend uses Dreamina"], "transcript": "real transcript"}
    )
    validate_seed_facts_for_scriptwriting(valid_seed)  # type: ignore[arg-type]


def test_resolve_platform_cta_rule_from_creator_config() -> None:
    creator = SimpleNamespace(
        platform_cta_configs={
            "instagram": {"cta_rule": "Comment UNO for the prompt link", "keyword": "UNO"},
            "youtube": {"cta_rule": "Subscribe for daily AI teardowns"},
        }
    )
    rule = resolve_platform_cta_rule(creator)  # type: ignore[arg-type]
    assert "Comment UNO" in rule
    assert "Subscribe for daily AI teardowns" in rule


@pytest.mark.asyncio
async def test_worker_llm_log_endpoint_records_observability(client: AsyncClient) -> None:
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": settings.ADMIN_EMAIL, "password": settings.ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    ws_id = me.json()["workspace_id"]

    # Unauthorized without secret
    unauth = await client.post(
        "/api/v1/ledger/worker-log",
        json={
            "workspace_id": ws_id,
            "step_name": "agentic_video_renderer",
            "model_name": "gemini-2.5-flash",
            "input_tokens": 500,
            "output_tokens": 200,
            "prompt_text": "Render card",
            "output_text": "<html>ok</html>",
        },
    )
    assert unauth.status_code == 401

    # Authorized with X-Worker-Secret
    ok = await client.post(
        "/api/v1/ledger/worker-log",
        headers={"X-Worker-Secret": settings.JWT_SECRET},
        json={
            "workspace_id": ws_id,
            "step_name": "agentic_video_renderer",
            "model_name": "gemini-2.5-flash",
            "input_tokens": 500,
            "output_tokens": 200,
            "prompt_text": "Render card",
            "output_text": "<html>ok</html>",
        },
    )
    assert ok.status_code == 201

    logs = await client.get(
        "/api/v1/ledger/logs?step_name=agentic_video_renderer",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logs.status_code == 200
    rows = logs.json()
    assert len(rows) >= 1
    assert rows[0]["prompt_text"] == "Render card"
    assert rows[0]["output_text"] == "<html>ok</html>"
