"""
CiteLatch — Distributed Tracing and Request Telemetry.

Provides OpenTelemetry / LangSmith instrumentation setup and request lifecycle
tracing middleware for observability across all API and agent workloads.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

from fastapi import Request, Response

from app.observability.logging import get_logger
from app.observability.metrics import record_http_request

logger = get_logger(__name__)


def init_tracing() -> None:
    """
    Initialize OpenTelemetry / LangSmith tracing at application startup.
    In local offline mode, sets conservative defaults without throwing errors.
    """
    langsmith_api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
    langsmith_project = os.getenv("LANGCHAIN_PROJECT", "trustrag-api")

    # Offline by default (P1-14/C-5): tracing ships prompts/chunks/answers
    # off-box. Require explicit opt-in, not just a stray key in the env.
    if (
        langsmith_api_key
        and os.getenv("TRUSTRAG_TRACING", "").lower() in ("1", "true", "on")
        and os.getenv("LANGCHAIN_TRACING_V2", "").lower() == "true"
    ):
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_PROJECT"] = langsmith_project
        logger.info("LangSmith tracing enabled", project=langsmith_project)
    else:
        # Keep disabled in offline / local dev mode to prevent external network latency
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        logger.debug("Distributed tracing running in local offline mode")


async def tracing_middleware(request: Request, call_next: Callable[[Request], Any]) -> Response:
    """
    HTTP middleware to measure request duration, trace execution paths,
    and attach performance timing metrics to responses.
    """
    start_time = time.perf_counter()
    path = request.url.path
    method = request.method

    try:
        response: Response = await call_next(request)
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        response.headers["X-Response-Time"] = f"{duration_ms}ms"

        # Record route templates, never attacker-controlled raw 404 paths.
        # Sub-routers under api_router emit relative route.path (e.g. "/health"),
        # so re-attach the "/api/v1" prefix when matched under it.
        route_path = getattr(request.scope.get("route"), "path", None)
        if route_path:
            if path.startswith("/api/v1") and not route_path.startswith("/api/"):
                metric_path = f"/api/v1{route_path}"
            else:
                metric_path = route_path
        else:
            metric_path = "/unmatched"
        try:
            record_http_request(method, metric_path, response.status_code, duration_ms)
        except Exception:
            logger.debug("Failed to record HTTP request metric")

        # Log trace context for slower requests (> 500ms)
        if duration_ms > 500 and not path.endswith("/metrics"):
            logger.info(
                "Slow request trace recorded",
                method=method,
                path=path,
                duration_ms=duration_ms,
                status_code=response.status_code,
            )

        return response
    except Exception as exc:
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        logger.error(
            "Request failed during tracing",
            method=method,
            path=path,
            duration_ms=duration_ms,
            error=str(exc),
        )
        try:
            route_path = getattr(request.scope.get("route"), "path", None)
            if route_path:
                metric_path = (
                    f"/api/v1{route_path}"
                    if path.startswith("/api/v1") and not route_path.startswith("/api/")
                    else route_path
                )
            else:
                metric_path = "/unmatched"
            record_http_request(method, metric_path, 500, duration_ms)
        except Exception:  # noqa: S110
            pass
        raise exc
