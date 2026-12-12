import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SourceType = Literal["trend_radar", "creator_audit", "direct_remix"]


class SeedIngestRequest(BaseModel):
    source_type: SourceType = "direct_remix"
    url: str | None = None
    title: str | None = None
    raw_text: str | None = None
    creator_ids: list[uuid.UUID] = Field(..., min_length=1)
    run_in_background: bool = False


class ProductionJobOut(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    topic_seed_id: uuid.UUID
    creator_id: uuid.UUID
    creator_handle: str | None = None
    topic_title: str | None = None
    stage: str
    active_revision: int
    selected_hook_index: int | None
    speech_rate_override: float | None = None
    artifacts: dict = Field(default_factory=dict)
    created_at: datetime

    model_config = {"from_attributes": True}


class JobUpdateRequest(BaseModel):
    topic_title: str | None = None
    speech_rate_override: float | None = Field(default=None, ge=0.7, le=2.0)
    selected_hook_index: int | None = Field(default=None, ge=1, le=3)


class HookApproveRequest(BaseModel):
    hook_index: int = Field(..., ge=1, le=3)


class HookApproveResponse(ProductionJobOut):
    next_job_id: uuid.UUID | None = None


class TopicSeedOut(BaseModel):
    id: uuid.UUID
    source_type: str
    source_url: str | None
    title: str
    extracted_facts: dict
    delta_proof: dict
    created_at: datetime

    model_config = {"from_attributes": True}


class SeedIngestResponse(BaseModel):
    topic_seed: TopicSeedOut
    jobs: list[ProductionJobOut]


class OutlierAnalyzeRequest(BaseModel):
    creator_profile_url: str = Field(..., min_length=6)
    sample_size: int = Field(default=20, ge=5, le=20)
    background: bool = False


class OutlierAnalysisOut(BaseModel):
    id: uuid.UUID
    creator_profile_url: str
    creator_handle: str
    sample_size: int
    median_views: int
    threshold_views: int
    videos: list[dict]
    shortlisted_count: int
    dropped_count: int
    status: str = "done"
    error_message: str | None = None
    processing_steps: list[str] = Field(default_factory=list)
    created_at: datetime

    model_config = {"from_attributes": True}


class JobDetailOut(BaseModel):
    job: ProductionJobOut
    topic_seed: TopicSeedOut
    revisions: list[dict] = Field(default_factory=list)
    feedback_events: list[dict] = Field(default_factory=list)
