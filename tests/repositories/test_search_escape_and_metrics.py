import asyncio
from unittest.mock import AsyncMock

from functions.utils.utils import escape_like
from repositories.admin import admin_repository
from repositories.project import project_repository
from repositories.user import user_repository

ESCAPED = "50\\%\\_x"
ESCAPE_CLAUSE = "ESCAPE '\\'"


def _calls(conn: AsyncMock) -> list:
    return [*conn.fetchrow.await_args_list, *conn.fetchval.await_args_list, *conn.fetch.await_args_list]


def _conn() -> AsyncMock:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value={"total": 0})
    conn.fetchval = AsyncMock(return_value=0)
    conn.fetch = AsyncMock(return_value=[])
    return conn


def _assert_escaped(conn: AsyncMock) -> None:
    calls = _calls(conn)
    assert calls
    for call in calls:
        assert ESCAPE_CLAUSE in call.args[0]
        assert ESCAPED in call.args[1:]


def test_escape_like_escapes_wildcards_and_backslash() -> None:
    assert escape_like("100%_a\\b") == "100\\%\\_a\\\\b"
    assert escape_like(None) is None


def test_public_catalogue_search_escapes_like_wildcards() -> None:
    conn = _conn()
    asyncio.run(project_repository.get_public_projects(conn, None, None, None, None, "titulo_asc", 1, 20, False, "50%_x"))
    _assert_escaped(conn)


def test_managed_projects_search_escapes_like_wildcards() -> None:
    conn = _conn()
    asyncio.run(project_repository.get_user_managed_projects(conn, 1, "admin", 1, 20, "50%_x"))
    _assert_escaped(conn)


def test_admin_project_search_escapes_like_wildcards() -> None:
    conn = _conn()
    asyncio.run(admin_repository.count_admin_projects(conn, "50%_x"))
    asyncio.run(admin_repository.list_admin_projects_paginated(conn, "50%_x", 20, 0))
    _assert_escaped(conn)


def test_user_search_escapes_like_wildcards() -> None:
    conn = _conn()
    asyncio.run(user_repository.count_users(conn, "50%_x"))
    asyncio.run(user_repository.list_users_paginated(conn, "50%_x", 20, 0))
    _assert_escaped(conn)


def test_inactive_projects_metric_is_complement_of_public_catalogue() -> None:
    conn = _conn()
    conn.fetchrow = AsyncMock(return_value=None)
    asyncio.run(admin_repository.get_dashboard_metrics_row(conn))
    query = conn.fetchrow.await_args.args[0]
    assert f"NOT ({project_repository.PUBLIC_CATALOGUE_FILTER})" in query


def test_admin_project_managers_are_deduplicated_per_person() -> None:
    conn = _conn()
    asyncio.run(admin_repository.list_admin_projects_paginated(conn, None, 20, 0))
    assert "DISTINCT ON (person.id)" in conn.fetch.await_args.args[0]
