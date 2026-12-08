from collections import deque

import asyncpg

from integrations.sie_client import SIEClient
from repositories.sie.sie_repository import create_sync_run, finish_sync_run, upsert_project_bundle
from services.sie.normalizer import normalize_participation, normalize_project


async def _store_rows(
    pool: asyncpg.Pool, sync_run_id: int, rows: list[dict], project_ids: set[int]
) -> tuple[int, int]:
    participants = invalid_rows = 0
    async with pool.acquire() as conn:
        async with conn.transaction():
            for row in rows:
                try:
                    project = normalize_project(row)
                    participation = normalize_participation(row)
                    # Savepoint per row so a failed upsert leaves no partial bundle behind.
                    async with conn.transaction():
                        await upsert_project_bundle(conn, sync_run_id, project, participation)
                except (KeyError, TypeError, ValueError, asyncpg.PostgresError):
                    invalid_rows += 1
                    continue
                project_ids.add(project["sie_project_id"])
                participants += 1
    return participants, invalid_rows


async def synchronize_sie(
    pool: asyncpg.Pool,
    client: SIEClient,
    project_id_step: int,
    slice_row_limit: int,
) -> dict[str, int]:
    async with pool.acquire() as conn:
        # sync_runs.page_size stores the id_projeto slice step.
        sync_run_id = await create_sync_run(conn, project_id_step, "sie_api")

    pages = rows = participants = invalid_rows = 0
    project_ids: set[int] = set()
    try:
        token = await client.fetch_access_token()
        max_id = await client.fetch_max_project_id(token)
        if max_id is None:
            raise RuntimeError("SIE report returned no rows")
        pending = deque(
            (lo, min(lo + project_id_step, max_id + 1)) for lo in range(0, max_id + 1, project_id_step)
        )
        while pending:
            lo, hi = pending.popleft()
            payload = await client.fetch_project_range(token, lo, hi, slice_row_limit)
            slice_rows = payload["data"]
            if len(slice_rows) >= slice_row_limit:
                if hi - lo <= 1:
                    raise RuntimeError(f"SIE slice for id_projeto {lo} reached the row limit")
                mid = (lo + hi) // 2
                pending.appendleft((mid, hi))
                pending.appendleft((lo, mid))
                continue
            if slice_rows:
                stored, invalid = await _store_rows(pool, sync_run_id, slice_rows, project_ids)
                participants += stored
                invalid_rows += invalid
            pages += 1
            rows += len(slice_rows)
    except Exception as error:
        async with pool.acquire() as conn:
            await finish_sync_run(
                conn, sync_run_id, "failed", pages, rows, len(project_ids), participants,
                f"SIE synchronization failed ({type(error).__name__})",
            )
        raise

    async with pool.acquire() as conn:
        status = "partial" if invalid_rows else "success"
        error_summary = f"{invalid_rows} invalid SIE row(s) skipped" if invalid_rows else None
        await finish_sync_run(conn, sync_run_id, status, pages, rows, len(project_ids), participants, error_summary)
    return {
        "sync_run_id": sync_run_id,
        "pages": pages,
        "rows": rows,
        "projects": len(project_ids),
        "participants": participants,
        "is_complete": False,
    }
