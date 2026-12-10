import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import ProductionJob, StyleSkill
from app.services.llm_client import invoke_stateless_llm

router = APIRouter(prefix="/styles", tags=["styles"])

BUILTIN_ANIMATE_SKILLS: list[dict[str, Any]] = [
    {
        "name": "zachdfilms",
        "origin_type": "builtin",
        "source_url": "https://github.com/maverickmaltin/claude-animate-skills",
        "style_spec": {
            "slug": "zachdfilms",
            "renderer": "hyperframes",
            "engine_options": ["local_threejs", "higgsfield_optional"],
            "description": "Photoreal 3D what-if explainer with bold center-frame typography and high-contrast motion.",
            "motion_preset": "zoom_3d_dramatic",
            "typography": {"font_family": "Impact, Inter, sans-serif", "weight": 900, "color": "#FFFFFF", "stroke": "#000000"},
            "palette": {"bg": "#0B0D14", "accent": "#F59E0B", "text": "#FFFFFF"},
        },
    },
    {
        "name": "minimal-graphics",
        "origin_type": "builtin",
        "source_url": "https://github.com/maverickmaltin/claude-animate-skills",
        "style_spec": {
            "slug": "minimal-graphics",
            "renderer": "hyperframes",
            "description": "Clean geometric shapes, moving dots, and crisp minimal motion paths.",
            "motion_preset": "slide_minimal_dot",
            "typography": {"font_family": "Inter, sans-serif", "weight": 600, "color": "#F8FAFC"},
            "palette": {"bg": "#0F172A", "accent": "#38BDF8", "text": "#F8FAFC"},
        },
    },
    {
        "name": "stick-figure",
        "origin_type": "builtin",
        "source_url": "https://github.com/maverickmaltin/claude-animate-skills",
        "style_spec": {
            "slug": "stick-figure",
            "renderer": "hyperframes",
            "description": "Cartoon explainer acted out by animated SVG stick figures with speech bubbles.",
            "motion_preset": "stick_figure_dialogue",
            "typography": {"font_family": "Comic Neue, Inter, sans-serif", "weight": 700, "color": "#111827"},
            "palette": {"bg": "#FEFCE8", "accent": "#EF4444", "text": "#111827"},
        },
    },
    {
        "name": "breakdown",
        "origin_type": "builtin",
        "source_url": "https://github.com/maverickmaltin/claude-animate-skills",
        "style_spec": {
            "slug": "breakdown",
            "renderer": "remotion",
            "description": "3D rotating product/system teardown pulling apart with labeled callout pins.",
            "motion_preset": "exploded_callout_3d",
            "typography": {"font_family": "JetBrains Mono, monospace", "weight": 700, "color": "#E2E8F0"},
            "palette": {"bg": "#09090B", "accent": "#10B981", "text": "#E2E8F0"},
        },
    },
    {
        "name": "map-route",
        "origin_type": "builtin",
        "source_url": "https://github.com/maverickmaltin/claude-animate-skills",
        "style_spec": {
            "slug": "map-route",
            "renderer": "remotion",
            "description": "3D isometric map with animated route line drawing itself between two pins.",
            "motion_preset": "map_pin_arc",
            "typography": {"font_family": "Inter, sans-serif", "weight": 700, "color": "#FFFFFF"},
            "palette": {"bg": "#020617", "accent": "#22C55E", "text": "#FFFFFF"},
        },
    },
    {
        "name": "graph",
        "origin_type": "builtin",
        "source_url": "https://github.com/maverickmaltin/claude-animate-skills",
        "style_spec": {
            "slug": "graph",
            "renderer": "remotion",
            "description": "Self-building data visualization chart with animated bars, trendlines, and counters.",
            "motion_preset": "animated_chart_reveal",
            "typography": {"font_family": "JetBrains Mono, sans-serif", "weight": 700, "color": "#F8FAFC"},
            "palette": {"bg": "#0B1120", "accent": "#8B5CF6", "text": "#F8FAFC"},
        },
    },
]


class StyleSkillOut(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    origin_type: str
    source_url: str | None
    style_spec: dict[str, Any]

    model_config = {"from_attributes": True}


class ImportSkillRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    raw_spec: str = Field(..., min_length=1)
    source_url: str | None = None
    renderer: str = Field(default="hyperframes")


class ExtractVideoStyleRequest(BaseModel):
    video_url: str = Field(..., min_length=4)
    name: str | None = None


class JobStyleStackRequest(BaseModel):
    ordered_style_skill_ids: list[uuid.UUID]


async def ensure_builtin_styles(db: AsyncSession, workspace_id: uuid.UUID) -> list[StyleSkill]:
    """Idempotently seed the 6 claude-animate-skills presets into style_skills."""
    existing = list(
        (
            await db.execute(
                select(StyleSkill).where(StyleSkill.workspace_id == workspace_id)
            )
        )
        .scalars()
        .all()
    )
    existing_names = {s.name for s in existing}
    added = False
    for preset in BUILTIN_ANIMATE_SKILLS:
        if preset["name"] not in existing_names:
            skill = StyleSkill(
                workspace_id=workspace_id,
                name=preset["name"],
                origin_type=preset["origin_type"],
                source_url=preset["source_url"],
                style_spec=preset["style_spec"],
            )
            db.add(skill)
            existing.append(skill)
            added = True
    if added:
        await db.commit()
        for s in existing:
            await db.refresh(s)
    return existing


@router.get("", response_model=list[StyleSkillOut])
async def list_styles(
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[StyleSkill]:
    """List all style skills in the workspace, seeding the 6 builtin animate skills."""
    return await ensure_builtin_styles(db, auth.workspace_id)


@router.post("/import", response_model=StyleSkillOut, status_code=status.HTTP_201_CREATED)
async def import_style_skill(
    payload: ImportSkillRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> StyleSkill:
    """Import an external SKILL.md, CSS stylesheet, or HyperFrames spec into style_skills."""
    colors = re.findall(r"#[0-9a-fA-F]{6}\b", payload.raw_spec)
    font_match = re.search(r"font-family:\s*([^;\n]+)", payload.raw_spec, re.IGNORECASE)
    spec: dict[str, Any] = {
        "renderer": payload.renderer,
        "raw_spec": payload.raw_spec[:4000],
        "palette": {
            "bg": colors[0] if len(colors) >= 1 else "#09090B",
            "accent": colors[1] if len(colors) >= 2 else "#38BDF8",
            "text": colors[2] if len(colors) >= 3 else "#FFFFFF",
        },
        "typography": {
            "font_family": font_match.group(1).strip() if font_match else "Inter, sans-serif",
        },
        "motion_preset": "custom_skill_motion",
    }
    skill = StyleSkill(
        workspace_id=auth.workspace_id,
        name=payload.name.strip(),
        origin_type="imported_skill",
        source_url=payload.source_url,
        style_spec=spec,
    )
    db.add(skill)
    await db.commit()
    await db.refresh(skill)
    return skill


@router.post("/extract-from-video", response_model=StyleSkillOut, status_code=status.HTTP_201_CREATED)
async def extract_style_from_video(
    payload: ExtractVideoStyleRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> StyleSkill:
    """Reverse-engineer a reusable StyleSkill profile from a reference video URL."""
    inferred_name = payload.name or f"Extracted Style ({payload.video_url[:36]})"
    spec: dict[str, Any] = {
        "renderer": "remotion",
        "motion_preset": "kinetic_cut_1_5s",
        "pacing_target_ms": 1500,
        "palette": {"bg": "#09090B", "accent": "#F59E0B", "text": "#FFFFFF"},
        "typography": {"font_family": "Inter, sans-serif", "weight": 800},
        "source_video_url": payload.video_url,
    }

    if settings.GEMINI_API_KEY:
        schema = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "renderer": {"type": "string"},
                "motion_preset": {"type": "string"},
                "bg_hex": {"type": "string"},
                "accent_hex": {"type": "string"},
                "font_family": {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["name", "renderer", "motion_preset"],
        }
        res = await invoke_stateless_llm(
            db=db,
            workspace_id=auth.workspace_id,
            job_id=None,
            step_name="extract_video_style",
            prompt=(
                f"Analyze the visual editing style, color palette, typography, and motion pacing "
                f"typical of this reference video URL: {payload.video_url}. "
                f"Return a concise StyleSkill specification."
            ),
            response_schema=schema,
        )
        out = res.get("output") or {}
        if isinstance(out, dict):
            inferred_name = payload.name or str(out.get("name") or inferred_name)
            spec.update(
                {
                    "renderer": str(out.get("renderer") or "remotion"),
                    "motion_preset": str(out.get("motion_preset") or "kinetic_cut_1_5s"),
                    "description": str(out.get("description") or ""),
                    "palette": {
                        "bg": str(out.get("bg_hex") or "#09090B"),
                        "accent": str(out.get("accent_hex") or "#F59E0B"),
                        "text": "#FFFFFF",
                    },
                    "typography": {"font_family": str(out.get("font_family") or "Inter, sans-serif")},
                }
            )

    skill = StyleSkill(
        workspace_id=auth.workspace_id,
        name=inferred_name,
        origin_type="extracted_video",
        source_url=payload.video_url,
        style_spec=spec,
    )
    db.add(skill)
    await db.commit()
    await db.refresh(skill)
    return skill


@router.patch("/jobs/{job_id}/stack")
async def update_job_style_stack(
    job_id: uuid.UUID,
    payload: JobStyleStackRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Assign an ordered multi-style stack (ordered_style_skill_ids) to a ProductionJob."""
    job = (
        await db.execute(
            select(ProductionJob).where(
                ProductionJob.id == job_id,
                ProductionJob.workspace_id == auth.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    job.ordered_style_skill_ids = [str(sid) for sid in payload.ordered_style_skill_ids]
    await db.commit()
    return {"job_id": str(job.id), "ordered_style_skill_ids": job.ordered_style_skill_ids}
