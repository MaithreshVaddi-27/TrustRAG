"""
CiteLatch API — Authentication routes.
"""

from __future__ import annotations

import secrets
from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status
from slowapi import Limiter

from app.api.deps import ACCESS_COOKIE, CSRF_COOKIE, get_current_user, oauth2_scheme
from app.api.rate_limiting import client_key
from app.api.v1.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse
from app.config.settings import get_settings
from app.security.exceptions import AuthenticationError
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
# Key by the proxy-aware client_key (same identity as the global limiter):
# get_remote_address is the direct peer, so behind Render/Cloudflare every
# user would share one 5/min login bucket — a trivial login DoS.
_auth_limiter = Limiter(key_func=client_key)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
@_auth_limiter.limit("3/hour")
async def register(request: Request, schema: UserRegister) -> UserResponse:
    """Register user details and return profile info."""
    return await auth_service.register_user(schema)


@router.post("/login", response_model=TokenResponse, summary="User login session generation")
@_auth_limiter.limit("5/minute")
async def login(request: Request, response: Response, schema: UserLogin) -> TokenResponse:
    """Verify credentials, return the access JWT, and start a cookie session.

    The httpOnly access cookie is the browser session credential (immune to
    JS token theft); the readable CSRF cookie is the double-submit half
    (see app/api/csrf.py). The JSON token stays for API clients/tests.
    """
    client_ip = request.client.host if request.client else None
    token, user = await auth_service.authenticate_user(schema.email, schema.password, client_ip)
    settings = get_settings()
    max_age = settings.jwt_expiry_minutes * 60
    response.set_cookie(
        ACCESS_COOKIE,
        token,
        httponly=True,
        secure=settings.cookie_is_secure(),
        samesite="lax",
        path="/",
        max_age=max_age,
    )
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        httponly=False,
        secure=settings.cookie_is_secure(),
        samesite="lax",
        path="/",
        max_age=max_age,
    )
    return TokenResponse(access_token=token, user=user)


@router.get("/me", response_model=UserResponse, summary="Fetch current user profile")
async def me(current_user: Mapping[str, Any] = Depends(get_current_user)) -> UserResponse:
    """Fetch detail profile of the currently logged-in user."""
    return auth_service.serialize_user(current_user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke the current access token",
)
async def logout(
    request: Request,
    response: Response,
    token: str | None = Depends(oauth2_scheme),
) -> None:
    """
    Revoke the presented access token (SEC-H1) and end the cookie session.

    The token is added to the denylist until its ``exp`` claim passes, so a
    stolen token can no longer authenticate after a logout. Idempotent.
    Accepts Bearer or the httpOnly access cookie.
    """
    token = token or request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise AuthenticationError("Not authenticated", detail="Missing Authorization header")
    await auth_service.revoke_token(token)
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
