import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class TokenUsageLogOut(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    job_id: uuid.UUID | None
    step_name: str
    model_name: str
    input_tokens: int
    output_tokens: int
    cost_inr: Decimal
    created_at: datetime

    model_config = {"from_attributes": True}


class LedgerSummaryOut(BaseModel):
    total_cost_inr: Decimal
    total_input_tokens: int
    total_output_tokens: int
    total_calls: int
