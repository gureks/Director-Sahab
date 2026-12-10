from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tables import Creator, ProductionJob, ScriptRevision, TokenUsageLog, TopicSeed, Workspace


async def _create_test_job(
    db: AsyncSession,
    *,
    stage: str,
    look_pool: list[str] | None = None,
    last_used_look: str | None = None,
) -> tuple[Workspace, Creator, ProductionJob]:
    ws = (await db.execute(select(Workspace).limit(1))).scalar_one()
    creator = (
        await db.execute(select(Creator).where(Creator.workspace_id == ws.id).limit(1))
    ).scalar_one()
    creator.heygen_look_pool = look_pool or ["look_1", "look_2", "look_3", "look_4"]
    creator.last_used_look = last_used_look

    seed = TopicSeed(
        workspace_id=ws.id,
        source_type="trend_radar",
        title="HeyGen Gate Test Topic",
        extracted_facts={},
        delta_proof={},
        shared_media_assets=[],
    )
    db.add(seed)
    await db.flush()

    job = ProductionJob(
        workspace_id=ws.id,
        topic_seed_id=seed.id,
        creator_id=creator.id,
        stage=stage,
        active_revision=1,
        artifacts={"master_audio_url": "https://cdn.example.com/master.wav"},
    )
    db.add(job)
    await db.flush()

    rev = ScriptRevision(
        job_id=job.id,
        revision_number=1,
        hooks=["H1", "H2", "H3"],
        body_display_text="Test body",
        body_phonetic_text="Test body",
        master_audio_key="jobs/test/master.wav",
    )
    db.add(rev)
    await db.commit()
    await db.refresh(job)
    await db.refresh(creator)
    return ws, creator, job


@pytest.mark.asyncio
async def test_heygen_zero_dollar_gate_blocks_unapproved_and_wrong_stage(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "HEYGEN_API_KEY", "test-heygen-key")
    _, _, storyboard_job = await _create_test_job(db_session, stage="STORYBOARD_VISUALS")
    _, _, avatar_job = await _create_test_job(db_session, stage="AVATAR_RENDERING")

    mock_post = AsyncMock()
    with patch("app.routers.heygen._post_to_heygen", new=mock_post):
        # 1) explicit_approval=False -> 403 Forbidden
        resp_no_approval = await client.post(
            f"/api/v1/jobs/{avatar_job.id}/render-avatar",
            headers=auth_headers,
            json={"explicit_approval": False},
        )
        assert resp_no_approval.status_code == 403

        # 2) stage != AVATAR_RENDERING even with explicit_approval=True -> 409 Conflict
        resp_wrong_stage = await client.post(
            f"/api/v1/jobs/{storyboard_job.id}/render-avatar",
            headers=auth_headers,
            json={"explicit_approval": True},
        )
        assert resp_wrong_stage.status_code == 409

        mock_post.assert_not_called()


@pytest.mark.asyncio
async def test_heygen_render_avatar_look_shuffle_and_status(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "HEYGEN_API_KEY", "test-heygen-key")
    monkeypatch.setattr(settings, "HEYGEN_API_URL", "https://api.heygen.com/v3/videos")
    monkeypatch.setattr(settings, "HEYGEN_COST_PER_SEC_USD", 0.01)

    _, creator, job = await _create_test_job(
        db_session,
        stage="AVATAR_RENDERING",
        look_pool=["look_a", "look_b", "look_c", "look_d"],
        last_used_look="look_b",
    )

    mock_post = AsyncMock(return_value={"data": {"video_id": "hg_vid_999", "duration": 25}})

    with (
        patch("app.routers.heygen._post_to_heygen", new=mock_post),
        patch("app.routers.heygen.get_usd_to_inr_rate", new=AsyncMock(return_value=Decimal("92.69"))),
    ):
        resp = await client.post(
            f"/api/v1/jobs/{job.id}/render-avatar",
            headers=auth_headers,
            json={"explicit_approval": True},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["heygen_video_id"] == "hg_vid_999"
        assert data["render_status"] == "processing"
        assert data["chosen_avatar_look"] in {"look_a", "look_c", "look_d"}
        assert data["chosen_avatar_look"] != "look_b"
        assert data["estimated_cost_usd"] == pytest.approx(0.25)

        mock_post.assert_called_once()
        called_url, called_payload, called_headers = mock_post.call_args.args
        assert called_url == "https://api.heygen.com/v3/videos"
        assert called_headers["X-Api-Key"] == "test-heygen-key"
        assert called_payload["engine"] == {"type": "avatar_iii"}
        assert called_payload["resolution"] == "1080p"
        assert called_payload["avatar_id"] == data["chosen_avatar_look"]

        await db_session.refresh(creator)
        await db_session.refresh(job)
        assert creator.last_used_look == data["chosen_avatar_look"]
        assert job.chosen_avatar_look == data["chosen_avatar_look"]

        logs = (
            await db_session.execute(
                select(TokenUsageLog).where(TokenUsageLog.job_id == job.id)
            )
        ).scalars().all()
        assert len(logs) == 1
        assert logs[0].step_name == "heygen_avatar_render"
        assert logs[0].model_name == "heygen-avatar-iii"

        status_resp = await client.get(
            f"/api/v1/jobs/{job.id}/render-status",
            headers=auth_headers,
        )
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["heygen_video_id"] == "hg_vid_999"
        assert status_data["chosen_avatar_look"] == data["chosen_avatar_look"]
        assert status_data["cost_inr"] > 0
