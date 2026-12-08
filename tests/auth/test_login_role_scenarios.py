import asyncio
import os
from unittest.mock import AsyncMock, Mock

os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_USER", "postgres")
os.environ.setdefault("DB_PASSWORD", "postgres")
os.environ.setdefault("DB_NAME", "prisma")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client")

from schemas.auth.auth import UserLoginRequest
from services.auth import auth_service

NON_ADMIN_MESSAGE = (
    "O acesso com e-mail e senha é exclusivo da administração. "
    "Professores e estudantes entram com a conta Google institucional."
)
INVALID_MESSAGE = "E-mail ou senha incorretos"


def _login(monkeypatch, row, password_ok: bool, email: str = "user@edu.unirio.br") -> dict:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value=row)
    monkeypatch.setattr(auth_service, "verify_password", Mock(return_value=password_ok))
    monkeypatch.setattr(auth_service, "_create_session_tokens", AsyncMock(return_value=("a", "r")))
    return asyncio.run(auth_service.login(conn, object(), UserLoginRequest(email=email, password="Senha123!")))


def test_login_wrong_password_returns_invalid_credentials(monkeypatch) -> None:
    result = _login(monkeypatch, {"id": 1, "password_hash": "h", "role": "admin"}, password_ok=False)
    assert result["status"] is False
    assert result["message"] == INVALID_MESSAGE
    assert "status_code" not in result


def test_login_unknown_user_returns_invalid_credentials(monkeypatch) -> None:
    result = _login(monkeypatch, None, password_ok=True)
    assert result["status"] is False
    assert result["message"] == INVALID_MESSAGE


def test_login_always_runs_bcrypt_so_timing_does_not_reveal_accounts(monkeypatch) -> None:
    for row in (None, {"id": 4, "password_hash": None, "role": "professor"}):
        verify = Mock(return_value=False)
        monkeypatch.setattr(auth_service, "verify_password", verify)
        conn = AsyncMock()
        conn.fetchrow = AsyncMock(return_value=row)
        result = asyncio.run(auth_service.login(conn, object(), UserLoginRequest(email="x@edu.unirio.br", password="Senha123!")))
        assert result["message"] == INVALID_MESSAGE
        verify.assert_called_once_with("Senha123!", auth_service._TIMING_DUMMY_HASH)


def test_login_user_without_password_hash_returns_invalid_credentials(monkeypatch) -> None:
    result = _login(monkeypatch, {"id": 4, "password_hash": None, "role": "professor"}, password_ok=True)
    assert result["status"] is False
    assert result["message"] == INVALID_MESSAGE


def test_login_non_admin_with_wrong_password_does_not_reveal_role(monkeypatch) -> None:
    result = _login(monkeypatch, {"id": 3, "password_hash": "h", "role": "professor"}, password_ok=False)
    assert result["message"] == INVALID_MESSAGE
    assert "status_code" not in result


def test_login_unexpected_error_returns_500(monkeypatch) -> None:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(side_effect=RuntimeError("boom"))
    result = asyncio.run(
        auth_service.login(conn, object(), UserLoginRequest(email="a@edu.unirio.br", password="Senha123!"))
    )
    assert result["status"] is False
    assert result["status_code"] == 500
    assert result["message"] == "Erro interno. Tente novamente em instantes."


def test_login_common_allows_only_admin_with_valid_credentials(monkeypatch) -> None:
    conn = AsyncMock()
    redis_client = object()
    admin_row = {
        "id": 1,
        "institutional_email": "admin@edu.unirio.br",
        "password_hash": "hashed-password",
        "role": "admin",
    }
    conn.fetchrow = AsyncMock(return_value=admin_row)

    verify_password_mock = Mock(return_value=True)
    create_tokens_mock = AsyncMock(return_value=("token-a", "token-r"))

    monkeypatch.setattr(auth_service, "verify_password", verify_password_mock)
    monkeypatch.setattr(auth_service, "_create_session_tokens", create_tokens_mock)

    result = asyncio.run(
        auth_service.login(
            conn,
            redis_client,
            UserLoginRequest(email="admin@edu.unirio.br", password="Admin123!"),
        )
    )

    assert result["status"] is True
    verify_password_mock.assert_called_once_with("Admin123!", "hashed-password")
    create_tokens_mock.assert_awaited_once_with(dict(admin_row), redis_client)


def test_login_common_rejects_tecnico_even_with_valid_password(monkeypatch) -> None:
    conn = AsyncMock()
    redis_client = object()
    tecnico_row = {
        "id": 2,
        "institutional_email": "tecnico@edu.unirio.br",
        "password_hash": "hashed-password",
        "role": "tecnico",
    }
    conn.fetchrow = AsyncMock(return_value=tecnico_row)

    verify_password_mock = Mock(return_value=True)
    create_tokens_mock = AsyncMock()

    monkeypatch.setattr(auth_service, "verify_password", verify_password_mock)
    monkeypatch.setattr(auth_service, "_create_session_tokens", create_tokens_mock)

    result = asyncio.run(
        auth_service.login(
            conn,
            redis_client,
            UserLoginRequest(email="tecnico@edu.unirio.br", password="Tec12345!"),
        )
    )

    assert result["status"] is False
    assert result["status_code"] == 403
    assert result["message"] == NON_ADMIN_MESSAGE
    verify_password_mock.assert_called_once()
    create_tokens_mock.assert_not_awaited()


def test_login_common_rejects_professor_even_with_valid_password(monkeypatch) -> None:
    conn = AsyncMock()
    redis_client = object()
    professor_row = {
        "id": 3,
        "institutional_email": "prof@edu.unirio.br",
        "password_hash": "hashed-password",
        "role": "professor",
    }
    conn.fetchrow = AsyncMock(return_value=professor_row)

    verify_password_mock = Mock(return_value=True)
    create_tokens_mock = AsyncMock()

    monkeypatch.setattr(auth_service, "verify_password", verify_password_mock)
    monkeypatch.setattr(auth_service, "_create_session_tokens", create_tokens_mock)

    result = asyncio.run(
        auth_service.login(
            conn,
            redis_client,
            UserLoginRequest(email="prof@edu.unirio.br", password="Prof123!"),
        )
    )

    assert result["status"] is False
    assert result["status_code"] == 403
    assert result["message"] == NON_ADMIN_MESSAGE
    verify_password_mock.assert_called_once()
    create_tokens_mock.assert_not_awaited()
