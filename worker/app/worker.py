import sys
from pathlib import Path
from typing import Any

from arq.connections import RedisSettings
from pydantic_settings import BaseSettings, SettingsConfigDict

_WORKER_ROOT = str(Path(__file__).resolve().parent.parent)
if _WORKER_ROOT not in sys.path:
    sys.path.insert(0, _WORKER_ROOT)

from audio.pipeline import run_voice_audition_task
from visuals.pipeline_task import render_storyboard_visuals_task


class WorkerConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    REDIS_URL: str = "redis://localhost:6379/0"


config = WorkerConfig()


async def ping_task(ctx: dict[str, Any]) -> dict[str, str]:
    """Phase 1 health-check task for ARQ worker verification."""
    return {"status": "worker_ready"}


class WorkerSettings:
    functions = [ping_task, run_voice_audition_task, render_storyboard_visuals_task]
    redis_settings = RedisSettings.from_dsn(config.REDIS_URL)
