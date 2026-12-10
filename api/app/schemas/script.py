import uuid
from datetime import datetime

from pydantic import BaseModel


class HookVariant(BaseModel):
    display_text: str
    phonetic_text: str
    audio_key: str | None = None


class ScriptRevisionOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    revision_number: int
    hooks: list[dict]
    body_display_text: str
    body_phonetic_text: str
    master_audio_key: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
