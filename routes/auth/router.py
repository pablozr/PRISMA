import logging
from urllib.parse import urlsplit

import asyncpg
import redis
from fastapi import APIRouter, Request, Depends
from starlette.responses import JSONResponse, RedirectResponse

from core.config.config import COOKIE_AUTH, COOKIE_AUTH_REFRESH, settings
from functions.utils.utils import safe_return_path
from core.cookies.cookies import set_auth_cookies
from core.postgresql.postgresql import postgresql
from core.redis.redis_cache import redis_cache
from core.security.rate_limit import LOGIN_RATE_LIMIT_DEPS
from core.security.security import decode_access_token, validate_token_refresh, validate_token_wrapper
from schemas.auth.auth import UserLoginRequest
from services.auth.auth_service import (
    google_oauth_callback as auth_google_oauth_callback,
    google_oauth_start as auth_google_oauth_start,
    login as auth_login,
    logout as auth_logout,
    refresh_token as auth_refresh,
)

router = APIRouter()
logger = logging.getLogger(__name__)


def _frontend_success_url(return_path: str | None) -> str:
    path = safe_return_path(return_path)
    if not path:
        return settings.FRONTEND_AUTH_SUCCESS_URL
    parts = urlsplit(settings.FRONTEND_AUTH_SUCCESS_URL)
    return f"{parts.scheme}://{parts.netloc}{path}"


def _frontend_auth_error_url(error: str) -> str:
    separator = "&" if "?" in settings.FRONTEND_AUTH_ERROR_URL else "?"
    return f"{settings.FRONTEND_AUTH_ERROR_URL}{separator}error={error}"


@router.post("/login", dependencies=LOGIN_RATE_LIMIT_DEPS)
async def login(
        data: UserLoginRequest,
        conn: asyncpg.Connection = Depends(postgresql.get_db),
        redis_client: redis.Redis = Depends(redis_cache.get_redis),
):
    response = await auth_login(conn, redis_client, data)

    if not response["status"]:
        return JSONResponse(status_code=response.get("status_code", 400), content={"detail": response["message"]})

    access_token = response["data"].pop("accessToken")
    refresh_token = response["data"].pop("refreshToken")

    resp = JSONResponse(status_code=200, content={"message": response["message"], "data": response["data"]})
    set_auth_cookies(resp, access_token, refresh_token)

    return resp
@router.get("/google/start", dependencies=LOGIN_RATE_LIMIT_DEPS)
async def google_oauth_start(
        return_url: str | None = None,
        redis_client: redis.Redis = Depends(redis_cache.get_redis),
):
    response = await auth_google_oauth_start(redis_client, return_url)
    if not response["status"]:
        return RedirectResponse(_frontend_auth_error_url("google_auth_failed"), status_code=302)

    return RedirectResponse(response["data"]["authorizationUrl"], status_code=302)


@router.get("/google/callback", dependencies=LOGIN_RATE_LIMIT_DEPS)
async def google_oauth_callback(
        code: str | None = None,
        state: str | None = None,
        conn: asyncpg.Connection = Depends(postgresql.get_db),
        redis_client: redis.Redis = Depends(redis_cache.get_redis),
):
    if not code or not state:
        return RedirectResponse(_frontend_auth_error_url("google_auth_cancelled"), status_code=302)

    response = await auth_google_oauth_callback(conn, redis_client, code, state)
    if not response["status"]:
        logger.warning("Google OAuth callback failed: %s", response["message"])
        return RedirectResponse(_frontend_auth_error_url("google_auth_failed"), status_code=302)

    access_token = response["data"].get("accessToken")
    refresh_token = response["data"].get("refreshToken")
    session_id = response["data"].get("sessionId")

    if not access_token or not refresh_token:
        logger.error("Google OAuth callback completed without session tokens")
        return RedirectResponse(_frontend_auth_error_url("google_auth_failed"), status_code=302)

    redirect_response = RedirectResponse(_frontend_success_url(response["data"].get("returnPath")), status_code=302)
    set_auth_cookies(redirect_response, access_token, refresh_token, session_id)
    return redirect_response


@router.get("/me")
async def me(user: dict = Depends(validate_token_wrapper)):
    return JSONResponse(
        status_code=200,
        content={"message": "Authenticated user retrieved", "data": {"user": user}},
    )


@router.post("/logout")
async def logout(
        request: Request,
        _user: dict = Depends(validate_token_wrapper),
        redis_client: redis.Redis = Depends(redis_cache.get_redis),
):
    session_id = request.cookies.get("session_id")

    if not session_id and getattr(request.state, "token", None):
        try:
            session_id = decode_access_token(request.state.token).get("sessionId")
        except Exception:
            session_id = None

    if not session_id:
        return JSONResponse(status_code=400, content={"detail": "Session ID cookie is missing"})

    response = await auth_logout(redis_client, session_id)

    if not response["status"]:
        return JSONResponse(status_code=400, content={"detail": response["message"]})

    resp = JSONResponse(status_code=200, content={"message": response["message"], "data": response["data"]})
    resp.delete_cookie(COOKIE_AUTH, path="/", samesite="lax")
    resp.delete_cookie(COOKIE_AUTH_REFRESH, path="/", samesite="lax")
    resp.delete_cookie("session_id", path="/", samesite="lax")

    return resp
@router.post("/refresh", dependencies=[*LOGIN_RATE_LIMIT_DEPS, Depends(validate_token_refresh)])
async def refresh_token(
        request: Request,
        conn: asyncpg.Connection = Depends(postgresql.get_db),
        redis_client: redis.Redis = Depends(redis_cache.get_redis),
):
    response = await auth_refresh(conn, redis_client, request.state.token)

    if not response["status"]:
        return JSONResponse(status_code=400, content={"detail": response["message"]})

    access_token = response["data"].pop("accessToken")
    refresh_token = response["data"].pop("refreshToken")

    session_id = response["data"].pop("sessionId", None)
    if not session_id:
        try:
            session_id = decode_access_token(access_token).get("sessionId")
        except Exception:
            session_id = None

    resp = JSONResponse(status_code=200, content={"message": response["message"], "data": response["data"]})
    set_auth_cookies(resp, access_token, refresh_token, session_id)

    return resp
