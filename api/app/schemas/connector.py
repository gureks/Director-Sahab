import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ConnectorType = Literal["rss", "google_trends", "github_trending", "hacker_news", "reddit", "webhook"]


class ConnectorCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    connector_type: ConnectorType
    endpoint_url: str = Field(..., min_length=4)
    config: dict = Field(default_factory=dict)
    is_active: bool = True
    poll_interval_mins: int = Field(default=60, ge=5, le=1440)


class ConnectorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    endpoint_url: str | None = Field(default=None, min_length=4)
    config: dict | None = None
    is_active: bool | None = None
    poll_interval_mins: int | None = Field(default=None, ge=5, le=1440)


class ConnectorOut(ConnectorCreate):
    id: uuid.UUID
    workspace_id: uuid.UUID
    last_polled_at: datetime | None

    model_config = {"from_attributes": True}


class TrendItemOut(BaseModel):
    id: uuid.UUID
    connector_id: uuid.UUID
    connector_name: str | None = None
    title: str
    url: str
    published_at: datetime | None
    summary: str
    score: int
    status: str
    drop_reason: str | None
    metrics: dict
    created_at: datetime

    model_config = {"from_attributes": True}


class TrendDashboardOut(BaseModel):
    total_scraped: int
    shortlisted_count: int
    dropped_count: int
    promoted_count: int
    avg_score: float
    items: list[TrendItemOut]
