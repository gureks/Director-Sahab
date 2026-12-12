"""Unit tests for 3-stage source harvester, video replicator, duration clamping, and repo stock suppression."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image

from research.harvester import (
    HarvestedAsset,
    download_and_filter_assets,
    extract_full_source_and_candidates,
    harvest_source_assets,
    is_software_or_repo_url,
)
from research.video_replicator import build_video_replication_package, detect_scene_cut_timestamps
from visuals.pipeline_task import clamp_segments_to_duration
from visuals.vision_qa import VisionQAResult
from visuals.waterfall import resolve_segment_visual


def _png_bytes(width: int, height: int, color: tuple[int, int, int] = (30, 80, 160)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def test_is_software_or_repo_url() -> None:
    assert is_software_or_repo_url("https://github.com/tiann/iDroid") is True
    assert is_software_or_repo_url("https://gitlab.com/org/repo") is True
    assert is_software_or_repo_url("https://pypi.org/project/fastapi") is True
    assert is_software_or_repo_url("https://nytimes.com/2026/news") is False
    assert is_software_or_repo_url(None) is False


@pytest.mark.asyncio
async def test_harvester_github_and_asset_filtering(tmp_path: Path) -> None:
    large_png = _png_bytes(640, 480)
    small_png = _png_bytes(120, 120)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.github.com/repos/tiann/iDroid" in url and "/contents/" not in url:
            return httpx.Response(200, json={"stargazers_count": 4200, "description": "iOS on Android"})
        if "api.github.com/repos/tiann/iDroid/releases/latest" in url:
            return httpx.Response(200, json={"tag_name": "v1.0.0"})
        if "raw.githubusercontent.com/tiann/iDroid/main/README.md" in url:
            md = "# iDroid\n\n## Architecture\n![Arch](https://example.com/arch.png)\n![Badge](https://img.shields.io/badge/build-passing-green)"
            return httpx.Response(200, text=md)
        if "github.com/tiann/iDroid" in url:
            html = """
            <html><head><meta property="og:image" content="https://example.com/hero.png"/></head>
            <body>
              <h2>Architecture</h2>
              <img src="https://example.com/arch.png" />
              <img src="https://example.com/small.png" />
              <img src="https://avatars.githubusercontent.com/u/1?v=4" />
            </body></html>
            """
            return httpx.Response(200, text=html)
        if url == "https://example.com/arch.png":
            return httpx.Response(200, content=large_png, headers={"content-type": "image/png"})
        if url == "https://example.com/hero.png":
            return httpx.Response(200, content=large_png, headers={"content-type": "image/png"})
        if url == "https://example.com/small.png":
            return httpx.Response(200, content=small_png, headers={"content-type": "image/png"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        full_markdown, metadata, candidates = await extract_full_source_and_candidates("https://github.com/tiann/iDroid", client)
        assert metadata["stars"] == 4200
        assert "iDroid" in full_markdown

        downloaded = await download_and_filter_assets(candidates, tmp_path, client)
        # small.png (<400px), shields.io, and avatars.githubusercontent.com are excluded
        assert len(downloaded) >= 1
        assert all(a.width >= 400 for a in downloaded)
        assert any("Architecture" in a.heading or "Hero" in a.heading for a in downloaded)

    async def fake_crops(url: str, out_dir: Path) -> list[HarvestedAsset]:
        crop_file = out_dir / "dom_crop_1_hero.png"
        crop_file.write_bytes(large_png)
        return [HarvestedAsset(path=str(crop_file), source_url=url, heading="Hero/Title", kind="dom_crop", width=1080, height=960)]

    res = await harvest_source_assets(
        "https://github.com/tiann/iDroid",
        tmp_path / "full",
        transport=transport,
        playwright_crops_fn=fake_crops,
    )
    assert res.is_software_repo is True
    assert any(a.kind == "dom_crop" for a in res.assets)


@pytest.mark.asyncio
async def test_video_replicator_builds_beat_blueprint(tmp_path: Path) -> None:
    vid = tmp_path / "ref.mp4"
    vid.write_bytes(b"fake_mp4")

    async def fake_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
        if "showinfo" in " ".join(cmd):
            return 0, b"", b"[Parsed_showinfo_1] n:0 pts_time:0.000\n[Parsed_showinfo_1] n:1 pts_time:2.800\n[Parsed_showinfo_1] n:2 pts_time:6.500"
        if "-vframes" in cmd:
            Path(cmd[-1]).write_bytes(_png_bytes(640, 480))
            return 0, b"", b""
        return 0, b"", b""

    cuts = await detect_scene_cut_timestamps(vid, runner=fake_runner)
    assert cuts == [0.0, 2.8, 6.5]

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        blueprint = [
            {"beat": 1, "time": "0.0s-2.8s", "visual_type": "live_article_highlight", "hook_mechanic": "contrarian_claim"},
            {"beat": 2, "time": "2.8s-6.5s", "visual_type": "github_code_zoom", "hook_mechanic": "technical_mechanism"},
        ]
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(blueprint)}]}}]},
        )

    pkg = await build_video_replication_package(
        video_path=vid,
        out_dir=tmp_path / "rep",
        transcript_words=[
            {"word": "iDroid", "start": 0.0, "end": 0.4},
            {"word": "boots", "start": 0.5, "end": 0.8},
            {"word": "iOS", "start": 0.9, "end": 1.2},
            {"word": "on", "start": 1.3, "end": 1.5},
            {"word": "Android.", "start": 1.6, "end": 2.0},
        ],
        transcript_text="iDroid boots iOS on Android.",
        gemini_api_key="test-key",
        runner=fake_runner,
        transport=httpx.MockTransport(gemini_handler),
    )
    assert len(pkg["beat_blueprint"]) == 2
    assert pkg["beat_blueprint"][0]["visual_type"] == "live_article_highlight"
    assert pkg["wpm"] > 0


def test_clamp_segments_to_duration() -> None:
    raw = [{"line_index": i, "start_ms": i * 1500, "end_ms": (i + 1) * 1500} for i in range(17)]
    clamped = clamp_segments_to_duration(raw, 34960 + 300)
    assert clamped[0]["start_ms"] == 0
    assert clamped[-1]["end_ms"] == 35260


@pytest.mark.asyncio
async def test_waterfall_suppresses_stock_photos_for_github_repo(tmp_path: Path) -> None:
    shot_bytes = _png_bytes(1080, 960)

    async def fake_qa(**kwargs: Any) -> VisionQAResult:
        return VisionQAResult(passed=True, reason="ok", mean_luminance=120.0, luminance_stddev=30.0)

    async def fake_pw(url: str, text: str, path: Path) -> Path:
        path.write_bytes(shot_bytes)
        return path

    async def fake_ffmpeg(cmd: list[str]) -> tuple[int, bytes, bytes]:
        Path(cmd[-1]).write_bytes(b"mp4")
        return 0, b"", b""

    res = await resolve_segment_visual(
        segment={
            "line_index": 0,
            "sub_index": 0,
            "start_ms": 0,
            "end_ms": 1500,
            "spoken_text": "Run iOS apps on Android with iDroid",
            "source_url": "https://github.com/tiann/iDroid",
        },
        output_dir=tmp_path,
        unsplash_access_key="fake-unsplash",
        runner=fake_ffmpeg,
        playwright_capture_fn=fake_pw,
        vision_qa_fn=fake_qa,
    )
    assert "unsplash" not in res.attempted_sources
    assert "openverse" not in res.attempted_sources
    assert res.rejected_reasons.get("stock_photos") == "suppressed_for_software_repo"
    assert res.source == "playwright_live"
