import asyncio
from urllib.parse import urlsplit
from unittest.mock import AsyncMock

import pytest

from core.config.config import settings
from functions.utils.utils import safe_return_path
from routes.auth import router as auth_router
from services.auth import auth_service


@pytest.mark.parametrize("value", ["/catalogo?q=saude&area=1", "/my-projects"])
def test_safe_return_path_accepts_internal_paths(value) -> None:
    assert safe_return_path(value) == value


@pytest.mark.parametrize(
    "value",
    ["https://evil.com", "//evil.com", "/\\evil.com", "javascript:alert(1)", "/signin?x", "catalogo", "", None, "/a\n"],
)
def test_safe_return_path_rejects_unsafe_values(value) -> None:
    assert safe_return_path(value) is None


def _patch_start(monkeypatch):
    set_by_key = AsyncMock()
    monkeypatch.setattr(auth_service.cache_service, "set_by_key", set_by_key)
    monkeypatch.setattr(
        auth_service.google_oauth_client, "build_authorization_url", lambda state, nonce: "https://google/auth"
    )
    return set_by_key


def test_google_start_stores_return_path(monkeypatch) -> None:
    set_by_key = _patch_start(monkeypatch)

    result = asyncio.run(auth_service.google_oauth_start(object(), "/catalogo?q=x"))

    assert result["status"] is True
    assert set_by_key.await_args.kwargs["value"]["return_path"] == "/catalogo?q=x"


def test_google_start_drops_external_return_path(monkeypatch) -> None:
    set_by_key = _patch_start(monkeypatch)

    asyncio.run(auth_service.google_oauth_start(object(), "https://evil.com"))

    assert set_by_key.await_args.kwargs["value"]["return_path"] is None


def _callback(monkeypatch, data):
    monkeypatch.setattr(
        auth_router,
        "auth_google_oauth_callback",
        AsyncMock(return_value={"status": True, "data": data}),
    )
    return asyncio.run(auth_router.google_oauth_callback(code="code", state="state", conn=object(), redis_client=object()))


def test_google_callback_redirects_to_return_path(monkeypatch) -> None:
    response = _callback(
        monkeypatch,
        {"accessToken": "a", "refreshToken": "r", "sessionId": "s", "returnPath": "/catalogo?q=x"},
    )

    parts = urlsplit(settings.FRONTEND_AUTH_SUCCESS_URL)
    assert response.headers["location"] == f"{parts.scheme}://{parts.netloc}/catalogo?q=x"


def test_google_callback_without_return_path_uses_default(monkeypatch) -> None:
    response = _callback(monkeypatch, {"accessToken": "a", "refreshToken": "r", "sessionId": "s"})

    assert response.headers["location"] == settings.FRONTEND_AUTH_SUCCESS_URL
