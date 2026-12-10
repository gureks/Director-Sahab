import json
import uuid
from decimal import Decimal
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import (
    Creator,
    FeedbackEvent,
    ProductionJob,
    ScriptRevision,
    TokenUsageLog,
    TopicSeed,
    Workspace,
)


async def _seed_job_fixture(
    db_session: AsyncSession,
    *,
    stage: str = "IDEA_INBOX",
    selected_hook_index: int | None = None,
) -> tuple[Creator, TopicSeed, ProductionJob]:
    workspace = (await db_session.execute(select(Workspace))).scalars().first()
    assert workspace is not None

    creator = (
        await db_session.execute(
            select(Creator).where(Creator.workspace_id == workspace.id)
        )
    ).scalars().first()
    if creator is None:
        creator = Creator(
            workspace_id=workspace.id,
            handle="@pipeline_tester",
            display_name="Pipeline Tester",
            brand_voice_prompt="Direct and punchy",
            voicestudio_voice_id="voice_test_1",
        )
        db_session.add(creator)
        await db_session.flush()

    seed = TopicSeed(
        workspace_id=workspace.id,
        source_type="direct_remix",
        title="AI Agent Benchmarks 2026",
        extracted_facts={"key": "value"},
        delta_proof={"verified": True},
    )
    db_session.add(seed)
    await db_session.flush()

    job = ProductionJob(
        workspace_id=workspace.id,
        topic_seed_id=seed.id,
        creator_id=creator.id,
        stage=stage,
        active_revision=1,
        selected_hook_index=selected_hook_index,
        artifacts={"audio_key": "jobs/test/hook_1.wav"},
    )
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)
    return creator, seed, job


async def test_list_pipeline_jobs_with_cost_and_revisions(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    creator, seed, job = await _seed_job_fixture(db_session, stage="SCRIPT_REVIEW")

    rev1 = ScriptRevision(
        job_id=job.id,
        revision_number=1,
        hooks=[
            {"display_text": "Hook A", "phonetic_text": "Hook A"},
            {"display_text": "Hook B", "phonetic_text": "Hook B"},
            {"display_text": "Hook C", "phonetic_text": "Hook C"},
        ],
        body_display_text="Body v1",
        body_phonetic_text="Body v1",
        master_audio_key="jobs/test/master_v1.wav",
    )
    db_session.add(rev1)
    db_session.add(
        TokenUsageLog(
            workspace_id=job.workspace_id,
            job_id=job.id,
            step_name="script_gen",
            model_name="gemini-2.5-flash",
            input_tokens=1000,
            output_tokens=500,
            cost_inr=Decimal("1.2500"),
        )
    )
    db_session.add(
        TokenUsageLog(
            workspace_id=job.workspace_id,
            job_id=job.id,
            step_name="feedback_compile",
            model_name="gemini-2.5-flash",
            input_tokens=500,
            output_tokens=200,
            cost_inr=Decimal("0.7500"),
        )
    )
    await db_session.commit()

    resp = await client.get("/api/v1/pipeline/jobs", headers=auth_headers)
    assert resp.status_code == 200
    items = resp.json()
    match = next((i for i in items if i["id"] == str(job.id)), None)
    assert match is not None
    assert match["creator_handle"] == creator.handle
    assert match["topic_title"] == seed.title
    assert match["stage"] == "SCRIPT_REVIEW"
    assert match["cost_inr"] == 2.0
    assert len(match["script_revisions"]) == 1
    assert match["script_revisions"][0]["revision_number"] == 1
    assert match["script_revisions"][0]["hooks_count"] == 3
    assert match["script_revisions"][0]["has_master_audio"] is True


async def test_transition_state_machine_and_zero_dollar_gate(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    creator, _, job = await _seed_job_fixture(db_session, stage="IDEA_INBOX")
    rev1 = ScriptRevision(
        job_id=job.id,
        revision_number=1,
        hooks=[
            {"display_text": "Stop scrolling if you write Python.", "phonetic_text": "Stop scrolling"},
            {"display_text": "Hook 2", "phonetic_text": "Hook 2"},
            {"display_text": "Hook 3", "phonetic_text": "Hook 3"},
        ],
        body_display_text="Body",
        body_phonetic_text="Body",
    )
    db_session.add(rev1)
    await db_session.commit()

    # Cannot skip directly to AVATAR_RENDERING even with explicit_approval=True
    skip_resp = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "approve", "target_stage": "AVATAR_RENDERING", "explicit_approval": True},
    )
    assert skip_resp.status_code == 400

    # IDEA_INBOX -> SCRIPT_REVIEW
    r1 = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "approve"},
    )
    assert r1.status_code == 200
    assert r1.json()["stage"] == "SCRIPT_REVIEW"

    # SCRIPT_REVIEW -> VOICE_AUDITION
    r2 = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "approve"},
    )
    assert r2.status_code == 200
    assert r2.json()["stage"] == "VOICE_AUDITION"

    # VOICE_AUDITION -> STORYBOARD_VISUALS with hook selection
    r3 = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "approve", "selected_hook_index": 1, "reason_or_note": "Punchy hook"},
    )
    assert r3.status_code == 200
    assert r3.json()["stage"] == "STORYBOARD_VISUALS"
    assert r3.json()["selected_hook_index"] == 1

    # Zero-Dollar Gate: STORYBOARD_VISUALS -> AVATAR_RENDERING blocked without explicit_approval=True
    gate_blocked = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "approve", "explicit_approval": False},
    )
    assert gate_blocked.status_code == 403

    # Defer keeps stage
    defer_resp = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "defer"},
    )
    assert defer_resp.status_code == 200
    assert defer_resp.json()["stage"] == "STORYBOARD_VISUALS"

    # Zero-Dollar Gate unlocked with explicit_approval=True
    gate_ok = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "approve", "explicit_approval": True},
    )
    assert gate_ok.status_code == 200
    assert gate_ok.json()["stage"] == "AVATAR_RENDERING"

    # Creator memory should contain the approved hook
    mem_resp = await client.get(
        f"/api/v1/pipeline/creators/{creator.id}/memory",
        headers=auth_headers,
    )
    assert mem_resp.status_code == 200
    mem = mem_resp.json()
    assert len(mem["approved_hooks"]) >= 1
    assert any(
        h["hook_text"] == "Stop scrolling if you write Python."
        for h in mem["approved_hooks"]
    )


async def test_reject_transition_and_memory_summary(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    creator, _, job = await _seed_job_fixture(db_session, stage="SCRIPT_REVIEW")

    resp = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "reject", "reason_or_note": "Outdated stat"},
    )
    assert resp.status_code == 200
    assert resp.json()["stage"] == "ARCHIVED_REJECTED"

    # Terminal stage cannot be rejected or advanced again
    again = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/transition",
        headers=auth_headers,
        json={"action": "approve"},
    )
    assert again.status_code == 400

    events = (
        await db_session.execute(
            select(FeedbackEvent).where(FeedbackEvent.job_id == job.id)
        )
    ).scalars().all()
    assert len(events) == 1
    assert events[0].applied_to_memory is True
    assert events[0].swipe_direction == "left"
    assert events[0].raw_feedback == "Outdated stat"

    mem_resp = await client.get(
        f"/api/v1/pipeline/creators/{creator.id}/memory",
        headers=auth_headers,
    )
    assert mem_resp.status_code == 200
    assert any(r["reason"] == "Outdated stat" for r in mem_resp.json()["rejection_reasons"])


async def test_rollback_revision(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    _, _, job = await _seed_job_fixture(db_session, stage="STORYBOARD_VISUALS")
    job.active_revision = 2
    db_session.add(
        ScriptRevision(
            job_id=job.id,
            revision_number=1,
            hooks=[{"display_text": "v1 hook"}],
            body_display_text="v1 body",
            body_phonetic_text="v1 body",
        )
    )
    db_session.add(
        ScriptRevision(
            job_id=job.id,
            revision_number=2,
            hooks=[{"display_text": "v2 hook"}],
            body_display_text="v2 body",
            body_phonetic_text="v2 body",
        )
    )
    await db_session.commit()

    # Invalid target stage rejected
    bad_stage = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/rollback",
        headers=auth_headers,
        json={"revision_number": 1, "target_stage": "AVATAR_RENDERING"},
    )
    assert bad_stage.status_code == 422

    # Missing revision rejected
    missing_rev = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/rollback",
        headers=auth_headers,
        json={"revision_number": 99, "target_stage": "SCRIPT_REVIEW"},
    )
    assert missing_rev.status_code == 404

    # Valid rollback to v1 at VOICE_AUDITION
    ok = await client.post(
        f"/api/v1/pipeline/jobs/{job.id}/rollback",
        headers=auth_headers,
        json={"revision_number": 1, "target_stage": "VOICE_AUDITION"},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["active_revision"] == 1
    assert data["stage"] == "VOICE_AUDITION"


async def test_bulk_transition_enforces_gate(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    _, _, job1 = await _seed_job_fixture(db_session, stage="IDEA_INBOX")
    _, _, job2 = await _seed_job_fixture(db_session, stage="STORYBOARD_VISUALS")
    missing_id = uuid.uuid4()

    resp = await client.post(
        "/api/v1/pipeline/jobs/bulk-transition",
        headers=auth_headers,
        json={
            "job_ids": [str(job1.id), str(job2.id), str(missing_id)],
            "action": "approve",
            "explicit_approval": False,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["succeeded"]) == 1
    assert body["succeeded"][0]["job_id"] == str(job1.id)
    assert body["succeeded"][0]["stage"] == "SCRIPT_REVIEW"
    assert len(body["failed"]) == 2


async def test_asset_download_and_path_traversal_guard(
    client: AsyncClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("ASSET_LOCAL_DIR", str(tmp_path))
    asset_dir = tmp_path / "jobs" / "123"
    asset_dir.mkdir(parents=True)
    wav_file = asset_dir / "hook_1.wav"
    wav_file.write_bytes(b"RIFFdemo-wav-bytes")

    ok = await client.get(
        "/api/v1/pipeline/assets/jobs/123/hook_1.wav/download",
        headers=auth_headers,
    )
    assert ok.status_code == 200
    assert ok.content == b"RIFFdemo-wav-bytes"
    assert 'attachment; filename="hook_1.wav"' in ok.headers.get("content-disposition", "")

    traversal = await client.get(
        "/api/v1/pipeline/assets/jobs/..%2F..%2Fetc%2Fpasswd/download",
        headers=auth_headers,
    )
    assert traversal.status_code in (400, 404)

    missing = await client.get(
        "/api/v1/pipeline/assets/jobs/123/missing.wav/download",
        headers=auth_headers,
    )
    assert missing.status_code == 404


async def test_sse_events_snapshot(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    _, _, job = await _seed_job_fixture(db_session, stage="IDEA_INBOX")

    resp = await client.get(
        "/api/v1/pipeline/events?once=true",
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers.get("content-type", "")
    text = resp.text
    assert "event: snapshot" in text
    data_line = next(line for line in text.splitlines() if line.startswith("data: "))
    payload = json.loads(data_line.removeprefix("data: "))
    assert any(j["id"] == str(job.id) for j in payload["jobs"])
