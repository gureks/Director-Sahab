from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import AuthContext, get_auth_context
from app.models.tables import TokenUsageLog
from app.schemas.ledger import LedgerSummaryOut, TokenUsageLogOut

router = APIRouter(prefix="/ledger", tags=["ledger"])


@router.get("/summary", response_model=LedgerSummaryOut)
async def get_ledger_summary(
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> LedgerSummaryOut:
    """Return cumulative INR cost and token totals for the active workspace."""
    stmt = select(
        func.coalesce(func.sum(TokenUsageLog.cost_inr), 0),
        func.coalesce(func.sum(TokenUsageLog.input_tokens), 0),
        func.coalesce(func.sum(TokenUsageLog.output_tokens), 0),
        func.count(TokenUsageLog.id),
    ).where(TokenUsageLog.workspace_id == auth.workspace_id)

    total_cost, total_in, total_out, total_calls = (await db.execute(stmt)).one()
    return LedgerSummaryOut(
        total_cost_inr=Decimal(str(total_cost)),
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
    """List paginated LLM token usage logs for the active workspace."""
    stmt = (
        select(TokenUsageLog)
        .where(TokenUsageLog.workspace_id == auth.workspace_id)
        .order_by(TokenUsageLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await db.execute(stmt)).scalars().all())
