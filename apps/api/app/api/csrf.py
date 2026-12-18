"""
CiteLatch — CSRF protection for cookie-authenticated browser sessions.

Cookie auth is ambient: the browser attaches the httpOnly access cookie to
any request, including cross-site forged ones. Bearer-authenticated
requests carry no ambient credential and are exempt (a cross-origin page
cannot set the Authorization header without a CORS preflight that already
fails). For cookie-authenticated state-changing requests we require the
double-submit pair: the non-HttpOnly ``trustrag_csrf`` cookie (readable by
our own JS) echoed back in the ``x-csrf-token`` header.

Login/register are exempt: there is no session to ride yet, and the
session cookie is set with explicit ``SameSite=Lax``, which browsers do
not attach to cross-site POST responses (login-CSRF window closed).
"""

from __future__ import annotations

import hmac

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse

from app.api.deps import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_EXEMPT_PATHS = {"/api/v1/auth/login", "/api/v1/auth/register"}

_CSRF_FAILED_BODY = {
    "error": {"code": "CSRF_FAILED", "message": "CSRF validation failed. Reload and retry."}
}


class CsrfMiddleware(BaseHTTPMiddleware):
    """Double-submit CSRF check for cookie-authenticated mutations."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method in _SAFE_METHODS or request.url.path in _EXEMPT_PATHS:
            return await call_next(request)
        if request.headers.get("authorization"):
            return await call_next(request)  # Bearer: no ambient credential to ride
        if ACCESS_COOKIE not in request.cookies:
            return await call_next(request)  # unauthenticated: downstream returns 401
        cookie_token = request.cookies.get(CSRF_COOKIE, "")
        header_token = request.headers.get(CSRF_HEADER, "")
        if not cookie_token or not hmac.compare_digest(header_token, cookie_token):
            return JSONResponse(status_code=403, content=_CSRF_FAILED_BODY)
        return await call_next(request)
