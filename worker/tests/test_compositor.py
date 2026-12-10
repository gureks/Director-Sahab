import json
import random
import sys
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

_WORKER_ROOT = str(Path(__file__).resolve().parent.parent)
if _WORKER_ROOT not in sys.path:
    sys.path.insert(0, _WORKER_ROOT)

import httpx
import pytest

from compositor.ffmpeg_stitcher import (
    SubtitleCue,
    build_split_screen_ffmpeg_command,
    composite_split_screen,
    generate_center_seam_ass,
)
from compositor.heygen_client import (
    HeyGenClient,
    HeyGenGateError,
    calculate_heygen_cost_usd,
)
from compositor.look_shuffler import (
    assign_job_avatar_look,
    choose_non_repeating_look,
    select_and_update_look,
)


def test_non_repeating_4_look_shuffler() -> None:
    pool = ["look_a", "look_b", "look_c", "look_d"]
    rng = random.Random(42)
    last_look: str | None = None

    for _ in range(30):
        chosen = choose_non_repeating_look(pool, last_look, rng=rng)
        assert chosen in pool
        if last_look is not None:
            assert chosen != last_look
        last_look = chosen


def test_look_shuffler_single_item_and_empty_pool() -> None:
    assert choose_non_repeating_look(["only_look"], "only_look") == "only_look"
    with pytest.raises(ValueError):
        choose_non_repeating_look([], None)


@pytest.mark.asyncio
async def test_assign_job_avatar_look_updates_creator_and_job() -> None:
    creator = SimpleNamespace(
        heygen_look_pool=["look_1", "look_2", "look_3", "look_4"],
        last_used_look="look_2",
    )
    job = SimpleNamespace(chosen_avatar_look=None)

    chosen = await assign_job_avatar_look(creator, job, db=None, rng=random.Random(7))
    assert chosen != "look_2"
    assert creator.last_used_look == chosen
    assert job.chosen_avatar_look == chosen

    # Sync helper also works identically
    second = select_and_update_look(creator, job, rng=random.Random(8))
    assert second != chosen
    assert creator.last_used_look == second
    assert job.chosen_avatar_look == second


@pytest.mark.asyncio
async def test_heygen_client_hard_zero_dollar_gate() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={"video_id": "should-never-run"})

    client = HeyGenClient(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(HeyGenGateError):
        await client.submit_avatar_job(
            avatar_id="look_1",
            audio_url="https://cdn.example.com/audio.wav",
            stage="AVATAR_RENDERING",
            explicit_approval=False,
        )

    with pytest.raises(HeyGenGateError):
        await client.render_avatar(
            avatar_id="look_1",
            audio_url="https://cdn.example.com/audio.wav",
            stage="STORYBOARD_VISUALS",
            explicit_approval=True,
            workspace_id=uuid.uuid4(),
        )

    assert called is False


@pytest.mark.asyncio
async def test_heygen_client_avatar_iii_flow_and_cost_logging(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HEYGEN_API_KEY", "secret-heygen-key")
    monkeypatch.setenv("HEYGEN_API_URL", "https://mock.heygen.local/v3/videos")
    monkeypatch.setenv("HEYGEN_COST_PER_SEC_USD", "0.015")

    captured_requests: list[dict] = []
    poll_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        if request.method == "POST" and str(request.url) == "https://mock.heygen.local/v3/videos":
            assert request.headers.get("X-Api-Key") == "secret-heygen-key"
            body = json.loads(request.content.decode("utf-8"))
            captured_requests.append(body)
            return httpx.Response(200, json={"data": {"video_id": "vid_123"}})

        if request.method == "GET" and str(request.url) == "https://mock.heygen.local/v3/videos/vid_123":
            poll_count += 1
            if poll_count == 1:
                return httpx.Response(200, json={"data": {"status": "processing"}})
            return httpx.Response(
                200,
                json={
                    "data": {
                        "status": "completed",
                        "video_url": "https://mock.heygen.local/downloads/vid_123.mp4",
                        "duration": 40,
                    }
                },
            )

        if request.method == "GET" and str(request.url) == "https://mock.heygen.local/downloads/vid_123.mp4":
            return httpx.Response(200, content=b"FAKE_MP4_BYTES")

        return httpx.Response(404)

    logged_entries: list[dict] = []
    client = HeyGenClient(
        transport=httpx.MockTransport(handler),
        usd_to_inr_rate="92.69",
    )
    out_mp4 = tmp_path / "avatar.mp4"

    result = await client.render_avatar(
        avatar_id="look_3",
        audio_url="https://cdn.example.com/voice.wav",
        stage="AVATAR_RENDERING",
        explicit_approval=True,
        workspace_id=uuid.uuid4(),
        job_id=uuid.uuid4(),
        output_path=out_mp4,
        poll_interval_sec=0.0,
        max_attempts=5,
        cost_logger=logged_entries.append,
    )

    assert len(captured_requests) == 1
    assert captured_requests[0] == {
        "engine": {"type": "avatar_iii"},
        "avatar_id": "look_3",
        "audio_url": "https://cdn.example.com/voice.wav",
        "resolution": "1080p",
    }
    assert poll_count == 2
    assert out_mp4.read_bytes() == b"FAKE_MP4_BYTES"
    assert result.video_id == "vid_123"
    assert result.cost_usd == Decimal("0.6000")
    assert calculate_heygen_cost_usd(40) == Decimal("0.6000")
    assert len(logged_entries) == 1
    assert logged_entries[0]["step_name"] == "heygen_avatar_render"
    assert logged_entries[0]["model_name"] == "heygen-avatar-iii"
    assert logged_entries[0]["input_tokens"] == 40


def test_generate_center_seam_ass_and_ffmpeg_stitcher_command(tmp_path: Path) -> None:
    ass_path = tmp_path / "captions.ass"
    cues = [
        SubtitleCue(start_ms=0, end_ms=1450, text="AI inference just got 10x faster."),
        {"start_ms": 1450, "end_ms": 3100, "spoken_text": "Here is how it works."},
    ]
    generated = generate_center_seam_ass(cues, ass_path)
    content = generated.read_text(encoding="utf-8")

    assert "PlayResX: 1080" in content
    assert "PlayResY: 1920" in content
    assert "\\pos(540,960)" in content
    assert "Dialogue: 0,0:00:00.00,0:00:01.45,CenterSeam" in content
    assert "Here is how it works." in content

    executed_cmds: list[list[str]] = []

    def fake_runner(cmd: list[str], **kwargs: object) -> SimpleNamespace:
        executed_cmds.append(cmd)
        return SimpleNamespace(returncode=0)

    output_mp4 = tmp_path / "final_1080x1920.mp4"
    result_path = composite_split_screen(
        broll_path=tmp_path / "broll.mp4",
        avatar_path=tmp_path / "avatar.mp4",
        output_path=output_mp4,
        cues=cues,
        runner=fake_runner,
    )

    assert result_path == output_mp4
    assert len(executed_cmds) == 1
    cmd = executed_cmds[0]
    joined = " ".join(cmd)
    assert "scale=1080:960" in joined
    assert "vstack=inputs=2" in joined
    assert "ass=" in joined
    assert "noise=alls=2:allf=t+u" in joined
    assert "eq=brightness=0.005:contrast=1.01:saturation=1.01" in joined
    assert "-map_metadata -1" in joined

    # Also verify drawtext seam fallback when no ass_path is provided
    drawtext_cmd = build_split_screen_ffmpeg_command(
        broll_path=tmp_path / "broll.mp4",
        avatar_path=tmp_path / "avatar.mp4",
        output_path=output_mp4,
        drawtext_caption="Breaking Benchmark",
    )
    assert "drawtext=text='Breaking Benchmark'" in " ".join(drawtext_cmd)
    assert "y=960-(text_h/2)" in " ".join(drawtext_cmd)
