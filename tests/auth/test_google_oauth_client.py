import importlib
import sys
import types

import pytest


if "google" not in sys.modules:
    google_module = types.ModuleType("google")
    google_auth_module = types.ModuleType("google.auth")
    google_auth_transport_module = types.ModuleType("google.auth.transport")
    google_auth_transport_requests_module = types.ModuleType("google.auth.transport.requests")
    google_oauth2_module = types.ModuleType("google.oauth2")
    google_oauth2_id_token_module = types.ModuleType("google.oauth2.id_token")

    class _DummyRequest:
        pass

    def _dummy_verify_oauth2_token(*_args, **_kwargs):
        raise NotImplementedError

    google_auth_transport_requests_module.Request = _DummyRequest
    google_oauth2_id_token_module.verify_oauth2_token = _dummy_verify_oauth2_token

    google_module.auth = google_auth_module
    google_auth_module.transport = google_auth_transport_module
    google_auth_transport_module.requests = google_auth_transport_requests_module
    google_module.oauth2 = google_oauth2_module
    google_oauth2_module.id_token = google_oauth2_id_token_module

    sys.modules["google"] = google_module
    sys.modules["google.auth"] = google_auth_module
    sys.modules["google.auth.transport"] = google_auth_transport_module
    sys.modules["google.auth.transport.requests"] = google_auth_transport_requests_module
    sys.modules["google.oauth2"] = google_oauth2_module
    sys.modules["google.oauth2.id_token"] = google_oauth2_id_token_module


google_oauth_client_module = importlib.import_module("integrations.google_oauth_client")
GoogleOAuthClient = google_oauth_client_module.GoogleOAuthClient


def test_verify_id_token_passes_configured_clock_skew(monkeypatch: pytest.MonkeyPatch) -> None:
    client = GoogleOAuthClient()
    expected_nonce = "nonce-123"

    def fake_verify_oauth2_token(raw_id_token: str, _request, audience: str, **kwargs) -> dict:
        assert raw_id_token == "raw-id-token"
        assert audience == "test-google-client"
        assert kwargs["clock_skew_in_seconds"] == 5
        return {
            "iss": "https://accounts.google.com",
            "nonce": expected_nonce,
            "email_verified": True,
            "email": "aluno@edu.unirio.br",
            "hd": "edu.unirio.br",
        }

    monkeypatch.setattr(
        "integrations.google_oauth_client.id_token.verify_oauth2_token",
        fake_verify_oauth2_token,
    )

    payload = client.verify_id_token("raw-id-token", expected_nonce)

    assert payload["email"] == "aluno@edu.unirio.br"


def test_verify_id_token_returns_payload_when_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    client = GoogleOAuthClient()
    expected_payload = {
        "iss": "accounts.google.com",
        "nonce": "nonce-ok",
        "email_verified": True,
        "email": "docente@edu.unirio.br",
        "hd": "edu.unirio.br",
        "sub": "google-sub-1",
    }

    monkeypatch.setattr(
        "integrations.google_oauth_client.id_token.verify_oauth2_token",
        lambda *_args, **_kwargs: expected_payload,
    )

    assert client.verify_id_token("token", "nonce-ok") == expected_payload


def test_verify_id_token_raises_for_nonce_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    client = GoogleOAuthClient()

    monkeypatch.setattr(
        "integrations.google_oauth_client.id_token.verify_oauth2_token",
        lambda *_args, **_kwargs: {
            "iss": "accounts.google.com",
            "nonce": "different-nonce",
            "email_verified": True,
            "email": "aluno@edu.unirio.br",
            "hd": "edu.unirio.br",
        },
    )

    with pytest.raises(ValueError, match="Google nonce invalido"):
        client.verify_id_token("token", "nonce-expected")


def test_verify_id_token_raises_for_unverified_email(monkeypatch: pytest.MonkeyPatch) -> None:
    client = GoogleOAuthClient()

    monkeypatch.setattr(
        "integrations.google_oauth_client.id_token.verify_oauth2_token",
        lambda *_args, **_kwargs: {
            "iss": "accounts.google.com",
            "nonce": "nonce-ok",
            "email_verified": False,
            "email": "aluno@edu.unirio.br",
            "hd": "edu.unirio.br",
        },
    )

    with pytest.raises(ValueError, match="Email Google nao verificado"):
        client.verify_id_token("token", "nonce-ok")
