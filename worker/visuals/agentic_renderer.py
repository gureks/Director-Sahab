"""Agentic HyperFrames & Remotion renderer for StyleSkill motion presets.

Supports all 6 built-in claude-animate-skills (`zachdfilms`, `minimal-graphics`,
`stick-figure`, `breakdown`, `map-route`, `graph`) plus custom SKILL.md specs.
Uses 100% local Three.js/HTML5 Canvas 3D + FFmpeg ($0) for `zachdfilms` by default,
with optional HIGGSFIELD_API_KEY support when configured.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import shutil
import tempfile
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.telemetry import extract_gemini_tokens, log_worker_llm_usage
from .vision_qa import VisionQAResult, _load_prompt, run_vision_qa

_MEDIA_SAFETY_STYLE = (
    "<style id='ds-media-safety'>"
    "img,video{object-fit:contain!important;max-width:100%;max-height:100%;}"
    ".highlight,.highlight-box,.callout-box,[class*='highlight']{"
    "background:rgba(245,158,11,0.18)!important;border:2px solid #F59E0B!important;}"
    "</style>"
)


def _inject_media_safety_css(html_code: str) -> str:
    """Enforce object-fit: contain and capped translucent amber highlight boxes."""
    if "ds-media-safety" in html_code:
        return html_code
    if "</head>" in html_code.lower():
        idx = html_code.lower().index("</head>")
        return html_code[:idx] + _MEDIA_SAFETY_STYLE + html_code[idx:]
    return _MEDIA_SAFETY_STYLE + html_code

TARGET_WIDTH = 1080
TARGET_HEIGHT = 960
DEFAULT_FPS = 30

HYPERFRAMES_PRESETS = {"zachdfilms", "minimal-graphics", "stick-figure"}
REMOTION_PRESETS = {"breakdown", "map-route", "graph"}
ALL_STYLE_PRESETS = HYPERFRAMES_PRESETS | REMOTION_PRESETS

HIGGSFIELD_API_URL = "https://api.higgsfield.ai/v1/videos/generations"

SubprocessRunner = Callable[[list[str]], Awaitable[tuple[int, bytes, bytes]]]
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RenderResult:
    """Result metadata from rendering an agentic motion segment."""

    output_path: str
    renderer: str
    preset: str
    width: int
    height: int
    duration_ms: int
    cost_usd: float
    composition_source: str


async def _default_runner(cmd: list[str]) -> tuple[int, bytes, bytes]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return proc.returncode or 0, stdout, stderr


def extract_preset_name(style_skill: str | dict[str, Any] | None) -> str:
    """Extract normalized preset slug from a StyleSkill dict or preset string."""
    if isinstance(style_skill, str):
        return style_skill.strip().lower()
    if isinstance(style_skill, dict):
        spec = style_skill.get("style_spec") if isinstance(style_skill.get("style_spec"), dict) else style_skill
        slug = spec.get("slug") or style_skill.get("name") or spec.get("motion_preset") or "minimal-graphics"
        return str(slug).strip().lower()
    return "minimal-graphics"


def select_renderer(style_skill: str | dict[str, Any] | None) -> str:
    """Select 'remotion' or 'hyperframes' from a StyleSkill definition or preset name."""
    if isinstance(style_skill, dict):
        spec = style_skill.get("style_spec") if isinstance(style_skill.get("style_spec"), dict) else style_skill
        explicit = spec.get("renderer") or style_skill.get("renderer")
        if explicit in {"remotion", "hyperframes"}:
            return str(explicit)
    preset = extract_preset_name(style_skill)
    if preset in REMOTION_PRESETS:
        return "remotion"
    return "hyperframes"


def _extract_palette(style_skill: str | dict[str, Any] | None) -> dict[str, str]:
    default_palette = {"bg": "#0B0D14", "accent": "#F59E0B", "text": "#FFFFFF"}
    if not isinstance(style_skill, dict):
        return default_palette
    spec = style_skill.get("style_spec") if isinstance(style_skill.get("style_spec"), dict) else style_skill
    palette = spec.get("palette")
    if isinstance(palette, dict):
        return {
            "bg": str(palette.get("bg", default_palette["bg"])),
            "accent": str(palette.get("accent", default_palette["accent"])),
            "text": str(palette.get("text", default_palette["text"])),
        }
    return default_palette


def build_hyperframes_html(
    spoken_text: str,
    preset: str,
    duration_ms: int,
    style_skill: str | dict[str, Any] | None = None,
) -> str:
    """Generate deterministic 1080x960 HyperFrames HTML/CSS/Three.js composition."""
    safe_text = html.escape(spoken_text.strip() or "Visual Beat")
    palette = _extract_palette(style_skill)
    duration_s = max(0.5, duration_ms / 1000.0)

    if preset == "zachdfilms":
        # 100% local ($0) Three.js / HTML5 Canvas 3D dramatic explainer scene
        scene_block = """
  <canvas id="three-canvas" width="1080" height="960"></canvas>
  <script>
    (function() {
      const canvas = document.getElementById('three-canvas');
      const ctx = canvas.getContext('2d');
      let angle = 0;
      function draw() {
        ctx.fillStyle = '%s';
        ctx.fillRect(0, 0, 1080, 960);
        const cx = 540, cy = 480, r = 190;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(angle);
        ctx.strokeStyle = '%s';
        ctx.lineWidth = 6;
        for (let i = 0; i < 6; i++) {
          ctx.rotate(Math.PI / 3);
          ctx.strokeRect(-r / 2, -r / 2, r, r);
        }
        ctx.restore();
        angle += 0.025;
        requestAnimationFrame(draw);
      }
      draw();
    })();
  </script>""" % (
            palette["bg"],
            palette["accent"],
        )
    elif preset == "stick-figure":
        scene_block = """
  <svg width="1080" height="960" viewBox="0 0 1080 960" xmlns="http://www.w3.org/2000/svg">
    <rect width="1080" height="960" fill="%s"/>
    <circle cx="540" cy="340" r="54" stroke="%s" stroke-width="10" fill="none"/>
    <line x1="540" y1="394" x2="540" y2="590" stroke="%s" stroke-width="10"/>
    <line x1="540" y1="450" x2="430" y2="520" stroke="%s" stroke-width="10"/>
    <line x1="540" y1="450" x2="650" y2="410" stroke="%s" stroke-width="10"/>
    <line x1="540" y1="590" x2="460" y2="730" stroke="%s" stroke-width="10"/>
    <line x1="540" y1="590" x2="620" y2="730" stroke="%s" stroke-width="10"/>
  </svg>""" % (
            palette["bg"],
            palette["text"],
            palette["text"],
            palette["text"],
            palette["accent"],
            palette["text"],
            palette["text"],
        )
    else:
        scene_block = f"""
  <div class="minimal-dot-stage">
    <div class="accent-orb"></div>
  </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width={TARGET_WIDTH}, height={TARGET_HEIGHT}" />
  <title>HyperFrames - {html.escape(preset)}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      width: {TARGET_WIDTH}px;
      height: {TARGET_HEIGHT}px;
      overflow: hidden;
      background: {palette["bg"]};
      color: {palette["text"]};
      font-family: Impact, Inter, sans-serif;
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .caption {{
      position: absolute;
      inset: auto 64px 96px 64px;
      text-align: center;
      font-size: 56px;
      font-weight: 900;
      line-height: 1.15;
      color: {palette["text"]};
      text-shadow: 0 4px 18px rgba(0,0,0,0.85);
      animation: popIn {min(0.45, max(0.2, duration_s * 0.45)):.2f}s ease-out 0s forwards;
    }}
    .accent-orb {{
      width: 240px;
      height: 240px;
      border-radius: 9999px;
      background: radial-gradient(circle, {palette["accent"]} 0%, transparent 70%);
      animation: pulseMove {min(0.9, max(0.3, duration_s * 0.85)):.2f}s ease-in-out 0s infinite alternate;
    }}
    @keyframes popIn {{
      from {{ opacity: 0; transform: scale(0.92); }}
      to {{ opacity: 1; transform: scale(1); }}
    }}
    @keyframes pulseMove {{
      from {{ transform: translateX(-80px) scale(0.95); }}
      to {{ transform: translateX(80px) scale(1.1); }}
    }}
  </style>
</head>
<body data-preset="{html.escape(preset)}" data-duration-ms="{duration_ms}">
  {scene_block}
  <div class="caption">{safe_text}</div>
</body>
</html>
"""


def build_remotion_tsx(
    spoken_text: str,
    preset: str,
    duration_ms: int,
    style_skill: str | dict[str, Any] | None = None,
) -> str:
    """Generate deterministic 1080x960 Remotion React composition."""
    palette = _extract_palette(style_skill)
    frames = max(1, round(duration_ms * DEFAULT_FPS / 1000.0))
    safe_text_json = json.dumps(spoken_text.strip() or "Visual Beat")
    safe_preset_json = json.dumps(preset)

    return f"""import React from "react";
import {{ AbsoluteFill, Composition, interpolate, registerRoot, useCurrentFrame }} from "remotion";

export const AgenticScene: React.FC = () => {{
  const frame = useCurrentFrame();
  const animEndFrame = Math.max(1, Math.round({frames} * 0.85));
  const progress = interpolate(frame, [0, animEndFrame], [0, 1], {{ extrapolateRight: "clamp" }});
  const scale = 0.92 + progress * 0.08;

  return (
    <AbsoluteFill
      style={{{{
        width: {TARGET_WIDTH},
        height: {TARGET_HEIGHT},
        backgroundColor: "{palette["bg"]}",
        color: "{palette["text"]}",
        justifyContent: "center",
        alignItems: "center",
        fontFamily: "Inter, sans-serif",
        padding: 64,
      }}}}
      data-preset={{{safe_preset_json}}}
    >
      <div
        style={{{{
          width: `${{Math.round(progress * 100)}}%`,
          height: 10,
          backgroundColor: "{palette["accent"]}",
          borderRadius: 999,
          marginBottom: 40,
        }}}}
      />
      <h1
        style={{{{
          fontSize: 54,
          fontWeight: 800,
          textAlign: "center",
          transform: `scale(${{scale}})`,
        }}}}
      >
        {{{safe_text_json}}}
      </h1>
    </AbsoluteFill>
  );
}};

export const RemotionRoot: React.FC = () => (
  <Composition
    id="AgenticSegment"
    component={{AgenticScene}}
    durationInFrames={{{frames}}}
    fps={{{DEFAULT_FPS}}}
    width={{{TARGET_WIDTH}}}
    height={{{TARGET_HEIGHT}}}
  />
);

registerRoot(RemotionRoot);
"""


async def render_via_higgsfield(
    spoken_text: str,
    duration_ms: int,
    output_path: Path,
    api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> RenderResult | None:
    """Optionally render `zachdfilms` segment via Higgsfield when HIGGSFIELD_API_KEY is set."""
    resolved_key = (api_key if api_key is not None else os.getenv("HIGGSFIELD_API_KEY", "")).strip()
    if not resolved_key:
        return None

    async with httpx.AsyncClient(timeout=30.0, transport=transport) as client:
        resp = await client.post(
            HIGGSFIELD_API_URL,
            headers={"Authorization": f"Bearer {resolved_key}"},
            json={
                "prompt": spoken_text,
                "width": TARGET_WIDTH,
                "height": TARGET_HEIGHT,
                "duration_ms": duration_ms,
                "style": "zachdfilms",
            },
        )
        resp.raise_for_status()
        payload = resp.json()
        video_url = payload.get("video_url")
        if video_url:
            dl = await client.get(str(video_url))
            dl.raise_for_status()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(dl.content)
        elif payload.get("video_bytes_hex"):
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(bytes.fromhex(payload["video_bytes_hex"]))

    return RenderResult(
        output_path=str(output_path),
        renderer="higgsfield",
        preset="zachdfilms",
        width=TARGET_WIDTH,
        height=TARGET_HEIGHT,
        duration_ms=duration_ms,
        cost_usd=float(payload.get("cost_usd", 0.05)),
        composition_source=json.dumps({"provider": "higgsfield", "prompt": spoken_text}),
    )


async def _render_pillow_ffmpeg_fallback(
    spoken_text: str,
    preset: str,
    duration_ms: int,
    output_path: Path,
    palette: dict[str, str],
    runner: SubprocessRunner,
) -> None:
    """Render a deterministic 1080x960 MP4 using Pillow (if available) + FFmpeg."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration_s = f"{max(0.1, duration_ms / 1000.0):.3f}"
    frame_path = Path(tempfile.mkstemp(suffix=".png")[1])

    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore[import-not-found]
        import textwrap

        img = Image.new("RGB", (TARGET_WIDTH, TARGET_HEIGHT), palette["bg"])
        draw = ImageDraw.Draw(img)
        draw.rectangle([48, 48, TARGET_WIDTH - 48, TARGET_HEIGHT - 48], outline=palette["accent"], width=8)
        draw.rectangle([48, 48, TARGET_WIDTH - 48, 128], fill=palette["accent"])
        try:
            title_font = ImageFont.load_default(size=36)
            body_font = ImageFont.load_default(size=48)
        except TypeError:
            title_font = ImageFont.load_default()
            body_font = ImageFont.load_default()
        draw.text((80, 68), f"STYLE: {preset.upper()}", fill=palette["bg"], font=title_font)
        wrapped = textwrap.fill(spoken_text.strip() or preset, width=26)
        draw.multiline_text((90, 260), wrapped, fill=palette["text"], font=body_font, spacing=18)
        img.save(frame_path)
        cmd = [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            str(frame_path),
            "-t",
            duration_s,
            "-vf",
            f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}",
            "-r",
            str(DEFAULT_FPS),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(output_path),
        ]
    except Exception:
        # Pure FFmpeg lavfi fallback when Pillow is not installed in a minimal env.
        bg_hex = palette["bg"].lstrip("#")
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x{bg_hex}:s={TARGET_WIDTH}x{TARGET_HEIGHT}:r={DEFAULT_FPS}",
            "-t",
            duration_s,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(output_path),
        ]

    rc, _, stderr = await runner(cmd)
    if rc != 0:
        raise RuntimeError(f"Fallback FFmpeg render failed ({rc}): {stderr.decode(errors='replace')}")


async def generate_agentic_code_with_llm(
    *,
    spoken_text: str,
    renderer: str,
    preset: str,
    duration_ms: int,
    style_skill: str | dict[str, Any] | None = None,
    media_asset_url: str | None = None,
    qa_feedback: str | None = None,
    gemini_api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    workspace_id: str | None = None,
    job_id: str | None = None,
    creator_id: str | None = None,
) -> str | None:
    """Use Gemini LLM to generate HyperFrames HTML or Remotion TSX driven by SKILL.md + approved media."""
    api_key = gemini_api_key if gemini_api_key is not None else os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    skill_md = ""
    template_html = ""
    if isinstance(style_skill, dict):
        spec = style_skill.get("style_spec") if isinstance(style_skill.get("style_spec"), dict) else style_skill
        skill_md = str(
            style_skill.get("raw_markdown")
            or style_skill.get("raw_spec")
            or style_skill.get("description")
            or preset
        )
        template_html = str(spec.get("template_html") or style_skill.get("template_html") or "")
    elif isinstance(style_skill, str):
        skill_md = style_skill

    model = (os.getenv("GEMINI_MODEL") or os.getenv("DEFAULT_LLM_MODEL") or "gemini-2.5-flash").strip()
    target_fmt = (
        "a complete self-contained Remotion TSX file calling registerRoot(RemotionRoot) with id='AgenticSegment' at 1080x960"
        if renderer == "remotion"
        else "a complete self-contained HyperFrames HTML5 document (data-width='1080' data-height='960') with inline CSS/GSAP/SVG"
    )
    media_hint = f"Approved Real Media Asset to incorporate: {media_asset_url}" if media_asset_url else ""
    qa_hint = f"Fix this previous Vision QA rejection: {qa_feedback}" if qa_feedback else ""
    fallback_prompt = (
        "You are an agentic motion-graphics video engineer. Output ONLY {{target_fmt}} (no markdown fences).\n"
        "Follow the complete GitHub/Design Skill specification below without omitting any visual, animation, timing, or layout detail:\n\n"
        "--- SKILL.md ({{preset}}) ---\n"
        "{{skill_md}}\n\n"
        "--- Reference template.html (adapt structure/styles/animations directly) ---\n"
        "{{template_html}}\n\n"
        "Spoken Line ({{duration_ms}}ms): {{spoken_text}}\n"
        "{{media_hint}}\n"
        "{{qa_hint}}"
    )
    prompt = _load_prompt(
        "agentic_video_renderer",
        fallback=fallback_prompt,
        target_fmt=target_fmt,
        preset=preset,
        skill_md=skill_md,
        template_html=template_html,
        duration_ms=duration_ms,
        spoken_text=spoken_text,
        media_hint=media_hint,
        qa_hint=qa_hint,
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=45.0, transport=transport) as client:
            resp = await client.post(
                url,
                params={"key": api_key},
                json={"contents": [{"parts": [{"text": prompt}]}]},
            )
            if resp.status_code != 200:
                logger.warning("Agentic LLM call failed with HTTP %s: %s", resp.status_code, resp.text[:200])
                return None
            data = resp.json()
        code = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
            .strip()
        )
        in_tok, out_tok = extract_gemini_tokens(data)
        await log_worker_llm_usage(
            step_name="agentic_video_renderer",
            model_name=model,
            prompt_text=prompt,
            output_text=code,
            input_tokens=in_tok,
            output_tokens=out_tok,
            workspace_id=workspace_id,
            job_id=job_id,
            creator_id=creator_id,
        )
        # Strip accidental ```html / ```tsx fences
        if code.startswith("```"):
            lines = code.splitlines()
            if len(lines) >= 3:
                code = "\n".join(lines[1:-1]).strip()
        if renderer == "remotion" and "registerRoot" not in code:
            logger.warning("Agentic Remotion output missing registerRoot(); falling back.")
            return None
        if renderer != "remotion" and "<html" not in code.lower() and "<div" not in code.lower():
            logger.warning("Agentic HyperFrames output missing HTML/div tags; falling back.")
            return None
        if renderer != "remotion" and code:
            code = _inject_media_safety_css(code)
        return code or None
    except Exception as exc:
        logger.warning("Agentic LLM generation error: %s", exc)
        return None


async def _render_media_ken_burns_fallback(
    media_asset_path: Path,
    duration_ms: int,
    output_path: Path,
    runner: SubprocessRunner,
) -> bool:
    """Animate a resolved local media asset with dark-grid framing & Ken Burns zoompan."""
    if not media_asset_path.is_file():
        return False
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration_s = f"{max(0.1, duration_ms / 1000.0):.3f}"
    frames = max(1, round(duration_ms * DEFAULT_FPS / 1000.0))
    if media_asset_path.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"}:
        cmd = [
            "ffmpeg", "-y", "-i", str(media_asset_path), "-t", duration_s,
            "-vf", (
                f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=decrease,"
                f"pad={TARGET_WIDTH}:{TARGET_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=0x090C12,setsar=1"
            ),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(output_path),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", str(media_asset_path), "-t", duration_s,
            "-vf", (
                f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=decrease,"
                f"pad={TARGET_WIDTH}:{TARGET_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=0x090C12,"
                f"zoompan=z='min(zoom+0.0012,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={TARGET_WIDTH}x{TARGET_HEIGHT}:fps={DEFAULT_FPS},"
                "format=yuv420p"
            ),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(output_path),
        ]
    rc, _, stderr = await runner(cmd)
    if rc != 0:
        logger.warning("Ken Burns media fallback failed (%s): %s", rc, stderr.decode(errors="replace")[:200])
        return False
    return output_path.is_file()


def _copy_media_to_build_dir(media_asset_path: Path | str | None, build_dir: Path) -> str | None:
    """Copy a local image/video asset into build_dir as ./asset.png or ./asset.mp4 for Chromium."""
    if not media_asset_path:
        return None
    src = Path(media_asset_path)
    if not src.is_file():
        return None
    build_dir.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"}:
        dest = build_dir / "asset.mp4"
        shutil.copyfile(src, dest)
        pub_dir = build_dir / "public"
        pub_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, pub_dir / "asset.mp4")
        return "./asset.mp4"
    dest = build_dir / "asset.png"
    pub_dir = build_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    pub_dest = pub_dir / "asset.png"
    try:
        from PIL import Image  # type: ignore[import-not-found]

        with Image.open(src) as img:
            rgb = img.convert("RGB")
            rgb.save(dest, format="PNG")
            rgb.save(pub_dest, format="PNG")
    except Exception:
        shutil.copyfile(src, dest)
        shutil.copyfile(src, pub_dest)
    return "./asset.png"


async def render_agentic_segment(
    spoken_text: str,
    style_skill: str | dict[str, Any] | None,
    duration_ms: int,
    output_path: Path | str,
    higgsfield_api_key: str | None = None,
    runner: SubprocessRunner | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    which_fn: Callable[[str], str | None] | None = None,
    media_asset_url: str | None = None,
    media_asset_path: Path | str | None = None,
    gemini_api_key: str | None = None,
    vision_qa_fn: Callable[..., Awaitable[VisionQAResult]] | None = None,
    workspace_id: str | None = None,
    job_id: str | None = None,
    creator_id: str | None = None,
) -> RenderResult:
    """Render a StyleSkill segment to 1080x960 MP4 via HyperFrames, Remotion, or fallback."""
    out = Path(output_path)
    preset = extract_preset_name(style_skill)
    renderer = select_renderer(style_skill)
    palette = _extract_palette(style_skill)
    exec_fn = runner or _default_runner
    lookup_bin = which_fn or shutil.which

    if preset == "zachdfilms":
        hf_result = await render_via_higgsfield(
            spoken_text=spoken_text,
            duration_ms=duration_ms,
            output_path=out,
            api_key=higgsfield_api_key,
            transport=transport,
        )
        if hf_result is not None:
            return hf_result

    resolved_gemini_key = (
        gemini_api_key if gemini_api_key is not None else os.getenv("GEMINI_API_KEY", "")
    ).strip()
    build_dir = out.parent / f"_build_{out.stem}"
    local_media_ref = _copy_media_to_build_dir(media_asset_path, build_dir)
    resolved_media_url = local_media_ref or media_asset_url or (
        style_skill.get("media_asset_url") if isinstance(style_skill, dict) else None
    )
    qa_fn = vision_qa_fn or run_vision_qa

    cli_bin = lookup_bin("remotion" if renderer == "remotion" else "hyperframes")
    if not cli_bin:
        logger.warning("CLI binary for renderer '%s' not found on PATH.", renderer)
    qa_feedback: str | None = None
    source = ""

    for attempt in range(2):
        llm_source = await generate_agentic_code_with_llm(
            spoken_text=spoken_text,
            renderer=renderer,
            preset=preset,
            duration_ms=duration_ms,
            style_skill=style_skill,
            media_asset_url=resolved_media_url,
            qa_feedback=qa_feedback,
            gemini_api_key=resolved_gemini_key,
            transport=transport,
            workspace_id=workspace_id,
            job_id=job_id,
            creator_id=creator_id,
        )
        if not llm_source and resolved_gemini_key:
            logger.warning("LLM agentic code generation returned None for preset=%s (attempt %d)", preset, attempt + 1)
        if renderer == "remotion":
            source = llm_source or build_remotion_tsx(
                spoken_text, preset, duration_ms, style_skill=style_skill
            )
        else:
            source = llm_source or build_hyperframes_html(
                spoken_text, preset, duration_ms, style_skill=style_skill
            )

        if not cli_bin:
            break

        if renderer == "remotion":
            build_dir.mkdir(parents=True, exist_ok=True)
            tsx_path = build_dir / "index.tsx"
            tsx_path.write_text(source, encoding="utf-8")
            cmd = [
                cli_bin,
                "render",
                str(tsx_path),
                "AgenticSegment",
                str(out),
                f"--width={TARGET_WIDTH}",
                f"--height={TARGET_HEIGHT}",
                f"--public-dir={build_dir / 'public'}",
            ]
            rc, _, stderr = await exec_fn(cmd)
            if rc != 0:
                logger.warning("Remotion render failed (%s): %s", rc, stderr.decode(errors="replace")[:300])
                break
        else:
            build_dir.mkdir(parents=True, exist_ok=True)
            html_path = build_dir / "index.html"
            html_path.write_text(source, encoding="utf-8")
            cmd = [
                cli_bin,
                "render",
                str(build_dir),
                "--output",
                str(out),
            ]
            rc, _, stderr = await exec_fn(cmd)
            if rc != 0:
                logger.warning("HyperFrames render failed (%s): %s", rc, stderr.decode(errors="replace")[:300])
                break

        # Self-heal once via Vision QA when Gemini is configured and CLI render succeeded.
        if attempt == 0 and resolved_gemini_key:
            qa = await qa_fn(
                media_path=out,
                spoken_text=spoken_text,
                duration_ms=duration_ms,
                gemini_api_key=resolved_gemini_key,
                runner=exec_fn,
                transport=transport,
            )
            if not qa.passed:
                qa_feedback = qa.reason
                continue

        return RenderResult(
            output_path=str(out),
            renderer=renderer,
            preset=preset,
            width=TARGET_WIDTH,
            height=TARGET_HEIGHT,
            duration_ms=duration_ms,
            cost_usd=0.0,
            composition_source=source,
        )

    # If a real media asset was sourced, animate it with Ken Burns zoompan instead of a plain text box.
    if media_asset_path and await _render_media_ken_burns_fallback(
        Path(media_asset_path), duration_ms, out, exec_fn
    ):
        return RenderResult(
            output_path=str(out),
            renderer="ken_burns_media_fallback",
            preset=preset,
            width=TARGET_WIDTH,
            height=TARGET_HEIGHT,
            duration_ms=duration_ms,
            cost_usd=0.0,
            composition_source=source,
        )

    # Clean Pillow + FFmpeg fallback when CLI binary is missing in unit tests / offline mode.
    await _render_pillow_ffmpeg_fallback(
        spoken_text=spoken_text,
        preset=preset,
        duration_ms=duration_ms,
        output_path=out,
        palette=palette,
        runner=exec_fn,
    )
    return RenderResult(
        output_path=str(out),
        renderer="pillow_ffmpeg_fallback",
        preset=preset,
        width=TARGET_WIDTH,
        height=TARGET_HEIGHT,
        duration_ms=duration_ms,
        cost_usd=0.0,
        composition_source=source,
    )
