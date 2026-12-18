"""
CiteLatch API — health endpoints.

GET /api/v1/health
  Public health check: minimal status for load balancers, Docker healthchecks.
  Returns: status, timestamp, app, version.

GET /api/v1/health/detailed
  Authenticated detailed health: includes services, models, hardware, supported formats.
  Requires valid JWT. Used by frontend and admin tooling.
"""

from __future__ import annotations

import asyncio
import hmac
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import PlainTextResponse

from app.api.deps import get_current_service, get_current_user
from app.config import get_model_config
from app.config.settings import get_settings
from app.core.system.hardware import get_cached_hardware_profile
from app.core.system.memory import get_memory_usage_mb
from app.llm.model_registry import registry_status
from app.observability.metrics import render_prometheus
from app.persistence.mongodb import health_check as mongo_health_check
from app.persistence.qdrant import health_check as qdrant_health_check
from app.rag.verification.verifier import get_nli_metrics
from app.security.exceptions import AuthenticationError

router = APIRouter(tags=["health"])


async def _require_metrics_access(request: Request) -> None:
    """Allow anonymous /metrics in development; require token or JWT otherwise."""
    settings = get_settings()
    if settings.is_development():
        return

    metrics_token = (settings.metrics_token or "").strip()
    header_token = (request.headers.get("X-Metrics-Token") or "").strip()
    auth = (request.headers.get("Authorization") or "").strip()
    bearer = auth[7:].strip() if auth.startswith("Bearer ") else ""

    if metrics_token and (
        (header_token and hmac.compare_digest(header_token, metrics_token))
        or (bearer and hmac.compare_digest(bearer, metrics_token))
    ):
        return

    if bearer:
        # Full auth, not just signature decode: revocation denylist and
        # account-active checks must apply, or a revoked/deactivated user's
        # still-unexpired JWT (or any service token) reads prod /metrics.
        try:
            await get_current_user(token=bearer)
            return
        except AuthenticationError:
            pass
        try:
            await get_current_service(authorization=f"Bearer {bearer}")
            return
        except AuthenticationError:
            pass

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required for metrics outside development.",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.get(
    "/metrics",
    summary="Prometheus metrics exposition",
    response_class=PlainTextResponse,
    include_in_schema=False,
)
async def prometheus_metrics(
    _auth: None = Depends(_require_metrics_access),
) -> PlainTextResponse:
    """Prometheus exposition, dependency-free (public in dev; authenticated outside dev)."""
    return PlainTextResponse(render_prometheus(), media_type="text/plain; version=0.0.4")


@router.get("/health", summary="Public application health check")
async def health() -> dict:
    """
    Public health check — minimal response for load balancers and Docker healthchecks.

    Always returns 200 so monitoring tools can always receive a response.
    Inspect the `status` field to determine actual health.
    """
    mongo_ok, qdrant_ok = await asyncio.gather(mongo_health_check(), qdrant_health_check())
    settings = get_settings()

    services = {
        "mongodb": "ok" if mongo_ok else "degraded",
        "qdrant": "ok" if qdrant_ok else "degraded",
    }

    overall_status = "ok" if all(v == "ok" for v in services.values()) else "degraded"

    return {
        "status": overall_status,
        "timestamp": datetime.now(UTC).isoformat(),
        "app": settings.app_name,
        "version": settings.app_version,
    }


@router.get("/health/ready", summary="Readiness probe (503 when degraded)")
async def health_ready(response: Response) -> dict:
    """Readiness for Docker/K8s: 200 when all deps ok, 503 otherwise."""
    mongo_ok, qdrant_ok = await asyncio.gather(mongo_health_check(), qdrant_health_check())
    if not (mongo_ok and qdrant_ok):
        response.status_code = 503
        return {
            "status": "degraded",
            "timestamp": datetime.now(UTC).isoformat(),
            "services": {
                "mongodb": "ok" if mongo_ok else "degraded",
                "qdrant": "ok" if qdrant_ok else "degraded",
            },
        }
    return {
        "status": "ok",
        "timestamp": datetime.now(UTC).isoformat(),
        "services": {"mongodb": "ok", "qdrant": "ok"},
    }


@router.get("/health/detailed", summary="Authenticated detailed health check")
async def health_detailed(current_user=Depends(get_current_user)) -> dict:
    """
    Detailed health check — requires authentication.

    Returns full service status, active model configuration, hardware profile,
    and supported formats. For frontend status panel and admin tooling.
    """
    mongo_ok, qdrant_ok = await asyncio.gather(mongo_health_check(), qdrant_health_check())

    services = {
        "mongodb": "ok" if mongo_ok else "degraded",
        "qdrant": "ok" if qdrant_ok else "degraded",
    }

    overall_status = "ok" if all(v == "ok" for v in services.values()) else "degraded"

    cfg = get_model_config()
    settings = get_settings()

    return {
        "status": overall_status,
        "timestamp": datetime.now(UTC).isoformat(),
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "services": services,
        "models": registry_status(),
        "hardware": get_cached_hardware_profile(),
        "supported_formats": cfg.supported_formats,
        "rss_mb": get_memory_usage_mb(),
        "metrics": {"nli": get_nli_metrics()},
    }
