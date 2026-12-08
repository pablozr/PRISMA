import asyncio
from unittest.mock import AsyncMock

from routes.admin import router as admin_router
from schemas.admin import AdminUserUpdateRequest
from services.admin import admin_service


class _DummyTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _DummyConn:
    def transaction(self):
        return _DummyTransaction()


def _patch(monkeypatch, target=None, locked=None):
    update_mock = AsyncMock(return_value={"id": 2})
    monkeypatch.setattr(admin_service, "acquire_admin_user_update_lock", AsyncMock())
    monkeypatch.setattr(admin_service, "get_user_role_status", AsyncMock(return_value=target))
    monkeypatch.setattr(admin_service, "lock_active_admin_ids", AsyncMock(return_value=locked or []))
    monkeypatch.setattr(admin_service, "update_user_fields", update_mock)
    return update_mock


def _update(user_id: int, payload: AdminUserUpdateRequest, current_user_id: int = 1) -> dict:
    return asyncio.run(admin_service.update_user(_DummyConn(), user_id, payload, current_user_id))


def test_admin_cannot_demote_self(monkeypatch) -> None:
    update_mock = _patch(monkeypatch)

    result = _update(1, AdminUserUpdateRequest(role="aluno"))

    assert result["status"] is False
    assert result["message"] == "Você não pode remover o seu próprio perfil de administrador."
    update_mock.assert_not_awaited()


def test_admin_cannot_deactivate_self(monkeypatch) -> None:
    update_mock = _patch(monkeypatch)

    result = _update(1, AdminUserUpdateRequest(is_active=False))

    assert result["status"] is False
    assert result["message"] == "Você não pode desativar a sua própria conta."
    update_mock.assert_not_awaited()


def test_cannot_demote_last_active_admin(monkeypatch) -> None:
    update_mock = _patch(monkeypatch, target={"id": 2, "role": "admin", "is_active": True}, locked=[2])

    result = _update(2, AdminUserUpdateRequest(role="aluno"))

    assert result["status"] is False
    assert result["message"] == "A alteração deixaria o sistema sem nenhum administrador ativo."
    update_mock.assert_not_awaited()


def test_can_demote_admin_when_another_remains(monkeypatch) -> None:
    update_mock = _patch(monkeypatch, target={"id": 2, "role": "admin", "is_active": True}, locked=[1, 2])

    result = _update(2, AdminUserUpdateRequest(role="aluno"))

    assert result["status"] is True
    update_mock.assert_awaited_once()


def test_update_missing_user_returns_not_found(monkeypatch) -> None:
    update_mock = _patch(monkeypatch, target=None)

    result = _update(2, AdminUserUpdateRequest(role="aluno"))

    assert result["status"] is False
    assert result["message"] == "Usuário não encontrado."
    update_mock.assert_not_awaited()


def test_patch_admin_user_route_passes_current_user_and_maps_failure(monkeypatch) -> None:
    update_mock = AsyncMock(return_value={"status": False, "message": "bloqueado", "data": None})
    monkeypatch.setattr(admin_router.admin_service, "update_user", update_mock)
    conn = object()
    payload = AdminUserUpdateRequest(role="aluno")

    response = asyncio.run(
        admin_router.patch_admin_user(
            user_id=5, payload=payload, current_user={"id": 1, "role": "admin"}, conn=conn
        )
    )

    update_mock.assert_awaited_once_with(conn, 5, payload, 1)
    assert response.status_code == 400
