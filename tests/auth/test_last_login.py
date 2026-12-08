import asyncio
from unittest.mock import AsyncMock, Mock

from schemas.auth.auth import UserLoginRequest
from services.auth import auth_service


def _run_login(monkeypatch, row: dict, password_ok: bool = True) -> AsyncMock:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value=row)
    last_login_mock = AsyncMock()

    monkeypatch.setattr(auth_service, "verify_password", Mock(return_value=password_ok))
    monkeypatch.setattr(auth_service, "_create_session_tokens", AsyncMock(return_value=("a", "r")))
    monkeypatch.setattr(auth_service, "update_user_last_login", last_login_mock)

    asyncio.run(
        auth_service.login(
            conn,
            object(),
            UserLoginRequest(email="admin@edu.unirio.br", password="Admin123!"),
        )
    )
    return last_login_mock


def test_login_updates_last_login_for_admin(monkeypatch) -> None:
    row = {"id": 1, "institutional_email": "admin@edu.unirio.br", "password_hash": "h", "role": "admin"}

    last_login_mock = _run_login(monkeypatch, row)

    last_login_mock.assert_awaited_once()
    assert last_login_mock.await_args.args[1] == 1


def test_login_wrong_password_does_not_update_last_login(monkeypatch) -> None:
    row = {"id": 1, "institutional_email": "admin@edu.unirio.br", "password_hash": "h", "role": "admin"}

    last_login_mock = _run_login(monkeypatch, row, password_ok=False)

    last_login_mock.assert_not_awaited()


def test_login_non_admin_does_not_update_last_login(monkeypatch) -> None:
    row = {"id": 2, "institutional_email": "t@edu.unirio.br", "password_hash": "h", "role": "tecnico"}

    last_login_mock = _run_login(monkeypatch, row)

    last_login_mock.assert_not_awaited()


def test_google_callback_updates_last_login(monkeypatch) -> None:
    conn = AsyncMock()
    last_login_mock = AsyncMock()

    monkeypatch.setattr(auth_service.cache_service, "get_by_key", AsyncMock(return_value={"nonce": "n"}))
    monkeypatch.setattr(auth_service.cache_service, "delete_by_key", AsyncMock())
    monkeypatch.setattr(auth_service.google_oauth_client, "exchange_code", AsyncMock(return_value={"id_token": "x"}))
    monkeypatch.setattr(auth_service.google_oauth_client, "verify_id_token", Mock(return_value={"email": "u@x.com"}))
    monkeypatch.setattr(auth_service, "_find_or_create_google_user", AsyncMock(return_value={"id": 9, "role": "aluno"}))
    monkeypatch.setattr(auth_service, "_create_session_tokens", AsyncMock(return_value=("a", "r")))
    monkeypatch.setattr(auth_service, "decode_access_token", lambda token: {})
    monkeypatch.setattr(auth_service, "update_user_last_login", last_login_mock)

    asyncio.run(auth_service.google_oauth_callback(conn, object(), "code", "state"))

    last_login_mock.assert_awaited_once()
    assert last_login_mock.await_args.args[1] == 9
