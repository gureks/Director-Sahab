"""Multimodal Style Extractor using real video keyframes and Gemini Vision (no hardcoded palette defaults)."""

from __future__ import annotations

import base64
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.llm_client import invoke_stateless_llm
from app.services.prompt_loader import load_prompt
from app.services.video_ingestion import ingest_video_url, is_video_platform_url, normalize_youtube_watch_uri

STYLE_EXTRACTOR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "slug": {"type": "string"},
        "renderer": {"type": "string"},
        "motion_preset": {"type": "string"},
        "bg_hex": {"type": "string"},
        "accent_hex": {"type": "string"},
        "text_hex": {"type": "string"},
        "font_family": {"type": "string"},
        "description": {"type": "string"},
        "layout_rules": {
            "type": "object",
            "properties": {
                "use_floating_media_card": {"type": "boolean"},
                "card_border_radius_px": {"type": "integer"},
                "max_onscreen_words": {"type": "integer"},
                "ken_burns_zoom_scale": {"type": "number"},
                "callout_style": {"type": "string"},
            },
        },
        "raw_markdown": {"type": "string"},
    },
    "required": ["name", "renderer", "motion_preset", "bg_hex", "accent_hex", "text_hex", "description"],
}


async def extract_multimodal_style_from_video(
    *,
    db: AsyncSession,
    workspace_id: uuid.UUID,
    video_url: str,
    requested_name: str | None = None,
) -> dict[str, Any]:
    """Download keyframes / attach YouTube URI and run Gemini Vision style extraction."""
    extra_parts: list[dict[str, Any]] = []
    keyframes_used = 0
    yt_uri = normalize_youtube_watch_uri(video_url)

    if is_video_platform_url(video_url):
        pkg = await ingest_video_url(url=video_url, db=None, workspace_id=None)
        if yt_uri:
            extra_parts.append({"fileData": {"fileUri": yt_uri, "mimeType": "video/mp4"}})
        for kf in pkg.keyframes[:6]:
            if kf.is_file():
                extra_parts.append(
                    {
                        "inlineData": {
                            "mimeType": "image/jpeg",
                            "data": base64.b64encode(kf.read_bytes()).decode("ascii"),
                        }
                    }
                )
                keyframes_used += 1

    inferred_name = requested_name or f"Extracted Style ({video_url[:36]})"
    spec: dict[str, Any] = {
        "renderer": "hyperframes",
        "motion_preset": "kinetic_cut_1_5s",
        "pacing_target_ms": 1500,
        "palette": {},
        "typography": {},
        "source_video_url": video_url,
        "keyframes_analyzed": keyframes_used,
    }
    raw_markdown = ""

    if settings.GEMINI_API_KEY:
        fallback_prompt = (
            f"Inspect the attached video and keyframes from {video_url}. "
            "Extract the REAL observed background hex color (bg_hex), accent hex color (accent_hex), "
            "text hex color (text_hex), font_family, motion_preset, renderer ('hyperframes' or 'remotion'), "
            "layout_rules, and raw_markdown instructions. Do NOT guess or invent template colors."
        )
        prompt = load_prompt(
            "style_extractor",
            fallback=fallback_prompt,
            video_url=video_url,
        )
        res = await invoke_stateless_llm(
            db=db,
            workspace_id=workspace_id,
            job_id=None,
            step_name="extract_video_style",
            prompt=prompt,
            response_schema=STYLE_EXTRACTOR_SCHEMA,
            extra_parts=extra_parts or None,
        )
        out = res.get("output") or {}
        if isinstance(out, dict):
            inferred_name = requested_name or str(out.get("name") or inferred_name)
            spec.update(
                {
                    "slug": str(out.get("slug") or ""),
                    "renderer": str(out.get("renderer") or "hyperframes"),
                    "motion_preset": str(out.get("motion_preset") or "kinetic_cut_1_5s"),
                    "description": str(out.get("description") or ""),
                    "palette": {
                        "bg": str(out.get("bg_hex") or ""),
                        "accent": str(out.get("accent_hex") or ""),
                        "text": str(out.get("text_hex") or ""),
                    },
                    "typography": {"font_family": str(out.get("font_family") or "")},
                    "layout_rules": out.get("layout_rules") or {},
                }
            )
            raw_markdown = str(out.get("raw_markdown") or "").strip()

    if not raw_markdown:
        raw_markdown = (
            f"# {inferred_name}\n"
            f"- **Source Video:** {video_url}\n"
            f"- **Renderer:** {spec.get('renderer')}\n"
            f"- **Motion Preset:** {spec.get('motion_preset')}\n"
            f"- **Palette:** {spec.get('palette')}\n"
            f"- **Mechanism:** {spec.get('description', 'Reverse-engineered visual pacing and palette.')}\n"
        )

    return {
        "name": inferred_name,
        "style_spec": spec,
        "raw_markdown": raw_markdown,
    }
