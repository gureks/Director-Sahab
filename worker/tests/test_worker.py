import pytest

from app.worker import WorkerSettings, ping_task


@pytest.mark.asyncio
async def test_ping_task_and_settings() -> None:
    res = await ping_task({})
    assert res == {"status": "worker_ready"}
    assert ping_task in WorkerSettings.functions
