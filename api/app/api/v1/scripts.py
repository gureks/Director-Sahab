import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import ProductionJob, ScriptRevision
from app.schemas.script import ScriptRevisionOut
from app.services.scriptwriter import generate_script_revision

router = APIRouter(prefix="/jobs", tags=["scripts"])


@router.post("/{job_id}/generate-script", response_model=ScriptRevisionOut, status_code=status.HTTP_201_CREATED)
async def create_script_revision(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ScriptRevision:
    """Generate 3 hooks + body script with phonetic normalization for a ProductionJob."""
    try:
        return await generate_script_revision(
            db=db,
            workspace_id=auth.workspace_id,
            job_id=job_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{job_id}/revisions", response_model=list[ScriptRevisionOut])
async def list_script_revisions(
    job_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[ScriptRevision]:
    """List all script revisions for a ProductionJob."""
    job_stmt = select(ProductionJob).where(
        ProductionJob.id == job_id,
        ProductionJob.workspace_id == auth.workspace_id,
    )
    if (await db.execute(job_stmt)).scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ProductionJob not found")

    stmt = (
        select(ScriptRevision)
        .where(ScriptRevision.job_id == job_id)
        .order_by(ScriptRevision.revision_number.desc())
    )
    return list((await db.execute(stmt)).scalars().all())
