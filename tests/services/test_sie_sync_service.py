import asyncio
from contextlib import asynccontextmanager
from unittest.mock import ANY, AsyncMock

import asyncpg
import pytest

from services.sie import sync_service


class Pool:
    @asynccontextmanager
    async def acquire(self):
        yield Connection()


class Connection:
    @asynccontextmanager
    async def transaction(self):
        yield


class FakeClient:
    def __init__(self, rows_by_id: dict[int, list[dict]], max_id: int | None):
        self.rows_by_id = rows_by_id
        self.max_id = max_id
        self.calls: list[tuple[int, int, int]] = []

    async def fetch_access_token(self) -> str:
        return "token"

    async def fetch_max_project_id(self, token: str) -> int | None:
        assert token == "token"
        return self.max_id

    async def fetch_project_range(self, token: str, start_id: int, end_id: int, row_limit: int) -> dict:
        assert token == "token"
        self.calls.append((start_id, end_id, row_limit))
        rows = [row for pid, pid_rows in sorted(self.rows_by_id.items()) if start_id <= pid < end_id for row in pid_rows]
        return {"data": rows[:row_limit]}


@pytest.fixture
def mocks(monkeypatch):
    create_sync_run = AsyncMock(return_value=17)
    finish_sync_run = AsyncMock()
    upsert_project_bundle = AsyncMock()
    monkeypatch.setattr(sync_service, "create_sync_run", create_sync_run)
    monkeypatch.setattr(sync_service, "finish_sync_run", finish_sync_run)
    monkeypatch.setattr(sync_service, "upsert_project_bundle", upsert_project_bundle)
    monkeypatch.setattr(sync_service, "normalize_project", lambda row: {"sie_project_id": row["id"]})
    monkeypatch.setattr(sync_service, "normalize_participation", lambda row: {})
    return create_sync_run, finish_sync_run, upsert_project_bundle


def upserted_rows(upsert_project_bundle) -> list[int]:
    return [call.args[2]["sie_project_id"] for call in upsert_project_bundle.await_args_list]


def test_sync_slices_by_project_id_and_never_deactivates_existing_access(mocks) -> None:
    create_sync_run, finish_sync_run, upsert_project_bundle = mocks
    client = FakeClient({pid: [{"id": pid}] for pid in (1, 12, 25)}, max_id=25)

    result = asyncio.run(sync_service.synchronize_sie(Pool(), client, 10, 100))

    assert client.calls == [(0, 10, 100), (10, 20, 100), (20, 26, 100)]
    create_sync_run.assert_awaited_once_with(ANY, 10, "sie_api")
    assert upserted_rows(upsert_project_bundle) == [1, 12, 25]
    finish_sync_run.assert_awaited_once_with(  # No deactivation call is made for an incomplete run.
        ANY, 17, "success", 3, 3, 3, 3, None
    )
    assert result["pages"] == 3
    assert result["is_complete"] is False


def test_empty_slice_counts_as_page_without_upsert(mocks) -> None:
    _, finish_sync_run, upsert_project_bundle = mocks
    client = FakeClient({5: [{"id": 5}], 25: [{"id": 25}]}, max_id=25)

    asyncio.run(sync_service.synchronize_sie(Pool(), client, 10, 100))

    assert upserted_rows(upsert_project_bundle) == [5, 25]
    finish_sync_run.assert_awaited_once_with(ANY, 17, "success", 3, 2, 2, 2, None)


def test_full_slice_is_split_and_truncated_response_is_not_stored(mocks) -> None:
    _, finish_sync_run, upsert_project_bundle = mocks
    client = FakeClient({pid: [{"id": pid}] for pid in (0, 1, 2, 3)}, max_id=3)

    result = asyncio.run(sync_service.synchronize_sie(Pool(), client, 10, 3))

    assert client.calls == [(0, 4, 3), (0, 2, 3), (2, 4, 3)]
    assert sorted(upserted_rows(upsert_project_bundle)) == [0, 1, 2, 3]
    assert result["pages"] == 2
    assert result["rows"] == 4
    finish_sync_run.assert_awaited_once_with(ANY, 17, "success", 2, 4, 4, 4, None)


def test_single_id_reaching_row_limit_fails_the_run(mocks) -> None:
    _, finish_sync_run, upsert_project_bundle = mocks
    client = FakeClient({1: [{"id": 1}] * 3}, max_id=1)

    with pytest.raises(RuntimeError, match="reached the row limit"):
        asyncio.run(sync_service.synchronize_sie(Pool(), client, 10, 3))

    upsert_project_bundle.assert_not_awaited()
    assert finish_sync_run.await_args.args[2] == "failed"


def test_empty_report_fails_the_run(mocks) -> None:
    _, finish_sync_run, _ = mocks

    with pytest.raises(RuntimeError, match="no rows"):
        asyncio.run(sync_service.synchronize_sie(Pool(), FakeClient({}, max_id=None), 10, 100))

    assert finish_sync_run.await_args.args[2] == "failed"


def test_invalid_row_is_skipped_and_marks_run_partial(mocks) -> None:
    _, finish_sync_run, upsert_project_bundle = mocks
    client = FakeClient({1: [{"id": 1}, {"other": 2}]}, max_id=1)

    asyncio.run(sync_service.synchronize_sie(Pool(), client, 10, 100))

    assert upserted_rows(upsert_project_bundle) == [1]
    finish_sync_run.assert_awaited_once_with(ANY, 17, "partial", 1, 2, 1, 1, "1 invalid SIE row(s) skipped")


def test_database_error_on_one_row_is_skipped_without_aborting(mocks) -> None:
    _, finish_sync_run, upsert_project_bundle = mocks
    upsert_project_bundle.side_effect = [asyncpg.UniqueViolationError("dup"), None]
    client = FakeClient({1: [{"id": 1}], 2: [{"id": 2}]}, max_id=2)

    asyncio.run(sync_service.synchronize_sie(Pool(), client, 10, 100))

    assert upsert_project_bundle.await_count == 2
    assert finish_sync_run.await_args.args[2] == "partial"


def test_failed_sync_persists_a_sanitized_error_summary(monkeypatch) -> None:
    finish_sync_run = AsyncMock()
    monkeypatch.setattr(sync_service, "create_sync_run", AsyncMock(return_value=17))
    monkeypatch.setattr(sync_service, "finish_sync_run", finish_sync_run)

    class FailingClient:
        async def fetch_access_token(self) -> str:
            raise RuntimeError("credential=do-not-persist")

    with pytest.raises(RuntimeError, match="credential=do-not-persist"):
        asyncio.run(sync_service.synchronize_sie(Pool(), FailingClient(), 10, 100))

    error_summary = finish_sync_run.await_args.args[-1]
    assert error_summary == "SIE synchronization failed (RuntimeError)"
    assert "credential" not in error_summary
