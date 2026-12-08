import asyncio
from unittest.mock import AsyncMock

from repositories.project.project_repository import (
    decode_json_columns,
    _project_contract_columns,
    get_user_managed_project_by_id,
    get_user_managed_projects,
)


def test_decode_json_columns_returns_api_objects() -> None:
    row = {
        "institutional": '{"summary":"Resumo"}',
        "editorial": '{"areas":[]}',
        "contacts": '[{"full_name":"Ana","institutional_email":"ana@unirio.br","role":"professor"}]',
        "opportunities": "[]",
    }

    result = decode_json_columns(
        row,
        {
            "institutional": {},
            "editorial": {},
            "contacts": [],
            "opportunities": [],
        },
    )

    assert result["institutional"] == {"summary": "Resumo"}
    assert result["editorial"] == {"areas": []}
    assert result["contacts"] == [{"full_name": "Ana", "institutional_email": "ana@unirio.br", "role": "professor"}]
    assert result["opportunities"] == []


def test_project_contract_includes_project_contacts() -> None:
    query = _project_contract_columns()

    assert "FROM project_participations participation" in query
    assert "person.institutional_email" in query
    assert "LOWER(participation.participant_function)='coordenador'" in query
    assert "AS contacts" in query
    assert "institutional_email IS NOT NULL" not in query
    assert "(person.institutional_email IS NULL)" in query


def _raw_project_row() -> dict:
    return {
        "id": 1,
        "title": "P",
        "contacts": "[]",
        "institutional": '{"status":"Em andamento"}',
        "editorial": '{"description":"Texto longo","areas":[]}',
        "opportunities": None,
    }


def test_managed_projects_decode_json_columns() -> None:
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=1)
    conn.fetch = AsyncMock(return_value=[_raw_project_row()])

    items, total = asyncio.run(get_user_managed_projects(conn, 7, "professor", 1, 10, None))

    assert total == 1
    assert items[0]["institutional"] == {"status": "Em andamento"}
    assert items[0]["editorial"]["description"] == "Texto longo"
    assert items[0]["contacts"] == []
    assert items[0]["opportunities"] == []


def test_managed_project_detail_decodes_json_columns() -> None:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value=_raw_project_row())

    project = asyncio.run(get_user_managed_project_by_id(conn, 1, 7, "professor"))

    assert isinstance(project["editorial"], dict)
    assert isinstance(project["contacts"], list)

    conn.fetchrow = AsyncMock(return_value=None)
    assert asyncio.run(get_user_managed_project_by_id(conn, 1, 7, "professor")) is None
