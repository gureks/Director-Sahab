import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator


class CreatorBase(BaseModel):
    handle: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=100)
    avatar_url: str | None = None
    brand_voice_prompt: str = Field(..., min_length=1)
    persona_profile: dict[str, Any] = Field(default_factory=dict)
    phonetic_dictionary: dict[str, str] = Field(default_factory=dict)
    default_speech_rate: Decimal = Field(default=Decimal("1.15"), ge=Decimal("0.70"), le=Decimal("2.00"))
    voicestudio_voice_id: str = Field(..., min_length=1)
    heygen_look_pool: list[str] = Field(..., min_length=1)
    platform_cta_configs: dict = Field(default_factory=dict)
    proxy_config: dict | None = None

    @field_validator("heygen_look_pool")
    @classmethod
    def validate_look_pool(cls, v: list[str]) -> list[str]:
        cleaned = [item.strip() for item in v if item and item.strip()]
        if len(cleaned) < 1:
            raise ValueError("At least 1 HeyGen avatar look ID is required (4 recommended).")
        return cleaned


class CreatorCreate(CreatorBase):
    pass


class CreatorUpdate(BaseModel):
    handle: str | None = Field(default=None, min_length=2, max_length=64)
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    avatar_url: str | None = None
    brand_voice_prompt: str | None = Field(default=None, min_length=1)
    persona_profile: dict[str, Any] | None = None
    phonetic_dictionary: dict[str, str] | None = None
    default_speech_rate: Decimal | None = Field(default=None, ge=Decimal("0.70"), le=Decimal("2.00"))
    voicestudio_voice_id: str | None = Field(default=None, min_length=1)
    heygen_look_pool: list[str] | None = None
    platform_cta_configs: dict | None = None
    proxy_config: dict | None = None

    @field_validator("heygen_look_pool")
    @classmethod
    def validate_look_pool(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        cleaned = [item.strip() for item in v if item and item.strip()]
        if len(cleaned) < 1:
            raise ValueError("At least 1 HeyGen avatar look ID is required (4 recommended).")
        return cleaned


class CreatorOut(CreatorBase):
    id: uuid.UUID
    workspace_id: uuid.UUID
    last_used_look: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PersonaMarkdownRequest(BaseModel):
    markdown: str = Field(..., min_length=1)


class PersonaMarkdownResponse(BaseModel):
    persona_profile: dict[str, Any]
    suggested_brand_voice_prompt: str
