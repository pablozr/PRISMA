import asyncio
from unittest.mock import ANY, AsyncMock

import pytest

from core.config.config import settings
from workers import sie_sync_worker


class Stop(BaseException):
    pass


def test_worker_uses_sie_timeout_and_slice_settings(monkeypatch) -> None:
    timeouts = []

    class FakeAsyncClient:
        def __init__(self, timeout):
            timeouts.append(timeout)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc_info):
            return False

    synchronize_sie = AsyncMock(side_effect=Stop())
    monkeypatch.setattr(settings, "SIE_EMAIL", "x")
    monkeypatch.setattr(settings, "SIE_PASSWORD", "y")
    monkeypatch.setattr(settings, "SIE_HTTP_TIMEOUT_SECONDS", 77.0)
    monkeypatch.setattr(sie_sync_worker.postgresql, "connect", AsyncMock())
    monkeypatch.setattr(sie_sync_worker.postgresql, "disconnect", AsyncMock())
    monkeypatch.setattr(sie_sync_worker.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(sie_sync_worker, "synchronize_sie", synchronize_sie)

    with pytest.raises(Stop):
        asyncio.run(sie_sync_worker.run_forever())

    assert timeouts == [77.0]
    synchronize_sie.assert_awaited_once_with(
        ANY, ANY, settings.SIE_SYNC_PROJECT_ID_STEP, settings.SIE_SYNC_SLICE_ROW_LIMIT
    )
