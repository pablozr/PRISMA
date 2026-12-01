from starlette.responses import JSONResponse, RedirectResponse

from core.config.config import COOKIE_AUTH, COOKIE_AUTH_REFRESH, settings


def set_auth_cookies(resp: JSONResponse | RedirectResponse, access_token: str, refresh_token: str, session_id: str | None = None) -> None:
    secure = settings.ENVIRONMENT == "production"
    access_max_age = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    refresh_max_age = settings.REFRESH_TOKEN_EXPIRE_MINUTES * 60

    resp.set_cookie(
        key=COOKIE_AUTH,
        value=access_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
        max_age=access_max_age,
    )

    resp.set_cookie(
        key=COOKIE_AUTH_REFRESH,
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
        max_age=refresh_max_age,
    )

    if session_id:
        resp.set_cookie(
            key="session_id",
            value=session_id,
            httponly=True,
            secure=secure,
            samesite="lax",
            path="/",
            max_age=refresh_max_age,
        )
