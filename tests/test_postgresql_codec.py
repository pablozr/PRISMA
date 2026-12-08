import asyncio
import json
from unittest.mock import AsyncMock, call

from core.postgresql import postgresql as pg_module
from core.postgresql.postgresql import PostgreSQL, _init_connection


def test_init_connection_registers_json_codecs():
    conn = AsyncMock()

    asyncio.run(_init_connection(conn))

    kwargs = dict(encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    assert conn.set_type_codec.await_count == 2
    conn.set_type_codec.assert_has_awaits(
        [call("jsonb", **kwargs), call("json", **kwargs)]
    )


def test_connect_passes_init_to_pool(monkeypatch):
    create_pool = AsyncMock(return_value=object())
    monkeypatch.setattr(pg_module.asyncpg, "create_pool", create_pool)

    asyncio.run(PostgreSQL().connect())

    assert create_pool.await_args.kwargs["init"] is _init_connection
