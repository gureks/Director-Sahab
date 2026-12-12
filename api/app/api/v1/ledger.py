import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import Creator, ProductionJob, TokenUsageLog
from app.schemas.ledger import LedgerSummaryOut, TokenUsageLogOut
from app.services.cost_ledger import calculate_llm_cost_usd, get_usd_to_inr_rate, usd_to_inr

router = APIRouter(prefix="/ledger", tags=["ledger"])


@router.get("/summary", response_model=LedgerSummaryOut)
async def get_ledger_summary(
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> LedgerSummaryOut:
    """Return cumulative INR + USD cost breakdown (LLM + HeyGen) for the active workspace."""
    stmt = select(
        func.coalesce(func.sum(TokenUsageLog.cost_inr), 0),
        func.coalesce(
            func.sum(case((TokenUsageLog.step_name == "heygen_avatar_render", TokenUsageLog.cost_inr), else_=0)),
            0,
        ),
        func.coalesce(func.sum(TokenUsageLog.input_tokens), 0),
        func.coalesce(func.sum(TokenUsageLog.output_tokens), 0),
        func.count(TokenUsageLog.id),
    ).where(TokenUsageLog.workspace_id == auth.workspace_id)

    total_cost, heygen_cost, total_in, total_out, total_calls = (await db.execute(stmt)).one()
    fx_rate = await get_usd_to_inr_rate()
    total_inr = Decimal(str(total_cost))
    heygen_inr = Decimal(str(heygen_cost))
    llm_inr = total_inr - heygen_inr
    total_usd = (total_inr / fx_rate).quantize(Decimal("0.0001")) if fx_rate > 0 else Decimal("0.0000")

    return LedgerSummaryOut(
        total_cost_inr=total_inr,
        total_cost_usd=total_usd,
        llm_cost_inr=llm_inr,
        heygen_cost_inr=heygen_inr,
        fx_rate_used=fx_rate,
        total_input_tokens=int(total_in),
        total_output_tokens=int(total_out),
        total_calls=int(total_calls),
    )


@router.get("/logs", response_model=list[TokenUsageLogOut])
async def list_ledger_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    q: str | None = Query(default=None),
    step_name: str | None = Query(default=None),
    creator_id: uuid.UUID | None = Query(default=None),
    job_id: uuid.UUID | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[TokenUsageLogOut]:
    """List filterable, searchable, sortable LLM & HeyGen cost logs with full prompt/output traceability."""
    stmt = (
        select(TokenUsageLog, Creator.handle)
        .outerjoin(Creator, Creator.id == TokenUsageLog.creator_id)
        .where(TokenUsageLog.workspace_id == auth.workspace_id)
    )
    if step_name:
        stmt = stmt.where(TokenUsageLog.step_name == step_name)
    if creator_id:
        stmt = stmt.where(TokenUsageLog.creator_id == creator_id)
    if job_id:
        stmt = stmt.where(TokenUsageLog.job_id == job_id)
    if q and q.strip():
        like_q = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                TokenUsageLog.step_name.ilike(like_q),
                TokenUsageLog.model_name.ilike(like_q),
                TokenUsageLog.prompt_text.ilike(like_q),
                TokenUsageLog.output_text.ilike(like_q),
                Creator.handle.ilike(like_q),
            )
        )

    sort_col_map = {
        "created_at": TokenUsageLog.created_at,
        "cost_inr": TokenUsageLog.cost_inr,
        "input_tokens": TokenUsageLog.input_tokens,
        "output_tokens": TokenUsageLog.output_tokens,
        "step_name": TokenUsageLog.step_name,
    }
    col = sort_col_map.get(sort_by, TokenUsageLog.created_at)
    stmt = stmt.order_by(col.asc() if sort_dir.lower() == "asc" else col.desc()).limit(limit).offset(offset)

    rows = (await db.execute(stmt)).all()
    return [
        TokenUsageLogOut(
            id=log.id,
            workspace_id=log.workspace_id,
            job_id=log.job_id,
            creator_id=log.creator_id,
            creator_handle=handle,
            step_name=log.step_name,
            model_name=log.model_name,
            input_tokens=log.input_tokens,
            output_tokens=log.output_tokens,
            cost_inr=log.cost_inr,
            prompt_text=log.prompt_text,
            output_text=log.output_text,
            created_at=log.created_at,
        )
        for log, handle in rows
    ]


class WorkerLLMLogIn(BaseModel):
    workspace_id: uuid.UUID
    job_id: uuid.UUID | None = None
    creator_id: uuid.UUID | None = None
    step_name: str
    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    prompt_text: str | None = None
    output_text: str | None = None


@router.post("/worker-log", status_code=status.HTTP_201_CREATED)
async def ingest_worker_llm_log(
    payload: WorkerLLMLogIn,
    x_worker_secret: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Internal worker-to-API telemetry sink so worker LLM calls appear in Observability."""
    if not x_worker_secret or x_worker_secret != settings.JWT_SECRET:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid worker secret")

    resolved_creator_id = payload.creator_id
    if resolved_creator_id is None and payload.job_id is not None:
        resolved_creator_id = (
            await db.execute(select(ProductionJob.creator_id).where(ProductionJob.id == payload.job_id))
        ).scalar_one_or_none()

    fx_rate = await get_usd_to_inr_rate()
    cost_usd = calculate_llm_cost_usd(payload.model_name, payload.input_tokens, payload.output_tokens)
    cost_inr = usd_to_inr(cost_usd, fx_rate)

    entry = TokenUsageLog(
        workspace_id=payload.workspace_id,
        job_id=payload.job_id,
        creator_id=resolved_creator_id,
        step_name=payload.step_name,
        model_name=payload.model_name,
        input_tokens=payload.input_tokens,
        output_tokens=payload.output_tokens,
        cost_inr=cost_inr,
        prompt_text=(payload.prompt_text or "")[:50000] or None,
        output_text=(payload.output_text or "")[:50000] or None,
    )
    db.add(entry)
    await db.commit()
    return {"status": "logged", "id": str(entry.id)}
