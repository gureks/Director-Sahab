from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_WORKER_ROOT = str(Path(__file__).resolve().parent.parent)
if _WORKER_ROOT not in sys.path:
    sys.path.insert(0, _WORKER_ROOT)

import httpx
import pytest

from visuals.agentic_renderer import (
    build_hyperframes_html,
    build_remotion_tsx,
    generate_agentic_code_with_llm,
    render_agentic_segment,
    select_renderer,
)
from visuals.segment_processor import build_segment_ffmpeg_command, process_uploaded_segment
from visuals.vision_qa import VisionQAResult, _load_prompt, build_midpoint_ffmpeg_command, run_vision_qa
from visuals.waterfall import apply_micropacing, resolve_segment_visual, subdivide_segment_for_micropacing


def test_micropacing_enforces_1_to_2s_cut_rule() -> None:
    short = {"line_index": 0, "start_ms": 0, "end_ms": 1800, "spoken_text": "Quick hook."}
    short_cuts = subdivide_segment_for_micropacing(short)
    assert len(short_cuts) == 1
    assert short_cuts[0]["start_ms"] == 0
    assert short_cuts[0]["end_ms"] == 1800

    segments = [
        {"line_index": 0, "start_ms": 0, "end_ms": 2500, "spoken_text": "Two and a half seconds."},
        {"line_index": 1, "start_ms": 2500, "end_ms": 7000, "spoken_text": "Four and a half seconds."},
        {"line_index": 2, "start_ms": 7000, "end_ms": 12100, "spoken_text": "Five point one seconds."},
    ]
    paced = apply_micropacing(segments)
    assert paced[0]["start_ms"] == 0
    assert paced[-1]["end_ms"] == 12100

    for idx, cut in enumerate(paced):
        dur = cut["end_ms"] - cut["start_ms"]
        assert 1000 <= dur <= 2000, f"Cut {idx} duration {dur}ms violates 1000-2000ms rule"
        if idx > 0:
            assert cut["start_ms"] == paced[idx - 1]["end_ms"]


@pytest.mark.asyncio
async def test_vision_qa_midpoint_extraction_blank_and_gemini_rejection(tmp_path: Path) -> None:
    cmd = build_midpoint_ffmpeg_command("/tmp/clip.mp4", "/tmp/mid.png", duration_ms=3000)
    assert "-ss" in cmd
    assert "1.500" in cmd
    assert "-vframes" in cmd
    assert "1" in cmd

    # 1) Blank/uniform frame rejection
    blank_res = await run_vision_qa(
        image_bytes=b"\x10" * 512,
        spoken_text="AI chip architecture",
        frame_stats_fn=lambda _: (16.0, 0.5),
    )
    assert blank_res.passed is False
    assert blank_res.reason == "blank_or_uniform_frame"

    # 2) Gemini watermark/semantic mismatch rejection
    def _gemini_reject_handler(request: httpx.Request) -> httpx.Response:
        assert "generativelanguage.googleapis.com" in str(request.url)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": json.dumps({"passed": False, "reason": "shutterstock watermark"})}
                            ]
                        }
                    }
                ]
            },
        )

    video_path = tmp_path / "sample.mp4"
    video_path.write_bytes(b"fake-mp4")
    recorded_cmds: list[list[str]] = []

    async def _fake_runner(exec_cmd: list[str]) -> tuple[int, bytes, bytes]:
        recorded_cmds.append(exec_cmd)
        # Write extracted midpoint PNG bytes to output path (last arg)
        Path(exec_cmd[-1]).write_bytes(b"fake-png-bytes")
        return 0, b"", b""

    rejected_res = await run_vision_qa(
        media_path=video_path,
        spoken_text="Clean GPU wafer",
        duration_ms=2000,
        gemini_api_key="test-gemini-key",
        runner=_fake_runner,
        transport=httpx.MockTransport(_gemini_reject_handler),
        frame_stats_fn=lambda _: (128.0, 42.0),
    )
    assert rejected_res.passed is False
    assert "gemini_rejected:shutterstock watermark" == rejected_res.reason
    assert recorded_cmds and "-ss" in recorded_cmds[0] and "1.000" in recorded_cmds[0]


@pytest.mark.asyncio
async def test_strict_waterfall_order_and_blank_fallback(tmp_path: Path) -> None:
    call_log: list[str] = []

    def _waterfall_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.unsplash.com" in url:
            call_log.append("unsplash_api")
            return httpx.Response(200, json={"results": [{"urls": {"regular": "https://img.example/u.jpg"}}]})
        if "img.example/u.jpg" in url:
            return httpx.Response(200, content=b"bad-watermarked-unsplash")
        if "api.openverse.org" in url:
            call_log.append("openverse_api")
            return httpx.Response(200, json={"results": [{"url": "https://img.example/o.jpg"}]})
        if "img.example/o.jpg" in url:
            return httpx.Response(200, content=b"good-openverse-bytes")
        return httpx.Response(404)

    recorded_ffmpeg: list[list[str]] = []

    async def _fake_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
        recorded_ffmpeg.append(cmd)
        Path(cmd[-1]).write_bytes(b"rendered-mp4")
        return 0, b"", b""

    async def _qa_fn(**kwargs: Any) -> Any:
        from visuals.vision_qa import VisionQAResult

        raw = kwargs.get("image_bytes") or b""
        if b"bad-watermarked" in raw:
            return VisionQAResult(passed=False, reason="gemini_rejected:watermark", mean_luminance=120, luminance_stddev=30)
        return VisionQAResult(passed=True, reason="ok", mean_luminance=120, luminance_stddev=35)

    res = await resolve_segment_visual(
        segment={"line_index": 0, "sub_index": 0, "start_ms": 0, "end_ms": 1500, "spoken_text": "Rocket launch"},
        output_dir=tmp_path / "out1",
        unsplash_access_key="unsplash-key",
        transport=httpx.MockTransport(_waterfall_handler),
        runner=_fake_runner,
        vision_qa_fn=_qa_fn,
    )
    assert call_log == ["unsplash_api", "openverse_api"]
    assert res.source == "openverse"
    assert res.attempted_sources == ["unsplash", "openverse"]
    assert res.rejected_reasons == {"unsplash": "gemini_rejected:watermark"}
    assert res.width == 1080 and res.height == 960

    # Now test full failure -> Playwright -> Blank Frame fallback
    async def _always_empty_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [], "query": {"pages": {}}, "response": {"docs": []}})

    pw_called: list[tuple[str, str]] = []

    async def _fake_pw_capture(url: str, text: str, out: Path) -> Path:
        pw_called.append((url, text))
        out.write_bytes(b"blank-pw-shot")
        return out

    async def _always_fail_qa(**kwargs: Any) -> Any:
        from visuals.vision_qa import VisionQAResult

        return VisionQAResult(passed=False, reason="blank_or_uniform_frame", mean_luminance=5.0, luminance_stddev=0.1)

    fallback_res = await resolve_segment_visual(
        segment={
            "line_index": 1,
            "sub_index": 0,
            "start_ms": 1500,
            "end_ms": 3000,
            "spoken_text": "Benchmark chart",
            "target_url": "https://example.com/article",
        },
        output_dir=tmp_path / "out2",
        unsplash_access_key="unsplash-key",
        transport=httpx.MockTransport(_always_empty_handler),
        runner=_fake_runner,
        playwright_capture_fn=_fake_pw_capture,
        vision_qa_fn=_always_fail_qa,
    )
    assert pw_called == [("https://example.com/article", "Benchmark chart")]
    assert fallback_res.attempted_sources == [
        "unsplash",
        "openverse",
        "wikimedia_archive",
        "playwright_live",
        "blank_fallback",
    ]
    assert fallback_res.source == "blank_fallback"
    assert any("color=c=0x0B0D14:s=1080x960" in " ".join(c) for c in recorded_ffmpeg)


@pytest.mark.asyncio
async def test_agentic_renderer_zachdfilms_local_and_higgsfield_and_remotion(tmp_path: Path) -> None:
    assert select_renderer("zachdfilms") == "hyperframes"
    assert select_renderer("breakdown") == "remotion"
    assert select_renderer({"name": "custom-skill", "style_spec": {"renderer": "remotion"}}) == "remotion"

    html_src = build_hyperframes_html("What if Earth stopped?", "zachdfilms", 1600)
    assert "three-canvas" in html_src
    assert 'width="1080" height="960"' in html_src

    tsx_src = build_remotion_tsx("Inside the GPU", "breakdown", 1500)
    assert "width={1080}" in tsx_src
    assert "height={960}" in tsx_src

    recorded_cmds: list[list[str]] = []

    async def _fake_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
        recorded_cmds.append(cmd)
        for arg in cmd:
            if arg.endswith(".mp4"):
                Path(arg).write_bytes(b"mp4")
        return 0, b"", b""

    # 1) Local $0 zachdfilms with CLI missing -> clean fallback
    local_res = await render_agentic_segment(
        spoken_text="What if Earth stopped?",
        style_skill="zachdfilms",
        duration_ms=1600,
        output_path=tmp_path / "zach_local.mp4",
        higgsfield_api_key="",
        runner=_fake_runner,
        which_fn=lambda _: None,
    )
    assert local_res.renderer == "pillow_ffmpeg_fallback"
    assert local_res.cost_usd == 0.0
    assert local_res.width == 1080 and local_res.height == 960
    assert "three-canvas" in local_res.composition_source

    # 2) Optional Higgsfield when HIGGSFIELD_API_KEY is configured
    def _higgsfield_handler(request: httpx.Request) -> httpx.Response:
        if "api.higgsfield.ai" in str(request.url):
            assert request.headers["Authorization"] == "Bearer hf-secret"
            return httpx.Response(200, json={"video_url": "https://cdn.higgsfield.ai/v.mp4", "cost_usd": 0.08})
        return httpx.Response(200, content=b"higgsfield-mp4-bytes")

    hf_res = await render_agentic_segment(
        spoken_text="What if Earth stopped?",
        style_skill="zachdfilms",
        duration_ms=1600,
        output_path=tmp_path / "zach_hf.mp4",
        higgsfield_api_key="hf-secret",
        transport=httpx.MockTransport(_higgsfield_handler),
    )
    assert hf_res.renderer == "higgsfield"
    assert hf_res.cost_usd == 0.08
    assert (tmp_path / "zach_hf.mp4").read_bytes() == b"higgsfield-mp4-bytes"

    # 3) Remotion CLI invoked when binary is available
    rem_res = await render_agentic_segment(
        spoken_text="Chip breakdown",
        style_skill="breakdown",
        duration_ms=1500,
        output_path=tmp_path / "rem.mp4",
        runner=_fake_runner,
        which_fn=lambda name: "/usr/local/bin/remotion" if name == "remotion" else None,
    )
    assert rem_res.renderer == "remotion"
    assert any("--width=1080" in cmd and "--height=960" in cmd for cmd in recorded_cmds)


@pytest.mark.asyncio
async def test_segment_processor_1080x960_center_crop_and_duration(tmp_path: Path) -> None:
    cmd = build_segment_ffmpeg_command(
        input_path="/tmp/upload.png",
        output_path="/tmp/out.mp4",
        duration_ms=1750,
    )
    assert "-loop" in cmd
    assert "-t" in cmd
    assert "1.750" in cmd
    vf_idx = cmd.index("-vf") + 1
    assert "scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960:(iw-1080)/2:(ih-960)/2" in cmd[vf_idx]

    async def _fake_runner(exec_cmd: list[str]) -> tuple[int, bytes, bytes]:
        Path(exec_cmd[-1]).write_bytes(b"cropped-mp4")
        return 0, b"", b""

    res = await process_uploaded_segment(
        input_path=tmp_path / "clip.mov",
        output_path=tmp_path / "seg.mp4",
        duration_ms=1420,
        runner=_fake_runner,
    )
    assert res["width"] == 1080
    assert res["height"] == 960
    assert res["duration_ms"] == 1420
    assert "-loop" not in res["command"]
    assert "1.420" in res["command"]


@pytest.mark.asyncio
async def test_prompt_loader_env_override_and_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    custom_dir = tmp_path / "custom_prompts"
    custom_dir.mkdir()
    (custom_dir / "vision_qa.md").write_text(
        "# Comment header\nCUSTOM QA: {{prompt_context}}",
        encoding="utf-8",
    )
    monkeypatch.setenv("PROMPTS_DIR", str(custom_dir))
    loaded = _load_prompt("vision_qa", fallback="FALLBACK {{prompt_context}}", prompt_context="GPU wafer")
    assert loaded == "CUSTOM QA: GPU wafer"

    monkeypatch.setenv("PROMPTS_DIR", str(tmp_path / "missing_dir"))
    fallback_loaded = _load_prompt("vision_qa", fallback="FALLBACK {{prompt_context}}", prompt_context="GPU wafer")
    assert fallback_loaded == "FALLBACK GPU wafer"


@pytest.mark.asyncio
async def test_agentic_llm_passes_full_skill_template_media_and_qa_self_heal(tmp_path: Path) -> None:
    long_tail = "FULL_SPEC_TAIL_MARKER_XYZ"
    full_markdown = ("A" * 2400) + "\n" + long_tail
    template_html = "<div class='ref-template'>{{content}}</div>"
    media_url = "https://cdn.example.com/approved-broll.jpg"

    captured_prompts: list[str] = []

    def _gemini_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        prompt_text = body["contents"][0]["parts"][0]["text"]
        captured_prompts.append(prompt_text)
        if len(captured_prompts) == 1:
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "<html><body>v1</body></html>"}]}}]},
            )
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "<html><body>v2-healed</body></html>"}]}}]},
        )

    skill_payload = {
        "name": "minimal-graphics",
        "raw_markdown": full_markdown,
        "style_spec": {
            "slug": "minimal-graphics",
            "renderer": "hyperframes",
            "template_html": template_html,
        },
    }

    # Direct LLM call verifies no 2000-char truncation, template_html, and media_asset_url
    direct_code = await generate_agentic_code_with_llm(
        spoken_text="Watch this chip scale.",
        renderer="hyperframes",
        preset="minimal-graphics",
        duration_ms=1500,
        style_skill=skill_payload,
        media_asset_url=media_url,
        gemini_api_key="gem-key",
        transport=httpx.MockTransport(_gemini_handler),
    )
    assert "<html><body>v1</body></html>" in (direct_code or "")
    assert "object-fit:contain" in (direct_code or "")
    assert long_tail in captured_prompts[0]
    assert template_html in captured_prompts[0]
    assert media_url in captured_prompts[0]

    # Reset and test 1-retry Vision QA self-heal loop inside render_agentic_segment
    captured_prompts.clear()
    render_calls: list[list[str]] = []
    qa_calls: list[dict[str, Any]] = []

    async def _fake_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
        render_calls.append(cmd)
        Path(cmd[-1]).write_bytes(b"rendered-mp4")
        return 0, b"", b""

    async def _fake_qa(**kwargs: Any) -> VisionQAResult:
        qa_calls.append(kwargs)
        return VisionQAResult(
            passed=False,
            reason="caption overlaps center",
            mean_luminance=110.0,
            luminance_stddev=25.0,
        )

    healed_res = await render_agentic_segment(
        spoken_text="Watch this chip scale.",
        style_skill=skill_payload,
        duration_ms=1500,
        output_path=tmp_path / "healed.mp4",
        runner=_fake_runner,
        transport=httpx.MockTransport(_gemini_handler),
        which_fn=lambda name: "/usr/local/bin/hyperframes" if name == "hyperframes" else None,
        media_asset_url=media_url,
        gemini_api_key="gem-key",
        vision_qa_fn=_fake_qa,
    )
    assert len(render_calls) == 2
    assert len(qa_calls) == 1
    assert len(captured_prompts) == 2
    assert "caption overlaps center" in captured_prompts[1]
    assert healed_res.renderer == "hyperframes"
    assert "<html><body>v2-healed</body></html>" in healed_res.composition_source


@pytest.mark.asyncio
async def test_style_skill_runs_media_waterfall_first_and_copies_asset(tmp_path: Path) -> None:
    waterfall_hits: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.unsplash.com" in url:
            waterfall_hits.append("unsplash")
            return httpx.Response(200, json={"results": [{"urls": {"regular": "https://img.example/hero.jpg"}}]})
        if "img.example/hero.jpg" in url:
            return httpx.Response(200, content=b"valid-hero-image-bytes")
        return httpx.Response(404)

    async def _fake_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
        Path(cmd[-1]).write_bytes(b"rendered-mp4")
        return 0, b"", b""

    async def _always_ok_qa(**kwargs: Any) -> Any:
        from visuals.vision_qa import VisionQAResult

        return VisionQAResult(passed=True, reason="ok", mean_luminance=120, luminance_stddev=30)

    res = await resolve_segment_visual(
        segment={
            "line_index": 0,
            "sub_index": 0,
            "start_ms": 0,
            "end_ms": 1500,
            "spoken_text": "Local inference latency dropped sharply",
            "style_skill": {"name": "minimal-graphics", "style_spec": {"renderer": "hyperframes"}},
        },
        output_dir=tmp_path / "out_skill_media",
        unsplash_access_key="u-key",
        transport=httpx.MockTransport(_handler),
        runner=_fake_runner,
        vision_qa_fn=_always_ok_qa,
    )
    assert waterfall_hits == ["unsplash"]
    assert res.attempted_sources == ["unsplash"]
    assert res.source.startswith("unsplash+")
    assert (tmp_path / "out_skill_media" / "_build_seg_0_0" / "asset.png").is_file()
