"""
Unit tests for the Health and Diagnostics API endpoints.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.config import get_model_config
from app.main import app

client = TestClient(app)


def test_health_endpoint_public_success():
    """Public /health returns minimal status for load balancers."""
    with (
        patch("app.api.v1.health.mongo_health_check", AsyncMock(return_value=True)),
        patch("app.api.v1.health.qdrant_health_check", return_value=True),
    ):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "ok"
        assert data["app"] == "CiteLatch"
        assert data["version"] == "0.1.0"
        # Public endpoint does NOT include environment, models, hardware, formats
        assert "environment" not in data
        assert "services" not in data
        assert "models" not in data
        assert "hardware" not in data


def test_health_endpoint_public_mongo_degraded():
    """Public /health shows degraded status when MongoDB is down."""
    with (
        patch("app.api.v1.health.mongo_health_check", AsyncMock(return_value=False)),
        patch("app.api.v1.health.qdrant_health_check", return_value=True),
    ):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "degraded"


def test_health_detailed_requires_auth():
    """Detailed /health/detailed requires authentication."""
    with (
        patch("app.api.v1.health.mongo_health_check", AsyncMock(return_value=True)),
        patch("app.api.v1.health.qdrant_health_check", return_value=True),
    ):
        # No auth header. Pinned to the exact code rather than `in (401, 403)`:
        # a loose tuple cannot distinguish "correctly unauthenticated" from
        # "rejected for the wrong reason", so an auth regression that returned
        # 403 FORBIDDEN (or a 500) would still have passed.
        response = client.get("/api/v1/health/detailed")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_health_detailed_reports_rss_and_metrics():
    """UL-8: authed detailed health carries current RSS + NLI metrics."""
    from app.api.deps import get_current_user

    app.dependency_overrides[get_current_user] = lambda: {"_id": "u1"}
    try:
        with (
            patch("app.api.v1.health.mongo_health_check", AsyncMock(return_value=True)),
            patch("app.api.v1.health.qdrant_health_check", return_value=True),
        ):
            response = client.get("/api/v1/health/detailed")
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data["rss_mb"], (int, float))
            assert data["rss_mb"] >= 0
            assert "batch_total_failures" in data["metrics"]["nli"]
    finally:
        app.dependency_overrides.clear()


def test_providers_endpoint_degrades_on_status_check_failure():
    """A crashing status check must degrade to a stub, never a 500.

    Otherwise the Playground renders an empty model list with no offline
    warning (the exact reported regression).
    """
    from app.api.deps import get_current_user

    app.dependency_overrides[get_current_user] = lambda: {"_id": "u1"}
    try:
        with (
            patch(
                "app.api.v1.models.check_ollama_status",
                AsyncMock(
                    return_value={
                        "connected": False,
                        "provider": "ollama",
                        "models": [],
                        "default_model": "",
                    }
                ),
            ),
            patch(
                "app.api.v1.models.check_llamacpp_status",
                AsyncMock(side_effect=RuntimeError("discovery exploded")),
            ),
        ):
            response = client.get("/api/v1/models/providers")
            assert response.status_code == 200
            data = response.json()
            assert data["providers"]["gemini"]["connected"] is None
            assert isinstance(data["providers"]["gemini"]["configured"], bool)
            assert isinstance(data["providers"]["gemini"]["adapter_installed"], bool)
            assert data["embedding"]["connected"] == data["embedding"]["weights_present"]
            llama = data["providers"]["llama_cpp"]
            assert llama["connected"] is False
            assert llama["models"] == []
            assert llama["default_model"] == ""
            assert "error" in llama
    finally:
        app.dependency_overrides.clear()


def test_no_fastapi_deprecation_warning_on_requests():
    """Regression: custom default_response_class (ORJSONResponse) warned per request.

    The app must serialize via FastAPI's native path — any
    FastAPIDeprecationWarning raised as an error fails this test.
    """
    import warnings

    from fastapi.exceptions import FastAPIDeprecationWarning

    with (
        patch("app.api.v1.health.mongo_health_check", AsyncMock(return_value=True)),
        patch("app.api.v1.health.qdrant_health_check", return_value=True),
        warnings.catch_warnings(),
    ):
        warnings.simplefilter("error", FastAPIDeprecationWarning)
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/json")


def test_gemini_check_requires_login_and_uses_server_default():
    from app.api.deps import get_current_user

    path = "/api/v1/models/gemini/check"
    assert client.post(path).status_code == 401
    app.dependency_overrides[get_current_user] = lambda: {"_id": "u1"}
    try:
        with (
            patch("app.api.v1.models.find_spec", return_value=True),
            patch("app.api.v1.models.check_gemini_access", AsyncMock()) as probe,
        ):
            response = client.post(path, json={"model": "arbitrary"})
            assert response.status_code == 200
            model = get_model_config().llm_model_for("gemini")
            probe.assert_awaited_once_with(model)
            assert response.json() == {"model": model, "status": "accessible"}
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("provider", "installed", "env_key"),
    [
        ("ollama", "granite4.2:3b", "OLLAMA_MODEL"),
        ("llama_cpp", "LiquidAI/LFM2.5-2.6B-GGUF:Q4_K_M", "LLAMACPP_MODEL"),
        ("llama_cpp", "second-state/SmolLM3-3B-GGUF:Q4_K_M", "LLAMACPP_MODEL"),
        ("llama_cpp", "ggml-org/SmolLM3-3B-GGUF:Q4_K_M", "LLAMACPP_MODEL"),
    ],
)
@pytest.mark.asyncio
async def test_discovery_and_default_analysis_use_the_same_installed_model(
    monkeypatch, provider, installed, env_key
):
    from app.api.v1.models import get_providers_endpoint
    from app.api.v1.schemas.analysis import AnalysisCreate
    from app.llm import local_llm

    monkeypatch.setenv("AI_PROVIDER", provider)
    monkeypatch.setenv(env_key, "")
    monkeypatch.delenv("LLAMA_CPP_MODEL", raising=False)
    fallback = get_model_config().llm_model_for(provider)
    models = [fallback]
    monkeypatch.setattr(local_llm, "get_discovered_llms", lambda p: models if p == provider else [])

    async def status(_check, _url, name):
        if name == provider:
            return {"connected": True, "models": models, "default_model": models[0]}
        return {"connected": False, "models": []}

    monkeypatch.setattr("app.api.v1.models._safe_provider_status", status)
    request = {"knowledge_base_id": "kb", "query": "return window"}
    assert AnalysisCreate(**request).llm_model == fallback
    models.append(installed)
    data = await get_providers_endpoint(_user={})
    assert data["active_model"] == data["providers"][provider]["default_model"] == installed
    assert AnalysisCreate(**request).llm_model == installed
    assert AnalysisCreate(**request, llm_model=fallback).llm_model == fallback
    models[:] = ["single-served-model"]
    assert AnalysisCreate(**request).llm_model == "single-served-model"
    models.append(fallback)
    monkeypatch.setenv(env_key, fallback)
    assert (await get_providers_endpoint(_user={}))["active_model"] == fallback


def test_operator_gemini_model_is_available_to_access_check(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-operator-selected")
    monkeypatch.setenv("LLM_MODEL", "generic-model")
    cfg = get_model_config()
    assert cfg.llm_model_for("gemini") == "gemini-operator-selected"
    assert "gemini-operator-selected" in cfg.supported_gemini_models
    assert "generic-model" not in cfg.supported_gemini_models


def test_mlx_uses_only_served_model_unless_configured(monkeypatch):
    cfg = get_model_config()
    monkeypatch.delenv("MLX_MODEL", raising=False)
    assert cfg.preferred_local_model("mlx", {"only-served"}) == "only-served"
    monkeypatch.setenv("MLX_MODEL", "pinned")
    assert cfg.preferred_local_model("mlx", {"only-served"}) == "pinned"
