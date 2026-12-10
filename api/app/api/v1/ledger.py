from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import TokenUsageLog
from app.schemas.ledger import LedgerSummaryOut, TokenUsageLogOut
from app.services.cost_ledger import get_usd_to_inr_rate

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
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[TokenUsageLog]:
    """List paginated LLM & HeyGen cost logs for the active workspace."""
    stmt = (
        select(TokenUsageLog)
        .where(TokenUsageLog.workspace_id == auth.workspace_id)
        .order_by(TokenUsageLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await db.execute(stmt)).scalars().all())
