"""
Production engineering tests for metrics and budgets.

Covers: Prometheus /metrics exposition, token estimation, pre-request
budget enforcement, and metrics counters. No live services needed.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.main import app
from app.observability import metrics

client = TestClient(app)


@pytest.fixture(autouse=True)
def _reset_metrics():
    metrics.reset_for_tests()
    yield
    metrics.reset_for_tests()


def test_estimate_tokens_scales_with_length():
    assert metrics.estimate_tokens("") == 0
    assert metrics.estimate_tokens(None) == 0
    assert metrics.estimate_tokens("abcd") == 1
    assert metrics.estimate_tokens("a" * 400) == 100
    assert metrics.estimate_tokens("a" * 4000) > metrics.estimate_tokens("a" * 400)


def test_http_counters_and_render():
    metrics.record_http_request("GET", "/api/v1/health", 200, 12.5)
    metrics.record_http_request("GET", "/api/v1/health", 200, 7.5)
    out = metrics.render_prometheus()
    assert "trustrag_http_requests_total" in out
    assert 'method="GET"' in out
    assert "trustrag_http_request_duration_ms_count" in out
    snap = metrics.snapshot()
    assert snap["http_requests"][("GET", "/api/v1/health", "200")] == 2
    assert snap["http_duration_ms_count"][("GET", "/api/v1/health")] == 2


def test_path_normalization_bounds_cardinality():
    metrics.record_http_request("GET", "/api/v1/knowledge-bases/64ee39d09c6292376e191982", 200, 5.0)
    snap = metrics.snapshot()
    keys = list(snap["http_requests"].keys())
    assert len(keys) == 1
    assert keys[0][1] == "/api/v1/knowledge-bases/:id"


def test_analysis_and_claim_counters():
    metrics.record_analysis_created()
    metrics.record_analysis_created()
    metrics.record_analysis_completed("completed")
    metrics.record_verification_claims(2, 1, 3)
    metrics.record_recovery_attempt("query_rewrite")
    metrics.record_tokens_estimated(500)
    metrics.record_budget_rejection("max_input_tokens")
    out = metrics.render_prometheus()
    assert "trustrag_analyses_created_total 2" in out
    assert 'status="completed"' in out
    assert 'strategy="query_rewrite"' in out
    assert 'verdict="SUPPORTED"' in out
    assert "trustrag_tokens_estimated_total 500" in out
    assert 'reason="max_input_tokens"' in out


def test_metrics_endpoint_public_exposition():
    metrics.record_http_request("GET", "/api/v1/health", 200, 1.0)
    resp = client.get("/api/v1/metrics")
    assert resp.status_code == 200
    assert "trustrag_http_requests_total" in resp.text
    assert "text/plain" in resp.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_pre_request_budget_rejects_oversized_query():
    """create_analysis must 422 (InputValidationError) when query exceeds budget."""
    from app.security.exceptions import InputValidationError
    from app.services import analysis_service

    fake_kb = MagicMock()
    fake_kb.embedding_model = None

    with (
        patch.object(analysis_service, "get_kb", AsyncMock(return_value=fake_kb)),
        patch.object(
            analysis_service,
            "get_model_config",
            return_value=MagicMock(
                embedding_provider="huggingface",
                embedding_model="BAAI/bge-small-en-v1.5",
                embedding_dimensionality=384,
                llm_provider="llama_cpp",
                llm_model="x",
                max_input_tokens=10,  # legacy knob, no longer used by this check
                max_query_tokens=10,  # query-scoped budget forces rejection
                pre_request_budget_enforcement=True,
                as_snapshot=lambda: {},
            ),
        ),
    ):
        schema = MagicMock()
        schema.knowledge_base_id = str(ObjectId())
        schema.query = "x" * 400  # ~100 tokens > 10 budget
        schema.llm_provider = None
        schema.llm_model = None
        schema.embedding_provider = None
        schema.embedding_model = None
        schema.enable_web_search = False
        schema.web_search_provider = "both"
        with pytest.raises(InputValidationError, match="Query too large"):
            await analysis_service.create_analysis(schema, str(ObjectId()), MagicMock())
    snap = metrics.snapshot()
    assert snap["budget_rejections"].get("max_query_tokens", 0) >= 1


def test_pre_request_query_budget_is_not_vacuous():
    """Regression (audit B-4): the pre-request guard compared the query against
    `max_input_tokens` (100000) while pydantic caps the query at 2000 chars
    (~500 tokens), so it could never fire. Assert the configured query budget
    is genuinely reachable within the schema's own query limit."""
    from app.api.v1.schemas.analysis import AnalysisCreate
    from app.config import get_model_config
    from app.observability.metrics import estimate_tokens

    cfg = get_model_config()
    max_schema_chars = next(
        m.max_length
        for m in AnalysisCreate.model_fields["query"].metadata
        if hasattr(m, "max_length")
    )
    # A query at the schema limit must exceed the configured query budget,
    # otherwise the guard is unreachable dead code again.
    tokens_at_schema_limit = estimate_tokens("x" * max_schema_chars)
    assert cfg.max_query_tokens < tokens_at_schema_limit, (
        f"max_query_tokens={cfg.max_query_tokens} is unreachable given the "
        f"{max_schema_chars}-char schema cap (~{tokens_at_schema_limit} tokens); "
        "the pre-request guard would be dead code"
    )


@pytest.mark.asyncio
async def test_pre_request_budget_disabled_allows_large_query():
    """Kill-switch: enforcement off → oversized query proceeds to normal flow."""
    from app.services import analysis_service

    fake_kb = MagicMock()
    fake_kb.embedding_model = None
    fake_kb.name = "KB"

    mock_coll = MagicMock()
    mock_coll.insert_one = AsyncMock(
        return_value=MagicMock(inserted_id=ObjectId("64ee39d09c6292376e191983"))
    )

    with (
        patch.object(analysis_service, "get_kb", AsyncMock(return_value=fake_kb)),
        patch.object(
            analysis_service,
            "get_model_config",
            return_value=MagicMock(
                embedding_provider="huggingface",
                embedding_model="BAAI/bge-small-en-v1.5",
                embedding_dimensionality=384,
                llm_provider="gemini",  # skip local preflight
                llm_model="x",
                max_input_tokens=10,
                pre_request_budget_enforcement=False,
                as_snapshot=lambda: {},
            ),
        ),
        patch.object(analysis_service, "get_collection", return_value=mock_coll),
        patch.object(analysis_service, "add_trace_event", AsyncMock()),
        patch.object(analysis_service, "serialize_analysis", return_value=MagicMock()),
        # Cloud preflight probe (no network in unit tests) — mirrors the
        # probe_local_llm_server mock pattern in test_analyses.py.
        patch("app.llm.providers.cloud_probe.check_gemini_access", AsyncMock(return_value=None)),
    ):
        schema = MagicMock()
        schema.knowledge_base_id = str(ObjectId())
        schema.query = "x" * 400
        schema.llm_provider = None
        schema.llm_model = None
        schema.embedding_provider = None
        schema.embedding_model = None
        schema.enable_web_search = False
        schema.web_search_provider = "both"
        # Should NOT raise — enforcement disabled
        await analysis_service.create_analysis(schema, str(ObjectId()), MagicMock())


def test_logging_preserves_numeric_token_counters_and_redacts_secrets():
    from app.observability.logging import _scrub_sensitive

    event = {
        "input_tokens": 120,
        "output_tokens": 32,
        "access_token": "secret-jwt-value",
        "token": "raw-bearer",
    }
    cleaned = _scrub_sensitive(None, "info", event)
    assert cleaned["input_tokens"] == 120
    assert cleaned["output_tokens"] == 32
    assert cleaned["access_token"] == "[REDACTED]"
    assert cleaned["token"] == "[REDACTED]"


def test_tracing_middleware_records_route_not_unmatched():
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    snap = metrics.snapshot()
    assert ("GET", "/api/v1/health", "200") in snap["http_requests"]


def test_production_gates_docs_openapi_and_anonymous_metrics(monkeypatch):
    """I-11: Outside development, /docs, /openapi.json 404 and /metrics 401 anonymously."""
    from types import SimpleNamespace

    from app.main import create_app

    prod_settings = SimpleNamespace(
        app_name="CiteLatch",
        app_version="0.1.0",
        cors_origins_list=["http://localhost:5173"],
        rate_limit_per_minute=240,
        metrics_token="prom-secret-123",
        is_production=lambda: True,
        is_development=lambda: False,
    )
    monkeypatch.setattr("app.main.get_settings", lambda: prod_settings)
    monkeypatch.setattr("app.api.v1.health.get_settings", lambda: prod_settings)

    prod_app = create_app()
    prod_client = TestClient(prod_app)

    assert prod_client.get("/docs").status_code == 404
    assert prod_client.get("/openapi.json").status_code == 404
    assert prod_client.get("/api/v1/metrics").status_code == 401
    assert (
        prod_client.get("/api/v1/metrics", headers={"X-Metrics-Token": "wrong"}).status_code == 401
    )
    ok = prod_client.get("/api/v1/metrics", headers={"X-Metrics-Token": "prom-secret-123"})
    assert ok.status_code == 200
    assert "trustrag_http_requests_total" in ok.text
