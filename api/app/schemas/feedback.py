import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SwipeDirection = Literal["right", "left", "up", "down"]


class FeedbackRequest(BaseModel):
    raw_feedback: str = Field(..., min_length=1)
    swipe_direction: SwipeDirection | None = None


class FeedbackEventOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    creator_id: uuid.UUID
    stage: str
    swipe_direction: str | None
    raw_feedback: str
    parsed_directives: dict
    applied_to_memory: bool
    created_at: datetime

    model_config = {"from_attributes": True}
