"""
Unit tests for Analysis runs and execution trace routes.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import app
from app.rag.verification.verdict import DiagnosisType, ReliabilityStatus

client = TestClient(app)


@pytest.fixture
def mock_user_doc():
    return {
        "_id": ObjectId("64ee39d09c6292376e191981"),
        "email": "test@example.com",
        "hashed_password": "hashed-stuff",
        "full_name": "Test User",
        "is_active": True,
        "created_at": "2026-08-27T10:00:00Z",
    }


@pytest.fixture
def mock_kb_doc():
    return {
        "_id": ObjectId("64ee39d09c6292376e191982"),
        "name": "API Limits",
        "description": "API limit schedules",
        "user_id": ObjectId("64ee39d09c6292376e191981"),
        "created_at": "2026-08-27T10:00:00Z",
    }


@pytest.fixture
def mock_analysis_doc():
    return {
        "_id": ObjectId("64ee39d09c6292376e191983"),
        "user_id": ObjectId("64ee39d09c6292376e191981"),
        "knowledge_base_id": ObjectId("64ee39d09c6292376e191982"),
        "query": "Is there a 45 days policy?",
        "status": "pending",
        "answer": None,
        "reliability": {"score": None, "status": "PENDING"},
        "diagnosis": {"type": None, "failures": []},
        "created_at": "2026-08-27T10:00:00Z",
    }


@pytest.fixture(autouse=True)
def setup_dependency_override(mock_user_doc):
    # Override current user dependency to bypass JWT extraction and DB fetch
    app.dependency_overrides[get_current_user] = lambda: mock_user_doc
    yield
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("system", "machine", "expected_provider", "expected_model"),
    [
        ("Darwin", "arm64", "mlx", "mlx-community/Llama-3.2-3B-Instruct-4bit"),
        ("Windows", "AMD64", "llama_cpp", "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"),
        ("Linux", "x86_64", "llama_cpp", "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"),
    ],
)
@patch("app.services.analysis_service.run_analysis_pipeline", AsyncMock())
@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_create_analysis(
    mock_create_indexes,
    mock_connect,
    mock_kb_doc,
    monkeypatch,
    system,
    machine,
    expected_provider,
    expected_model,
):
    from app.api.v1.schemas.kb import KBResponse
    from app.config import model_config

    for name in (
        "AI_PROVIDER",
        "LLM_PROVIDER",
        "MLX_MODEL",
        "LLAMACPP_MODEL",
        "LLAMA_CPP_MODEL",
        "OLLAMA_MODEL",
    ):
        monkeypatch.setenv(name, "")
    monkeypatch.setattr(model_config.platform, "system", lambda: system)
    monkeypatch.setattr(model_config.platform, "machine", lambda: machine)
    monkeypatch.setattr(
        "app.llm.local_llm.get_discovered_llms",
        lambda provider: (
            frozenset({expected_model}) if provider == expected_provider else frozenset()
        ),
    )

    mock_kb = KBResponse(
        id=str(mock_kb_doc["_id"]),
        name=mock_kb_doc["name"],
        description=mock_kb_doc["description"],
        user_id=str(mock_kb_doc["user_id"]),
        created_at="2026-08-27T10:00:00Z",
    )
    with patch("app.services.analysis_service.get_kb", return_value=mock_kb):
        mock_collection = MagicMock()
        mock_collection.insert_one = AsyncMock(
            return_value=MagicMock(inserted_id=ObjectId("64ee39d09c6292376e191983"))
        )

        with (
            patch("app.services.analysis_service.get_collection", return_value=mock_collection),
            patch("app.services.analysis_service.add_trace_event", AsyncMock()) as mock_add_trace,
            # Local-LLM preflight probe (no inference server in CI)
            patch(
                "app.llm.local_llm.probe_local_llm_server",
                AsyncMock(return_value=None),
            ),
        ):
            payload = {
                "knowledge_base_id": "64ee39d09c6292376e191982",
                "query": "Is there a 45 days policy?",
            }
            response = client.post("/api/v1/analyses", json=payload)

            assert response.status_code == 201
            data = response.json()
            assert data["query"] == "Is there a 45 days policy?"
            assert data["status"] == "pending"
            assert data["reliability"]["status"] == "PENDING"
            assert data["llm_provider"] == expected_provider
            assert data["llm_model"] == expected_model
            saved = mock_collection.insert_one.call_args.args[0]
            assert saved["config_snapshot"]["llm_provider"] == expected_provider
            assert saved["config_snapshot"]["llm_model"] == expected_model
            call_kwargs = mock_add_trace.call_args.kwargs
            assert call_kwargs["analysis_id_str"] == "64ee39d09c6292376e191983"
            assert call_kwargs["event"] == "analysis.started"
            assert call_kwargs["data"]["message"] == "Analysis run initiated"


@patch("app.services.analysis_service.run_analysis_pipeline", AsyncMock())
@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_create_analysis_snapshot_records_the_requested_engine(
    mock_create_indexes, mock_connect, mock_kb_doc, monkeypatch
):
    """config_snapshot must name the engine that will actually run.

    The dossier used to store cfg.as_snapshot() unchanged, so a Playground run
    on gemini was recorded as ollama/gemma3:1b — false provenance.
    """
    import app.llm.local_llm as _llm_mod
    from app.api.v1.schemas.kb import KBResponse

    monkeypatch.setattr(
        _llm_mod,
        "get_discovered_llms",
        lambda provider: (
            frozenset(["gemma3:1b", "granite4.2:3b-q4_K_M"])
            if provider == "ollama"
            else frozenset()
        ),
    )
    mock_kb = KBResponse(
        id=str(mock_kb_doc["_id"]),
        name=mock_kb_doc["name"],
        description=mock_kb_doc["description"],
        user_id=str(mock_kb_doc["user_id"]),
        created_at="2026-08-27T10:00:00Z",
    )
    mock_collection = MagicMock()
    mock_collection.insert_one = AsyncMock(
        return_value=MagicMock(inserted_id=ObjectId("64ee39d09c6292376e191983"))
    )
    with (
        patch("app.services.analysis_service.get_kb", return_value=mock_kb),
        patch("app.services.analysis_service.get_collection", return_value=mock_collection),
        patch("app.services.analysis_service.add_trace_event", AsyncMock()),
        patch("app.llm.local_llm.probe_local_llm_server", AsyncMock()),
    ):
        response = client.post(
            "/api/v1/analyses",
            json={
                "knowledge_base_id": "64ee39d09c6292376e191982",
                "query": "Is there a 45 days policy?",
                "llm_provider": "ollama",
                "llm_model": "granite4.2:3b-q4_K_M",
            },
        )

    assert response.status_code == 201
    saved = mock_collection.insert_one.call_args.args[0]
    snap = saved["config_snapshot"]
    assert snap["llm_provider"] == "ollama"
    assert snap["llm_model"] == "granite4.2:3b-q4_K_M"
    assert snap["llm_model"] == saved["llm_model"]


def test_create_analysis_ignores_legacy_embedding_overrides(monkeypatch):
    """Legacy per-request embedding fields are ignored (single models.yaml engine)."""
    import app.llm.local_llm as _llm_mod
    from app.api.v1.schemas.analysis import AnalysisCreate

    monkeypatch.setattr(
        _llm_mod,
        "get_discovered_llms",
        lambda provider: frozenset(
            ["granite4.2:3b-q4_K_M", "gemma3:1b"]
            if provider == "ollama"
            else [
                "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M",
                "occ-ai/OCC-RAG-1.7B-GGUF:Q4_K_M",
                "ibm-granite/granite-4.2-3b-GGUF:Q4_K_M",
            ]
        ),
    )

    schema = AnalysisCreate(
        knowledge_base_id="64ee39d09c6292376e191982",
        query="Is there a 45 days policy?",
        llm_provider="ollama",
        llm_model="gemma3:1b",
    )
    # Legacy fields are not part of the schema: extra='ignore' drops them.
    assert not hasattr(schema, "embedding_provider")
    assert not hasattr(schema, "embedding_model")

    payload_schema = AnalysisCreate(
        **{
            "knowledge_base_id": "64ee39d09c6292376e191982",
            "query": "Is there a 45 days policy?",
            "llm_provider": "ollama",
            "llm_model": "gemma3:1b",
            "embedding_provider": "google_genai",
            "embedding_model": "models/gemini-embedding-001",
        }
    )
    assert payload_schema == schema


@patch("app.services.analysis_service.run_analysis_pipeline", AsyncMock())
@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_create_analysis_fails_fast_when_local_llm_down(
    mock_create_indexes, mock_connect, mock_kb_doc, monkeypatch
):
    """Stopped ollama/llama-server → synchronous 503 alert, not a silent burn."""
    import app.llm.local_llm as _llm_mod
    from app.api.v1.schemas.kb import KBResponse
    from app.security.exceptions import LLMUnavailableError

    monkeypatch.setattr(
        _llm_mod,
        "get_discovered_llms",
        lambda provider: frozenset(
            ["LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M", "ibm-granite/granite-4.2-3b-GGUF:Q4_K_M"]
            if provider == "llama_cpp"
            else frozenset()
        ),
    )

    mock_kb = KBResponse(
        id=str(mock_kb_doc["_id"]),
        name=mock_kb_doc["name"],
        description=mock_kb_doc["description"],
        user_id=str(mock_kb_doc["user_id"]),
        created_at="2026-08-27T10:00:00Z",
    )
    with (
        patch("app.services.analysis_service.get_kb", return_value=mock_kb),
        patch(
            "app.llm.local_llm.probe_local_llm_server",
            AsyncMock(
                side_effect=LLMUnavailableError(
                    "Local LLM server 'llama_cpp' is not reachable at "
                    "http://127.0.0.1:8080/v1. Start it with "
                    "'./scripts/servers/start_local_llm.sh' (llama-server on :8080)."
                )
            ),
        ),
    ):
        payload = {
            "knowledge_base_id": "64ee39d09c6292376e191982",
            "query": "Is there a 45 days policy?",
            "llm_provider": "llama_cpp",
        }
        response = client.post("/api/v1/analyses", json=payload)
        assert response.status_code == 503
        body = response.json()
        assert body["error"]["code"] == "LLM_UNAVAILABLE"
        assert "start_local_llm.sh" in body["error"]["message"]


@patch("app.services.analysis_service.run_analysis_pipeline", AsyncMock())
@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_create_analysis_rejects_embedding_mismatch(
    mock_create_indexes, mock_connect, mock_kb_doc, mock_user_doc, monkeypatch
):
    """A KB pinned to one embedding space must reject analyses after a model change."""
    import app.llm.local_llm as _llm_mod
    from app.api.v1.schemas.kb import KBResponse

    monkeypatch.setattr(
        _llm_mod,
        "get_discovered_llms",
        lambda provider: frozenset(
            ["granite4.2:3b-q4_K_M", "gemma3:1b"]
            if provider == "ollama"
            else [
                "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M",
                "occ-ai/OCC-RAG-1.7B-GGUF:Q4_K_M",
                "ibm-granite/granite-4.2-3b-GGUF:Q4_K_M",
            ]
        ),
    )

    app.dependency_overrides[get_current_user] = lambda: mock_user_doc

    mock_kb = KBResponse(
        id=str(mock_kb_doc["_id"]),
        name=mock_kb_doc["name"],
        description=mock_kb_doc["description"],
        user_id=str(mock_kb_doc["user_id"]),
        created_at="2026-08-27T10:00:00Z",
        embedding_model="BAAI/bge-small-en-v1.5",
        embedding_dim=384,
    )
    mock_collection = MagicMock()
    mock_collection.insert_one = AsyncMock(
        return_value=MagicMock(inserted_id=ObjectId("64ee39d09c6292376e191983"))
    )
    with (
        patch("app.services.analysis_service.get_kb", return_value=mock_kb),
        patch("app.services.analysis_service.get_collection", return_value=mock_collection),
        patch("app.services.analysis_service.add_trace_event", AsyncMock()),
        patch("app.llm.local_llm.probe_local_llm_server", AsyncMock(return_value=None)),
    ):
        payload = {
            "knowledge_base_id": "64ee39d09c6292376e191982",
            "query": "Is there a 45 days policy?",
        }
        payload.update(llm_provider="ollama", llm_model="gemma3:1b")
        # Simulate a post-deploy models.yaml model change: server now serves
        # MiniLM while the KB is pinned to BGE → guard must 422.
        from app.config.model_config import ModelConfig, clear_model_config_cache

        monkeypatch.setattr(
            ModelConfig,
            "embedding_model",
            property(lambda self: "sentence-transformers/all-MiniLM-L6-v2"),
        )
        # Clear cache so get_model_config() returns a fresh instance with the patched property
        clear_model_config_cache()
        response = client.post("/api/v1/analyses", json=payload)

        assert response.status_code == 422
        resp = response.json()
        if "error" in resp:
            assert "Embedding mismatch" in str(resp["error"].get("message", ""))
        elif isinstance(resp.get("detail"), list):
            assert any("Embedding mismatch" in str(d.get("msg", "")) for d in resp["detail"])
        else:
            assert "Embedding mismatch" in str(resp.get("detail", resp.get("message", "")))
    app.dependency_overrides.clear()


def _ticket_collection():
    """Dict-backed fake for the Mongo stream_tickets collection."""
    store = {}
    coll = MagicMock()

    async def _insert(doc):
        store[doc["_id"]] = doc
        return MagicMock()

    async def _consume(query):
        return store.pop(query.get("_id"), None)

    coll.insert_one = AsyncMock(side_effect=_insert)
    coll.find_one_and_delete = AsyncMock(side_effect=_consume)
    return coll


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_stream_trace_endpoint(mock_create_indexes, mock_connect):
    # Mock sse_event_generator
    async def mock_generator(analysis_id, user_id_str):
        yield {"event": "retrieval.started", "timestamp": "2026-08-27T10:00:00Z", "data": {}}
        yield {"event": "analysis.completed", "timestamp": "2026-08-27T10:00:05Z", "data": {}}

    # Mint a short-lived stream ticket (JWT is never passed in the URL).
    # Same fake store must span mint + consume (separate HTTP requests).
    # Ownership is verified via analysis_service.get_analysis before issuance.
    fake_tickets = _ticket_collection()
    with (
        patch("app.api.v1.analyses.get_collection", return_value=fake_tickets),
        patch(
            "app.services.analysis_service.get_analysis",
            AsyncMock(return_value={"id": "64ee39d09c6292376e191983"}),
        ),
    ):
        ticket_response = client.post("/api/v1/analyses/64ee39d09c6292376e191983/stream-ticket")
        assert ticket_response.status_code == 201
        ticket = ticket_response.json()["ticket"]

        with patch("app.services.analysis_service.sse_event_generator", side_effect=mock_generator):
            response = client.get(
                f"/api/v1/analyses/64ee39d09c6292376e191983/stream?ticket={ticket}"
            )
            assert response.status_code == 200
            assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
            lines = response.content.decode("utf-8").split("\n\n")
            assert len(lines) >= 2
            assert "retrieval.started" in lines[0]
            assert "analysis.completed" in lines[1]


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_stream_trace_rejects_invalid_and_reused_ticket(mock_create_indexes, mock_connect):
    analysis_id = "64ee39d09c6292376e191983"
    fake_tickets = _ticket_collection()

    with (
        patch("app.api.v1.analyses.get_collection", return_value=fake_tickets),
        patch(
            "app.services.analysis_service.get_analysis",
            AsyncMock(return_value={"id": analysis_id}),
        ),
    ):
        # No ticket at all → 401
        assert client.get(f"/api/v1/analyses/{analysis_id}/stream").status_code in (401, 422)

        # Bogus ticket → 401
        assert client.get(f"/api/v1/analyses/{analysis_id}/stream?ticket=bogus").status_code == 401

        # Raw JWT in query string is no longer accepted (ticket is now required)
        assert client.get(f"/api/v1/analyses/{analysis_id}/stream?token=any-jwt").status_code in (
            401,
            422,
        )

        # Valid ticket for a different analysis → 401
        ticket = client.post(f"/api/v1/analyses/{analysis_id}/stream-ticket").json()["ticket"]
        assert (
            client.get(
                f"/api/v1/analyses/64ee39d09c6292376e199999/stream?ticket={ticket}"
            ).status_code
            == 401
        )

        # Valid ticket is single-use: first use succeeds, replay fails
        async def mock_generator(aid, uid):
            yield {"event": "analysis.completed", "timestamp": "2026-08-27T10:00:05Z", "data": {}}

        ticket = client.post(f"/api/v1/analyses/{analysis_id}/stream-ticket").json()["ticket"]
        stream_url = f"/api/v1/analyses/{analysis_id}/stream?ticket={ticket}"
        with patch("app.services.analysis_service.sse_event_generator", side_effect=mock_generator):
            assert client.get(stream_url).status_code == 200
            assert client.get(stream_url).status_code == 401


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_stream_ticket_requires_ownership(mock_create_indexes, mock_connect):
    """Ticket issuance for a foreign/missing analysis must not succeed (IDOR guard)."""
    from app.security.exceptions import NotFoundError

    fake_tickets = _ticket_collection()
    with (
        patch("app.api.v1.analyses.get_collection", return_value=fake_tickets),
        patch(
            "app.services.analysis_service.get_analysis",
            AsyncMock(side_effect=NotFoundError("Analysis not found")),
        ),
    ):
        resp = client.post("/api/v1/analyses/64ee39d09c6292376e199999/stream-ticket")
        assert resp.status_code == 404


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_export_analysis_endpoint_jsonld(mock_create_indexes, mock_connect, mock_analysis_doc):
    mock_coll = MagicMock()
    mock_coll.find_one = AsyncMock(return_value=mock_analysis_doc)

    with (
        patch("app.services.analysis_service.get_collection", return_value=mock_coll),
        patch("app.services.analysis_service.get_analysis_claims", AsyncMock(return_value=[])),
        patch("app.services.analysis_service.get_analysis_evidence", AsyncMock(return_value=[])),
    ):
        url = "/api/v1/analyses/64ee39d09c6292376e191983/export?format=jsonld"
        response = client.get(url)
        assert response.status_code == 200
        data = response.json()
        assert data["@type"] == "Report"
        assert "@context" in data
        assert data["name"] == "CiteLatch Verification Audit — 64ee39d09c6292376e191983"


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_list_analyses_with_pagination(mock_create_indexes, mock_connect, mock_analysis_doc):
    mock_coll = MagicMock()

    # Mock cursor with skip and limit
    mock_cursor = MagicMock()
    mock_cursor.sort.return_value = mock_cursor
    mock_cursor.skip.return_value = mock_cursor
    mock_cursor.limit.return_value = mock_cursor

    async def mock_aiter():
        yield mock_analysis_doc

    mock_cursor.__aiter__ = lambda self: mock_aiter()
    mock_coll.find.return_value = mock_cursor

    with patch("app.services.analysis_service.get_collection", return_value=mock_coll):
        response = client.get("/api/v1/analyses?limit=10&skip=5")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == "64ee39d09c6292376e191983"
        mock_cursor.skip.assert_called_once_with(5)
        mock_cursor.limit.assert_called_once_with(10)


@patch("app.persistence.mongodb.connect_db")
@patch("app.persistence.mongodb.create_indexes")
def test_create_analysis_guides_new_user_without_models(
    mock_create_indexes, mock_connect, monkeypatch
):
    """Empty discovery → 422 with install instructions, not a bare rejection."""
    import app.llm.local_llm as _llm_mod

    monkeypatch.setattr(_llm_mod, "get_discovered_llms", lambda provider: frozenset())
    payload = {
        "knowledge_base_id": "64ee39d09c6292376e191982",
        "query": "Is there a 45 days policy?",
        "llm_provider": "llama_cpp",
    }
    response = client.post("/api/v1/analyses", json=payload)
    assert response.status_code == 422
    assert "No llama_cpp models discovered" in response.text


async def test_finalize_strips_segment_markers_from_stored_answer(monkeypatch):
    """Stored answer must be normal prose — no [Segment N] markers leak to users.

    Regression: markers are load-bearing during verification (claim->evidence
    linking) so they are stripped ONLY at finalize, after verification ran.
    """
    from app.services import analysis_service as svc

    raw_answer = (
        "### Contents of the Knowledge Base\n"
        "The knowledge base holds domain knowledge [Segment 2].\n"
        "* **Concept hierarchies:** organize attributes [Segment 6]."
    )

    async def _fake_flow(**_kwargs):
        return {
            "answer": raw_answer,
            "claims": [{"state": "SUPPORTED"}],
            "diagnosis_type": None,
            "diagnosis_failures": [],
            "reliability_score": 0.9,
        }

    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _fake_flow)
    coll = MagicMock()
    coll.update_one = AsyncMock()

    class _Sem:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

    def _get_sem():
        return _Sem()

    monkeypatch.setattr(svc, "get_collection", lambda _name: coll, raising=False)
    # P1-2: pipeline semaphore removed; per-call LLM permit is the only gate.
    monkeypatch.setattr(svc, "add_trace_event", AsyncMock(return_value=None), raising=False)
    monkeypatch.setattr(
        svc,
        "verdict_from_state",
        lambda _state, _thresholds: SimpleNamespace(
            reliability_status=ReliabilityStatus.TRUSTED,
            reliability_score=0.9,
            diagnosis_type=DiagnosisType.NONE,
            diagnosis_failures=[],
        ),
    )
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed",
        lambda *_a, **_k: None,
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is in the knowledge base?",
    )

    set_arg = coll.update_one.call_args_list[-1].args[1]["$set"]
    assert set_arg["status"] == "completed"
    assert "[Segment" not in set_arg["answer"]
    assert "holds domain knowledge." in set_arg["answer"]
    assert "### Contents of the Knowledge Base" in set_arg["answer"]
    # Audit form must keep the provenance refs the baseline eval scores on,
    # otherwise citation_correctness silently reports nothing.
    assert "[Segment 2]" in set_arg["answer_cited"]
    assert "[Segment 6]" in set_arg["answer_cited"]


# ─── GROUNDING GATE (audit G-1) ───────────────────────────────────────────────
# The verdict engine decides how much of a generated answer the evidence
# supports. Before the gate, only ABSTAINED was filtered, so FAILED/UNCERTAIN
# answers were stored verbatim with status "completed" — the pipeline detected
# the ungrounded content and then showed it to the user anyway.

_HALLUCINATED_ANSWER = (
    "### Retention Policy\n"
    "Records are retained for 90 days [Segment 1]. "
    "Enterprise plans include unlimited seats [Segment 2]."
)


@pytest.mark.parametrize(
    ("reliability_status", "score"),
    [
        (ReliabilityStatus.FAILED, 0.20),
        (ReliabilityStatus.UNCERTAIN, 0.62),
    ],
)
async def test_finalize_withholds_unverified_answer_from_user(
    monkeypatch, reliability_status, score
):
    """FAILED and UNCERTAIN must never surface the model's own prose."""
    from app.services import analysis_service as svc

    async def _fake_flow(**_kwargs):
        return {
            "answer": _HALLUCINATED_ANSWER,
            "claims": [{"state": "CONTRADICTED"}, {"state": "NEUTRAL"}],
            "diagnosis_type": "LOW_COVERAGE",
            "diagnosis_failures": ["Only 1/2 claims supported by evidence"],
            "reliability_score": score,
        }

    coll = MagicMock()
    coll.update_one = AsyncMock()

    class _Sem:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

    def _get_sem():
        return _Sem()

    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _fake_flow)
    monkeypatch.setattr(svc, "get_collection", lambda _name: coll, raising=False)
    # P1-2: pipeline semaphore removed; per-call LLM permit is the only gate.
    monkeypatch.setattr(svc, "add_trace_event", AsyncMock(return_value=None), raising=False)
    monkeypatch.setattr(
        svc,
        "verdict_from_state",
        lambda _state, _thresholds: SimpleNamespace(
            reliability_status=reliability_status,
            reliability_score=score,
            diagnosis_type=DiagnosisType.LOW_COVERAGE,
            diagnosis_failures=["Only 1/2 claims supported by evidence"],
        ),
    )
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed",
        lambda *_a, **_k: None,
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is the retention policy?",
    )

    set_arg = coll.update_one.call_args_list[-1].args[1]["$set"]
    # The ungrounded specifics must not be present in any user-visible field.
    assert "90 days" not in set_arg["answer"]
    assert "unlimited seats" not in set_arg["answer"]
    assert set_arg["answer"] == svc._UNVERIFIED_ANSWER
    # It is an abstention, not a completed synthesis.
    assert set_arg["status"] == "abstained"
    _, event, payload = svc.add_trace_event.await_args.args
    assert event == "analysis.abstained"
    assert payload["message"] == "No answer was released"
    # Score and diagnosis survive so the UI can still explain what happened.
    assert set_arg["reliability"]["status"] == reliability_status.value
    assert set_arg["reliability"]["score"] == score


async def test_finalize_keeps_trusted_answer(monkeypatch):
    """The gate must not swallow genuinely supported answers."""
    from app.services import analysis_service as svc

    async def _fake_flow(**_kwargs):
        return {
            "answer": "Records are retained for 30 days [Segment 1].",
            "claims": [{"state": "SUPPORTED"}],
            "diagnosis_type": None,
            "diagnosis_failures": [],
            "reliability_score": 0.95,
        }

    coll = MagicMock()
    coll.update_one = AsyncMock()

    class _Sem:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

    def _get_sem():
        return _Sem()

    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _fake_flow)
    monkeypatch.setattr(svc, "get_collection", lambda _name: coll, raising=False)
    # P1-2: pipeline semaphore removed; per-call LLM permit is the only gate.
    monkeypatch.setattr(svc, "add_trace_event", AsyncMock(return_value=None), raising=False)
    monkeypatch.setattr(
        svc,
        "verdict_from_state",
        lambda _state, _thresholds: SimpleNamespace(
            reliability_status=ReliabilityStatus.TRUSTED,
            reliability_score=0.95,
            diagnosis_type=DiagnosisType.NONE,
            diagnosis_failures=[],
        ),
    )
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed",
        lambda *_a, **_k: None,
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is the retention policy?",
    )

    set_arg = coll.update_one.call_args_list[-1].args[1]["$set"]
    assert set_arg["status"] == "completed"
    assert "30 days" in set_arg["answer"]
    assert "[Segment" not in set_arg["answer"]
    assert "[Segment 1]" in set_arg["answer_cited"]


@pytest.mark.parametrize(
    ("failure", "provider", "model", "expected"),
    [
        (
            "connection refused: internal topology detail",
            "llama_cpp",
            "test.gguf",
            "Inference server connection error. Ensure llama_cpp server is running and accessible.",
        ),
        (
            "model not found: internal registry detail",
            "ollama",
            "missing-model",
            (
                "Model 'missing-model' not found on ollama server. "
                "Please ensure the model is pulled or loaded."
            ),
        ),
        (
            "request timed out after internal retry detail",
            "mlx",
            "test-model",
            (
                "Inference timed out. The local model may still be loading "
                "or system is under heavy load."
            ),
        ),
        (
            "credential=secret-internal-detail",
            None,
            None,
            "Pipeline execution error (RuntimeError). Check server logs.",
        ),
    ],
)
async def test_pipeline_failure_persists_safe_message(
    monkeypatch, failure, provider, model, expected
):
    """Pipeline failures expose a stable operator-safe message, never exception text."""
    from app.services import analysis_service as svc

    async def _failing_flow(**_kwargs):
        raise RuntimeError(failure)

    coll = MagicMock()
    coll.update_one = AsyncMock()
    trace = AsyncMock()
    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _failing_flow)
    monkeypatch.setattr(svc, "get_collection", lambda _name: coll)
    monkeypatch.setattr(svc, "add_trace_event", trace)
    monkeypatch.setattr(svc.memory_mod, "trim_memory", lambda: None)
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed", lambda *_a, **_k: None
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is the retention policy?",
        llm_provider=provider,
        llm_model=model,
    )

    set_arg = coll.update_one.call_args_list[-1].args[1]["$set"]
    assert set_arg["status"] == "failed"
    assert set_arg["error_message"] == expected
    assert failure not in set_arg["error_message"]
    assert trace.await_args_list[-1].args[1] == "analysis.failed"
    assert trace.await_args_list[-1].args[2]["message"] == expected


async def test_finalize_abstained_replaces_bare_token(monkeypatch):
    """A bare abstention token is never persisted as user-facing prose."""
    from app.services import analysis_service as svc

    async def _fake_flow(**_kwargs):
        return {
            "answer": "ABSTAIN",
            "claims": [],
            "diagnosis_type": "LOW_COVERAGE",
            "diagnosis_failures": ["Insufficient evidence"],
            "reliability_score": 0.2,
        }

    coll = MagicMock()
    coll.update_one = AsyncMock()
    trace = AsyncMock()
    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _fake_flow)
    monkeypatch.setattr(svc, "get_collection", lambda _name: coll)
    monkeypatch.setattr(svc, "add_trace_event", trace)
    monkeypatch.setattr(svc, "memory_mod", SimpleNamespace(trim_memory=lambda: None))
    monkeypatch.setattr(
        svc,
        "verdict_from_state",
        lambda _state, _thresholds: SimpleNamespace(
            reliability_status=ReliabilityStatus.ABSTAINED,
            reliability_score=0.2,
            diagnosis_type=DiagnosisType.LOW_COVERAGE,
            diagnosis_failures=["Insufficient evidence"],
        ),
    )
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed", lambda *_a, **_k: None
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is the retention policy?",
    )

    set_arg = coll.update_one.call_args_list[-1].args[1]["$set"]
    assert set_arg["status"] == "abstained"
    assert set_arg["answer"] == svc._UNVERIFIED_ANSWER
    assert set_arg["reliability"] == {"score": 0.2, "status": "ABSTAINED"}
    assert trace.await_args_list[-1].args[1] == "analysis.abstained"
    assert trace.await_args_list[-1].args[2] == {
        "message": "Agent reasoning resulted in abstention"
    }


async def test_finalize_retrieval_outage_marks_analysis_failed(monkeypatch):
    """A retrieval outage is distinct from an evidence-based abstention."""
    from app.services import analysis_service as svc

    async def _fake_flow(**_kwargs):
        return {
            "answer": "",
            "diagnosis_type": "RETRIEVAL_OUTAGE",
            "diagnosis_failures": ["Qdrant connection unavailable"],
        }

    coll = MagicMock()
    coll.update_one = AsyncMock()
    trace = AsyncMock()
    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _fake_flow)
    monkeypatch.setattr(svc, "get_collection", lambda _name: coll)
    monkeypatch.setattr(svc, "add_trace_event", trace)
    monkeypatch.setattr(svc, "memory_mod", SimpleNamespace(trim_memory=lambda: None))
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed", lambda *_a, **_k: None
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is the retention policy?",
    )

    set_arg = coll.update_one.call_args_list[-1].args[1]["$set"]
    assert set_arg["status"] == "failed"
    assert set_arg["answer"] == (
        "The knowledge base search service is temporarily unavailable, "
        "so I could not search for evidence. Please wait a few minutes "
        "and try again — this is not a finding of 'no evidence'."
    )
    assert set_arg["error_message"] == "Qdrant connection unavailable"
    assert set_arg["reliability"] == {"score": 0.0, "status": "FAILED"}
    assert set_arg["diagnosis"] == {
        "type": "RETRIEVAL_OUTAGE",
        "failures": ["Qdrant connection unavailable"],
    }
    assert trace.await_args_list[-1].args[1] == "analysis.outage"
    assert trace.await_args_list[-1].args[2] == {"message": "Qdrant connection unavailable"}


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["llama_cpp", "mlx"])
async def test_create_analysis_queues_task_even_if_started_trace_fails(
    mock_kb_doc, monkeypatch, provider
):
    """Background task must still be scheduled if best-effort analysis.started trace fails."""
    from fastapi import BackgroundTasks

    from app.api.v1.schemas.analysis import AnalysisCreate
    from app.api.v1.schemas.kb import KBResponse
    from app.services import analysis_service as svc

    kb_id = str(mock_kb_doc["_id"])
    user_id = str(mock_kb_doc["user_id"])
    inserted_id = ObjectId()

    analyses_coll = MagicMock()
    analyses_coll.insert_one = AsyncMock(return_value=MagicMock(inserted_id=inserted_id))

    monkeypatch.setattr(svc, "get_collection", lambda _name: analyses_coll)
    monkeypatch.setattr(
        svc,
        "get_kb",
        AsyncMock(
            return_value=KBResponse(
                id=kb_id,
                user_id=user_id,
                name="Test KB",
                description="",
                embedding_model="BAAI/bge-small-en-v1.5",
                document_count=1,
                created_at=mock_kb_doc["created_at"],
            )
        ),
    )
    monkeypatch.setattr(svc, "add_trace_event", AsyncMock(side_effect=RuntimeError("trace down")))
    monkeypatch.setenv("LLM_PROVIDER", provider)
    cfg = svc.get_model_config()
    monkeypatch.setattr(
        "app.llm.local_llm.get_discovered_llms",
        lambda provider: [cfg.llm_model_for(provider)],
    )
    monkeypatch.setattr(
        "app.llm.local_llm.probe_local_llm_server",
        AsyncMock(return_value=None),
    )

    bg = BackgroundTasks()
    res = await svc.create_analysis(
        AnalysisCreate(knowledge_base_id=kb_id, query="What is the retention window?"),
        user_id,
        bg,
    )

    assert res.id == str(inserted_id)
    assert res.status == "pending"
    assert res.llm_provider == provider
    assert len(bg.tasks) == 1
    assert bg.tasks[0].func is svc.run_analysis_pipeline


@pytest.mark.asyncio
@pytest.mark.parametrize("override", [None, "same", "missing"])
async def test_create_analysis_decouples_tiny_generator_and_records_runtime_verifier(
    mock_kb_doc, monkeypatch, override
):
    """Tiny <=2.6B local generator decouples verification onto stronger local verifier."""
    from fastapi import BackgroundTasks

    from app.api.v1.schemas.analysis import AnalysisCreate
    from app.api.v1.schemas.kb import KBResponse
    from app.security.exceptions import InputValidationError
    from app.services import analysis_service as svc

    generator = "mlx-community/Llama-3.2-1B-Instruct-4bit"
    verifier = {
        None: "mlx-community/Llama-3.2-3B-Instruct-4bit",
        "same": generator,
        "missing": "absent",
    }[override]
    if override:
        monkeypatch.setenv("MLX_VERIFICATION_MODEL", verifier)
    else:
        monkeypatch.delenv("MLX_VERIFICATION_MODEL", raising=False)

    kb_id = str(mock_kb_doc["_id"])
    user_id = str(mock_kb_doc["user_id"])
    inserted_id = ObjectId()
    saved_docs: list[dict] = []

    async def _insert(doc):
        saved_docs.append(doc)
        return MagicMock(inserted_id=inserted_id)

    analyses_coll = MagicMock()
    analyses_coll.insert_one = AsyncMock(side_effect=_insert)

    monkeypatch.setattr(svc, "get_collection", lambda _name: analyses_coll)
    monkeypatch.setattr(
        svc,
        "get_kb",
        AsyncMock(
            return_value=KBResponse(
                id=kb_id,
                user_id=user_id,
                name="Test KB",
                description="",
                embedding_model="BAAI/bge-small-en-v1.5",
                document_count=1,
                created_at=mock_kb_doc["created_at"],
            )
        ),
    )
    monkeypatch.setattr(svc, "add_trace_event", AsyncMock())
    monkeypatch.setattr(
        "app.config.get_model_config",
        lambda: MagicMock(
            max_input_tokens=8192,
            llm_provider="mlx",
            llm_model="mlx-community/Llama-3.2-3B-Instruct-4bit",
            llm_model_for=lambda _p: "mlx-community/Llama-3.2-3B-Instruct-4bit",
            verification_provider="mlx",
            verification_model_for=lambda _p: verifier,
            verification_enabled=True,
            deep_reasoning_mode=False,
            deep_reasoning_model="qwen3:1.7b",
            embedding_model="BAAI/bge-small-en-v1.5",
            supported_gemini_models=["gemini-3.5-flash-lite"],
            providers={},
            _get=lambda _s, _k, required=False: "auto",
            as_snapshot=lambda: {"verification_provider": "ollama", "verification_model": "stale"},
        ),
    )
    monkeypatch.setattr(
        "app.llm.local_llm.get_discovered_llms",
        lambda _p: [
            "mlx-community/Llama-3.2-1B-Instruct-4bit",
            "mlx-community/Llama-3.2-3B-Instruct-4bit",
        ],
    )
    monkeypatch.setattr(
        "app.llm.local_llm.probe_local_llm_server",
        AsyncMock(return_value=None),
    )

    bg = BackgroundTasks()
    request = AnalysisCreate(
        knowledge_base_id=kb_id,
        query="What is the retention window?",
        llm_provider="mlx",
        llm_model=generator,
    )
    if override:
        with pytest.raises(
            InputValidationError, match="differ" if override == "same" else "discovered"
        ):
            await svc.create_analysis(request, user_id, bg)
        assert not saved_docs and not bg.tasks
        return
    await svc.create_analysis(request, user_id, bg)

    snap = saved_docs[0]["config_snapshot"]
    assert snap["llm_model"] == "mlx-community/Llama-3.2-1B-Instruct-4bit"
    assert snap["verification_provider"] == "mlx"
    assert snap["verification_model"] == "mlx-community/Llama-3.2-3B-Instruct-4bit"
    assert snap["self_verification_warning"] is False
    assert bg.tasks[0].kwargs["verification_model"] == "mlx-community/Llama-3.2-3B-Instruct-4bit"


@pytest.mark.asyncio
async def test_verification_error_persists_failed_status_and_distinct_message(monkeypatch):
    """VERIFICATION_ERROR must persist status='failed', FAILED reliability,
    and distinct infra copy instead of masking as evidence absence (I-04)."""
    from app.services import analysis_service as svc

    async def _verif_err_flow(**_kwargs):
        return {
            "answer": "ABSTAIN",
            "claims": [],
            "diagnosis_type": "VERIFICATION_ERROR",
            "diagnosis_failures": ["Verification failed: TimeoutError"],
            "reliability_score": None,
        }

    coll = MagicMock()
    coll.update_one = AsyncMock()
    trace = AsyncMock()
    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _verif_err_flow)
    monkeypatch.setattr(svc, "get_collection", lambda _name: coll)
    monkeypatch.setattr(svc, "add_trace_event", trace)
    monkeypatch.setattr(svc.memory_mod, "trim_memory", lambda: None)
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed", lambda *_a, **_k: None
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is the retention policy?",
    )

    filter_arg, update_doc = coll.update_one.call_args_list[-1].args
    assert filter_arg["status"] == {"$in": ["pending", "processing"]}
    set_arg = update_doc["$set"]
    assert set_arg["status"] == "failed"
    assert set_arg["reliability"] == {"score": 0.0, "status": "FAILED"}
    assert set_arg["diagnosis"]["type"] == "VERIFICATION_ERROR"
    assert "verification failed" in set_arg["answer"].lower()
    assert trace.await_args_list[-1].args[1] == "analysis.failed"


@pytest.mark.asyncio
async def test_error_handler_persists_failed_before_broken_trace(monkeypatch):
    """In run_analysis_pipeline except handler, DB failed update precedes trace emission (I-07)."""
    from app.services import analysis_service as svc

    order: list[str] = []

    async def _crashing_flow(**_kwargs):
        raise RuntimeError("boom")

    async def _record_update(*_args, **_kwargs):
        order.append(f"update:{_args[1]['$set']['status']}")

    async def _failing_trace(_id, event, _data):
        order.append(f"trace:{event}")
        raise RuntimeError("trace broken")

    coll = MagicMock()
    coll.update_one = AsyncMock(side_effect=_record_update)
    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _crashing_flow)
    monkeypatch.setattr(svc, "get_collection", lambda _name: coll)
    monkeypatch.setattr(svc, "add_trace_event", _failing_trace)
    monkeypatch.setattr(svc.memory_mod, "trim_memory", lambda: None)
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed", lambda *_a, **_k: None
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is the retention policy?",
    )

    assert order == ["update:processing", "update:failed", "trace:analysis.failed"]


def test_chunk_id_falls_back_to_qdrant_id_and_doc_index():
    """Fused Qdrant rows use 'id' (or doc:index), never blank chunk_id."""
    from app.rag.agent.graph.nodes.retrieval import _build_retrieval_rank_snapshot
    from app.rag.generation.runtime import build_segment_provenance

    chunks = [
        {"id": "qdrant-pt-1", "document_id": "doc-a", "chunk_index": 0, "text": "alpha fact"},
        {"document_id": "doc-b", "chunk_index": 2, "text": "beta fact"},
    ]
    snap = _build_retrieval_rank_snapshot({"attempts": 0, "kb_id": "kb1"}, chunks)
    assert snap["candidates"][0]["chunk_id"] == "qdrant-pt-1"
    assert snap["candidates"][1]["chunk_id"] == "doc-b:2"

    prov = build_segment_provenance(chunks, evidence_ids=["ev1", "ev2"], max_chars=2000)
    assert prov[0]["chunk_id"] == "qdrant-pt-1"
    assert prov[1]["chunk_id"] == "doc-b:2"


@pytest.mark.asyncio
async def test_token_usage_persists_and_exports_on_analysis_and_jsonld(monkeypatch):
    """I-09: token_usage flows from ledger -> pipeline -> serialize -> jsonld export."""
    from bson import ObjectId

    from app.llm.llm_ledger import begin_analysis, end_analysis, record_call
    from app.services import analysis_service as svc
    from app.services.analytics import export_analysis_dossier

    tok = begin_analysis()
    try:
        record_call(model="lfm2.5", input_tokens=120, output_tokens=30)
        usage = (
            __import__("app.llm.llm_ledger", fromlist=["current_ledger"])
            .current_ledger()
            .token_usage()
        )
    finally:
        end_analysis(tok)
    assert usage["prompt_tokens"] == 120
    assert usage["completion_tokens"] == 30
    assert usage["total_tokens"] == 150
    assert usage["calls"] == 1

    async def _flow_with_tokens(**_kwargs):
        return {
            "answer": "Retention is 30 days.",
            "claims": [{"state": "SUPPORTED", "_id": ObjectId()}],
            "diagnosis_type": None,
            "diagnosis_failures": [],
            "reliability_score": 1.0,
            "token_usage": usage,
        }

    coll = MagicMock()
    coll.update_one = AsyncMock()
    coll.delete_many = AsyncMock()
    monkeypatch.setattr("app.rag.agent.graph.execute_agentic_rag_flow", _flow_with_tokens)
    monkeypatch.setattr(svc, "get_collection", lambda _n: coll)
    monkeypatch.setattr(svc, "add_trace_event", AsyncMock())
    monkeypatch.setattr(svc.memory_mod, "trim_memory", lambda: None)
    monkeypatch.setattr(
        "app.observability.metrics.record_analysis_completed", lambda *_a, **_k: None
    )

    await svc.run_analysis_pipeline(
        analysis_id_str="507f1f77bcf86cd799439011",
        kb_id_str="507f1f77bcf86cd799439012",
        query="What is the retention policy?",
    )
    set_arg = coll.update_one.call_args_list[-1].args[1]["$set"]
    assert set_arg["token_usage"] == usage

    doc = {
        "_id": ObjectId("507f1f77bcf86cd799439011"),
        "user_id": ObjectId("507f1f77bcf86cd799439013"),
        "knowledge_base_id": ObjectId("507f1f77bcf86cd799439012"),
        "query": "What is the retention policy?",
        "status": "completed",
        "answer": "Retention is 30 days.",
        "reliability": {"score": 1.0, "status": "TRUSTED"},
        "diagnosis": {"type": "NONE", "failures": []},
        "token_usage": usage,
    }
    resp = svc.serialize_analysis(doc)
    assert resp.token_usage == usage

    monkeypatch.setattr(svc, "get_analysis", AsyncMock(return_value=resp))
    monkeypatch.setattr(svc, "_fetch_claims", AsyncMock(return_value=[]))
    monkeypatch.setattr(svc, "_fetch_evidence", AsyncMock(return_value=[]))
    jsonld = await export_analysis_dossier(
        "507f1f77bcf86cd799439011", "507f1f77bcf86cd799439013", "jsonld"
    )
    assert jsonld["tokenUsage"] == usage
