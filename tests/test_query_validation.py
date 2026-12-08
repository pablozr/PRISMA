from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from core.postgresql.postgresql import postgresql
from core.security import security
from main import API_PREFIX, app
from routes.projects import router as projects_router


async def fake_get_db():
    yield object()


@pytest.fixture
def client():
    app.dependency_overrides[postgresql.get_db] = fake_get_db
    app.dependency_overrides[security.validate_token_wrapper] = lambda: {
        "id": 1,
        "role": "admin",
        "email": "a@edu.unirio.br",
    }
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "path",
    [
        "/projects?page=0",
        "/projects?page_size=0",
        "/projects?page_size=1000",
        "/projects?ordenacao=xyz",
        "/projects?area_ids=-1",
        "/projects?incluir_facetas=abc",
        "/projects?ano=1800",
        "/projects?ano=2200",
        "/projects?ano=abc",
        "/projects?tipos=" + "x" * 121,
        "/me/projects?page=0",
        "/admin/users?page_size=1000",
        "/admin/projects?page=0",
        "/admin/sync-runs?page=0",
        "/catalogues/areas-tematicas?limit=0",
    ],
)
def test_invalid_query_params_return_422(client, path) -> None:
    response = client.get(f"{API_PREFIX}{path}")

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_valid_query_params_return_200(client, monkeypatch) -> None:
    monkeypatch.setattr(
        projects_router,
        "list_projects",
        AsyncMock(return_value={"status": True, "message": "ok", "data": {}}),
    )

    response = client.get(f"{API_PREFIX}/projects?page=1")

    assert response.status_code == 200


def test_new_project_filters_return_200(client, monkeypatch) -> None:
    monkeypatch.setattr(
        projects_router,
        "list_projects",
        AsyncMock(return_value={"status": True, "message": "ok", "data": {}}),
    )

    response = client.get(f"{API_PREFIX}/projects?tipos=Ensino&situacoes=Em%20andamento&ano=2024")

    assert response.status_code == 200


def test_incluir_facetas_true_is_accepted(client, monkeypatch) -> None:
    monkeypatch.setattr(
        projects_router,
        "list_projects",
        AsyncMock(return_value={"status": True, "message": "ok", "data": {}}),
    )

    response = client.get(f"{API_PREFIX}/projects?incluir_facetas=true")

    assert response.status_code == 200
