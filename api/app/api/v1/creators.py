import os
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import Creator
from app.schemas.creator import (
    CreatorCreate,
    CreatorOut,
    CreatorUpdate,
    PersonaMarkdownRequest,
    PersonaMarkdownResponse,
)
from app.services.persona_extractor import parse_persona_markdown

router = APIRouter(prefix="/creators", tags=["creators"])


@router.get("", response_model=list[CreatorOut])
async def list_creators(
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[Creator]:
    """List all creator personas in the active workspace."""
    stmt = (
        select(Creator)
        .where(Creator.workspace_id == auth.workspace_id)
        .order_by(Creator.created_at.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


@router.post("", response_model=CreatorOut, status_code=status.HTTP_201_CREATED)
async def create_creator(
    payload: CreatorCreate,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Creator:
    """Create a new creator persona in the active workspace."""
    creator = Creator(
        workspace_id=auth.workspace_id,
        handle=payload.handle,
        display_name=payload.display_name,
        avatar_url=payload.avatar_url,
        brand_voice_prompt=payload.brand_voice_prompt,
        persona_profile=payload.persona_profile,
        phonetic_dictionary=payload.phonetic_dictionary,
        default_speech_rate=payload.default_speech_rate,
        voicestudio_voice_id=payload.voicestudio_voice_id,
        heygen_look_pool=payload.heygen_look_pool,
        platform_cta_configs=payload.platform_cta_configs,
        proxy_config=payload.proxy_config,
    )
    db.add(creator)
    await db.commit()
    await db.refresh(creator)
    return creator


@router.patch("/{creator_id}", response_model=CreatorOut)
async def update_creator(
    creator_id: uuid.UUID,
    payload: CreatorUpdate,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Creator:
    """Update an existing creator persona."""
    stmt = select(Creator).where(
        Creator.id == creator_id,
        Creator.workspace_id == auth.workspace_id,
    )
    creator = (await db.execute(stmt)).scalar_one_or_none()
    if creator is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(creator, field, value)

    await db.commit()
    await db.refresh(creator)
    return creator


@router.delete("/{creator_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_creator(
    creator_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a creator persona from the active workspace."""
    stmt = select(Creator).where(
        Creator.id == creator_id,
        Creator.workspace_id == auth.workspace_id,
    )
    creator = (await db.execute(stmt)).scalar_one_or_none()
    if creator is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creator not found")

    await db.delete(creator)
    await db.commit()


@router.post("/{creator_id}/avatar", response_model=CreatorOut)
async def upload_creator_avatar(
    creator_id: uuid.UUID,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Creator:
    """Upload a persona avatar image stored under LOCAL_ASSETS_DIR/avatars."""
    stmt = select(Creator).where(
        Creator.id == creator_id,
        Creator.workspace_id == auth.workspace_id,
    )
    creator = (await db.execute(stmt)).scalar_one_or_none()
    if creator is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona not found")

    ext = Path(file.filename or "avatar.png").suffix.lower() or ".png"
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        ext = ".png"
    assets_root = Path(os.getenv("LOCAL_ASSETS_DIR", "/data/tmp"))
    rel_key = f"avatars/{creator.id}_{uuid.uuid4().hex[:8]}{ext}"
    dest = assets_root / rel_key
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(await file.read())

    creator.avatar_url = f"/api/assets/{rel_key}"
    await db.commit()
    await db.refresh(creator)
    return creator


@router.post("/parse-persona-md", response_model=PersonaMarkdownResponse)
async def parse_persona_md_endpoint(
    payload: PersonaMarkdownRequest,
    auth: AuthContext = Depends(get_auth_context),
) -> PersonaMarkdownResponse:
    """Extract structured Creator persona fields from raw Markdown guidelines (BL-005)."""
    parsed = parse_persona_markdown(payload.markdown)
    return PersonaMarkdownResponse(**parsed)


@router.post("/parse-persona-file", response_model=PersonaMarkdownResponse)
async def parse_persona_file_endpoint(
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_auth_context),
) -> PersonaMarkdownResponse:
    """Extract structured Creator persona fields from an uploaded .md file (BL-005)."""
    raw_bytes = await file.read()
    try:
        markdown_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be UTF-8 encoded Markdown/text.",
        ) from exc
    parsed = parse_persona_markdown(markdown_text)
    return PersonaMarkdownResponse(**parsed)
