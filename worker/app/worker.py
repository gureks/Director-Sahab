from typing import Any

from arq.connections import RedisSettings
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    REDIS_URL: str = "redis://localhost:6379/0"


config = WorkerConfig()


async def ping_task(ctx: dict[str, Any]) -> dict[str, str]:
    """Phase 1 health-check task for ARQ worker verification."""
    return {"status": "worker_ready"}


class WorkerSettings:
    functions = [ping_task]
    redis_settings = RedisSettings.from_dsn(config.REDIS_URL)
