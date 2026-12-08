import asyncio
from datetime import date
from unittest.mock import AsyncMock

from repositories.project import project_repository
from schemas.project.project import ProjectListQueryRequest
from services.project import project_service


def _conn() -> AsyncMock:
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=0)
    conn.fetch = AsyncMock(return_value=[])
    conn.fetchrow = AsyncMock(return_value=None)
    return conn


def _list(conn: AsyncMock, ordenacao: str, q: str | None) -> None:
    asyncio.run(project_repository.get_public_projects(conn, None, None, None, None, ordenacao, 1, 20, False, q))


def test_public_catalogue_search_is_unaccented_and_covers_related_fields() -> None:
    conn = _conn()
    _list(conn, "data_desc", "saude")

    for call in (conn.fetchval.await_args, conn.fetch.await_args):
        sql = call.args[0]
        for fragment in (
            "f_unaccent(",
            "p.process_code",
            "p.source_summary",
            "organizational_units",
            "project_areas",
            "'coordenador'",
            "ESCAPE '\\'",
        ):
            assert fragment in sql
        assert "saude" in call.args[1:]


def test_public_catalogue_title_sort_is_natural() -> None:
    conn = _conn()
    _list(conn, "titulo_asc", None)
    assert "COLLATE natural_sort ASC" in conn.fetch.await_args.args[0]

    conn = _conn()
    _list(conn, "titulo_desc", None)
    assert "COLLATE natural_sort DESC" in conn.fetch.await_args.args[0]


def test_public_catalogue_without_search_does_not_use_unaccent() -> None:
    conn = _conn()
    _list(conn, "titulo_asc", None)
    assert "f_unaccent" not in conn.fetchval.await_args.args[0]
    assert "f_unaccent" not in conn.fetch.await_args.args[0]


def test_managed_projects_search_is_unaccented_and_covers_related_fields() -> None:
    conn = _conn()
    asyncio.run(project_repository.get_user_managed_projects(conn, 7, "professor", 1, 20, "saude"))

    for call in (conn.fetchval.await_args, conn.fetch.await_args):
        sql = call.args[0]
        for fragment in (
            "f_unaccent(",
            "p.process_code",
            "organizational_units",
            "project_areas",
            "project_edit_permissions",
            "ESCAPE '\\'",
        ):
            assert fragment in sql
        assert call.args[1] == 7
        assert "saude" in call.args[1:]


def test_managed_projects_without_search_does_not_use_unaccent() -> None:
    conn = _conn()
    asyncio.run(project_repository.get_user_managed_projects(conn, 7, "professor", 1, 20, None))
    assert "f_unaccent" not in conn.fetchval.await_args.args[0]
    assert "f_unaccent" not in conn.fetch.await_args.args[0]


def test_facets_exclude_their_own_dimension_only() -> None:
    conn = _conn()
    conn.fetch = AsyncMock(side_effect=lambda *args: [{"id": 2, "total": 3}])
    conn.fetchval = AsyncMock(return_value=40)
    conn.fetchrow = AsyncMock(return_value={"min_year": 1992, "max_year": 2032})

    result = asyncio.run(project_repository.get_public_project_facets(conn, [1], [2], None, None, None))

    areas_sql, centros_sql, unidades_sql, cursos_sql = (call.args[0] for call in conn.fetch.await_args_list[:4])
    assert "pal.area_id=ANY" not in areas_sql
    assert "p.center_id=ANY" in areas_sql
    assert "p.center_id=ANY" not in centros_sql
    assert "pal.area_id=ANY" in centros_sql
    assert "pal.area_id=ANY" in unidades_sql and "p.center_id=ANY" in unidades_sql
    assert "pcl.course_id" in cursos_sql

    total_sql = conn.fetchval.await_args.args[0]
    assert project_repository.PUBLIC_CATALOGUE_FILTER in total_sql
    assert "ANY(" not in total_sql

    assert set(result) == {"areas", "centros", "unidades", "cursos", "tipos", "situacoes", "anos", "total_catalogo"}
    assert result["anos"] == {"min": 1992, "max": 2032}
    assert result["areas"] == [{"id": 2, "total": 3}]
    assert result["total_catalogo"] == 40


def _patch_service(monkeypatch, projects: list[dict]) -> tuple[AsyncMock, AsyncMock]:
    list_mock = AsyncMock(return_value=(projects, len(projects)))
    facets_mock = AsyncMock(
        return_value={"areas": [], "centros": [], "unidades": [], "cursos": [], "tipos": [], "situacoes": [], "anos": {"min": None, "max": None}, "total_catalogo": 40}
    )
    monkeypatch.setattr(project_service, "get_public_projects", list_mock)
    monkeypatch.setattr(project_service, "get_public_project_facets", facets_mock)
    return list_mock, facets_mock


def test_list_projects_includes_facets_only_when_requested(monkeypatch) -> None:
    _, facets_mock = _patch_service(monkeypatch, [{"id": 1}])

    response = asyncio.run(project_service.list_projects(object(), ProjectListQueryRequest(incluir_facetas=True)))
    assert response["data"]["total_catalogo"] == 40
    assert set(response["data"]["facetas"]) == {"areas", "centros", "unidades", "cursos", "tipos", "situacoes", "anos"}
    facets_mock.assert_awaited_once()


def test_list_projects_with_empty_result_still_includes_facets(monkeypatch) -> None:
    _patch_service(monkeypatch, [])

    response = asyncio.run(project_service.list_projects(object(), ProjectListQueryRequest(incluir_facetas=True)))

    assert response["data"]["projetos"] == []
    assert response["data"]["total_catalogo"] == 40


def test_list_projects_without_flag_skips_facets(monkeypatch) -> None:
    _, facets_mock = _patch_service(monkeypatch, [{"id": 1}])

    response = asyncio.run(project_service.list_projects(object(), ProjectListQueryRequest()))

    facets_mock.assert_not_awaited()
    assert "facetas" not in response["data"]
    assert "total_catalogo" not in response["data"]


def test_search_clause_splits_terms_into_and_of_blocks() -> None:
    params: list[object] = []
    clause = project_repository._search_clause(params, "saude 4")

    assert clause.startswith(" AND (")
    assert params == ["saude", "4"]
    assert clause.count("f_unaccent(p.title)") == 2
    assert ") AND (f_unaccent(p.title)" in clause
    assert "$1" in clause and "$2" in clause


def test_search_clause_ignores_extra_whitespace_and_limits_terms() -> None:
    params: list[object] = []
    project_repository._search_clause(params, "  saude 	  escolas  ")
    assert params == ["saude", "escolas"]

    params = []
    project_repository._search_clause(params, " ".join(str(i) for i in range(20)))
    assert len(params) == project_repository.MAX_SEARCH_TERMS


def test_search_clause_with_only_whitespace_adds_nothing() -> None:
    params: list[object] = []
    assert project_repository._search_clause(params, "   	 ") == ""
    assert params == []


def test_search_matches_coordinator_without_email() -> None:
    params: list[object] = []
    sql = project_repository._search_clause(params, "ana")

    assert "coordenador" in sql
    assert "institutional_email" not in sql


def test_public_filters_tipos_and_situacoes_use_text_arrays() -> None:
    params: list[object] = []
    where = project_repository._public_filters_where(
        params, q=None, area_ids=None, centro_ids=None, unidade_ids=None, curso_ids=None,
        tipos=["Ensino"], situacoes=["Em andamento"],
    )

    assert params == [["Ensino"], ["Em andamento"]]
    assert "p.source_type=ANY($1::TEXT[])" in where
    assert "p.source_status=ANY($2::TEXT[])" in where


def test_public_filters_ano_requires_overlap_and_some_date() -> None:
    params: list[object] = []
    where = project_repository._public_filters_where(
        params, q=None, area_ids=None, centro_ids=None, unidade_ids=None, curso_ids=None, ano=2024
    )

    assert params == [date(2024, 12, 31), date(2024, 1, 1)]
    assert "(p.starts_at IS NOT NULL OR p.ends_at IS NOT NULL)" in where
    assert "p.starts_at <= $1::DATE" in where
    assert "p.ends_at >= $2::DATE" in where


def test_get_public_projects_applies_new_filters() -> None:
    conn = _conn()
    asyncio.run(
        project_repository.get_public_projects(
            conn, None, None, None, None, "data_desc", 1, 20, False, None,
            tipos=["Ensino"], situacoes=["Em andamento"], ano=2024,
        )
    )

    for call in (conn.fetchval.await_args, conn.fetch.await_args):
        sql = call.args[0]
        assert "p.source_type=ANY" in sql
        assert "p.source_status=ANY" in sql
        assert "p.starts_at <=" in sql
        assert ["Ensino"] in call.args[1:]
        assert date(2024, 12, 31) in call.args[1:]


def test_facets_tipos_situacoes_anos_exclude_own_dimension() -> None:
    conn = _conn()
    conn.fetch = AsyncMock(side_effect=lambda sql, *args: [{"id": "Ensino" if "source_" in sql.split(" FROM")[0] else 2, "total": 4}])

    result = asyncio.run(
        project_repository.get_public_project_facets(
            conn, None, None, None, None, None, ["Ensino"], ["Em andamento"], 2024
        )
    )

    tipos_sql, situacoes_sql = (call.args[0] for call in conn.fetch.await_args_list[4:6])
    assert "p.source_type=ANY" not in tipos_sql
    assert "p.source_status=ANY" in tipos_sql and "p.starts_at <=" in tipos_sql
    assert "p.source_status=ANY" not in situacoes_sql
    assert "p.source_type=ANY" in situacoes_sql and "p.starts_at <=" in situacoes_sql

    anos_sql = conn.fetchrow.await_args.args[0]
    assert "p.starts_at <= $" not in anos_sql
    assert "p.source_type=ANY" in anos_sql

    assert result["tipos"] == [{"value": "Ensino", "total": 4}]
    assert result["situacoes"] == [{"value": "Ensino", "total": 4}]
    assert result["anos"] == {"min": None, "max": None}
