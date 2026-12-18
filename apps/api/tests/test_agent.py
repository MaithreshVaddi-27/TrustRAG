"""
Unit tests for the Agentic Adaptive Recovery LangGraph workflow.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId

from app.rag.agent.graph import (
    _execute_with_fallback,
    generation_node,
    recovery_node,
    retrieval_node,
    should_recover,
    verification_node,
)
from app.security.exceptions import RetrievalOutageError


@pytest.mark.asyncio
async def test_execute_with_fallback_records_node_latency():
    trace = AsyncMock()
    operation = AsyncMock(return_value={"answer": "ready"})
    state = {"analysis_id": "analysis-1", "verdict_status": "FAIL"}

    with patch("app.rag.agent.graph.add_trace_event", trace):
        result = await _execute_with_fallback(
            state=state,
            node_name="generation",
            operation=operation,
        )

    assert result == {"answer": "ready"}
    completed = next(
        call for call in trace.await_args_list if call.args[1] == "generation.completed"
    )
    assert isinstance(completed.args[2]["latency_ms"], int)
    assert completed.args[2]["latency_ms"] >= 0


def test_should_recover_router():
    # Ceilings follow live config (max_recovery_attempts), not a hardcoded
    # value, so the router test stays valid when the budget is retuned.
    from app.config import get_model_config

    max_recovery = get_model_config().max_recovery_attempts

    # Pass status ends graph
    state_pass = {"verdict_status": "PASS", "attempts": 0}
    assert should_recover(state_pass) == "end"

    # Fail status under attempts ceiling triggers recover
    state_fail = {"verdict_status": "FAIL", "attempts": max_recovery - 1}
    assert should_recover(state_fail) == "recover"

    # Exceeding attempts ceiling ends graph
    state_max = {"verdict_status": "FAIL", "attempts": max_recovery}
    assert should_recover(state_max) == "end"


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.audit_evidence_integrity")
@patch("app.rag.agent.graph.rerank_candidate_chunks")
@patch("app.rag.agent.graph.retrieve_hybrid_chunks")
@patch("app.rag.agent.graph.get_collection")
@pytest.mark.asyncio
async def test_retrieval_node(mock_collection, mock_retrieve, mock_rerank, mock_audit):
    # Mock retriever segments output
    mock_chunks = [
        {"text": "segment text", "document_id": "64ee39d09c6292376e191981", "chunk_index": 0}
    ]
    mock_retrieve.return_value = mock_chunks
    mock_rerank.return_value = mock_chunks

    # Mock audit verification
    mock_chunks_audited = [
        {
            "text": "segment text",
            "document_id": "64ee39d09c6292376e191981",
            "chunk_index": 0,
            "integrity_status": "VERIFIED",
        }
    ]
    mock_audit.return_value = mock_chunks_audited

    mock_db = MagicMock()
    mock_db.insert_one = AsyncMock(
        return_value=MagicMock(inserted_id=ObjectId("64ee39d09c6292376e191985"))
    )
    mock_collection.return_value = mock_db

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "kb_id": "64ee39d09c6292376e191982",
        "query": "original query",
        "current_query": "original query",
        "answer": None,
        "chunks": [],
        "evidence_ids": [],
        "attempts": 0,
        "verdict_status": "FAIL",
        "recovery_strategy": None,
    }

    res = await retrieval_node(state)
    assert len(res["chunks"]) == 1
    assert res["chunks"][0]["integrity_status"] == "VERIFIED"
    assert len(res["evidence_ids"]) == 1
    mock_retrieve.assert_called_once_with(
        query="original query", kb_id="64ee39d09c6292376e191982", top_k_override=None
    )


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.generate_grounded_answer")
@pytest.mark.asyncio
async def test_generation_node(mock_generate):
    mock_generate.return_value = "Grounded answer"
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "current_query": "query",
        "chunks": [],
        "answer": None,
    }
    res = await generation_node(state)
    assert res["answer"] == "Grounded answer"


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.generate_grounded_answer")
@pytest.mark.asyncio
async def test_generation_node_skips_futile_regenerate_after_abstain(mock_generate):
    """Regenerate retry on identical chunks after ABSTAIN must not burn an LLM call."""
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "current_query": "query",
        "chunks": [{"text": "same evidence"}],
        "answer": "ABSTAIN",
        "recovery_strategy": "regenerate",
    }

    res = await generation_node(state)

    assert res["answer"] == "ABSTAIN"
    mock_generate.assert_not_called()


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.generate_grounded_answer")
@pytest.mark.asyncio
async def test_generation_node_regenerates_after_failed_answer(mock_generate):
    """Regenerate retry after a real (non-ABSTAIN) failed answer still retries."""
    mock_generate.return_value = "Second attempt answer"
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "current_query": "query",
        "chunks": [{"text": "same evidence"}],
        "answer": "First attempt answer",
        "recovery_strategy": "regenerate",
    }

    res = await generation_node(state)

    assert res["answer"] == "Second attempt answer"
    mock_generate.assert_called_once()


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.execute_claim_verification")
@pytest.mark.asyncio
async def test_verification_node_pass(mock_execute):
    mock_claims = [
        {"text": "Claim 1", "state": "SUPPORTED"},
        {"text": "Claim 2", "state": "SUPPORTED"},
    ]
    mock_execute.return_value = mock_claims

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": "Grounded answer text.",
        "chunks": [],
        "evidence_ids": [],
        "verdict_status": "FAIL",
        "claims": [],
    }

    res = await verification_node(state)
    assert res["verdict_status"] == "PASS"
    assert len(res["claims"]) == 2


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.execute_claim_verification")
@pytest.mark.asyncio
async def test_verification_node_disabled_skips_nli(mock_execute, monkeypatch):
    """E0 arm: VERIFICATION_ENABLED=0 passes raw answer, never calls NLI."""
    monkeypatch.setenv("VERIFICATION_ENABLED", "0")
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": "Raw baseline answer.",
        "chunks": [{"text": "evidence"}],
        "evidence_ids": [],
        "verdict_status": "FAIL",
        "claims": [],
    }

    res = await verification_node(state)

    mock_execute.assert_not_called()
    assert res["verdict_status"] == "PASS"
    assert res["claims"] == []
    assert res["diagnosis_type"] == "NONE"


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.execute_claim_verification")
@pytest.mark.asyncio
async def test_verification_node_fail(mock_execute):
    mock_claims = [
        {"text": "Claim 1", "state": "SUPPORTED"},
        {"text": "Claim 2", "state": "NEUTRAL"},  # 50% coverage, fails 80% threshold
    ]
    mock_execute.return_value = mock_claims

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": "Grounded answer text.",
        "chunks": [],
        "evidence_ids": [],
        "verdict_status": "FAIL",
        "claims": [],
    }

    res = await verification_node(state)
    assert res["verdict_status"] == "FAIL"


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.get_collection")
@patch("app.rag.agent.graph.get_verification_model")
@pytest.mark.asyncio
async def test_recovery_node_rewrite(mock_model, mock_collection):
    # Mock LLM query rewrite (local providers go through a token-capped bind)
    mock_response = MagicMock()
    mock_response.content = "expanded search for original information"
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=mock_response)
    mock_llm.bind = MagicMock(return_value=mock_llm)
    mock_model.return_value = mock_llm

    mock_db = MagicMock()
    mock_db.insert_one = AsyncMock()
    mock_collection.return_value = mock_db

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "query": "original",
        "current_query": "original",
        "answer": "answer",
        "claims": [{"text": "Claim", "state": "NEUTRAL"}],
        "attempts": 0,
        "recovery_strategy": None,
    }

    res = await recovery_node(state)
    assert res["attempts"] == 1
    assert res["current_query"] == "expanded search for original information"
    assert res["recovery_strategy"] == "query_rewrite"
    mock_db.insert_one.assert_called_once()
    # Rewrite reserves a small output budget on local inference (RAM saving).
    mock_llm.bind.assert_called_once_with(max_tokens=128)


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.execute_claim_verification")
@pytest.mark.asyncio
async def test_verification_node_refusal_skips_llm_calls(mock_execute):
    """Hedged answers skip decomposition+NLI (deterministic refusal gate)."""
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": "I cannot verify this against the retrieved segments.",
        "chunks": [{"text": "some context"}],
        "evidence_ids": [],
        "verdict_status": None,
        "claims": [],
        "attempts": 0,
    }

    res = await verification_node(state)

    mock_execute.assert_not_called()
    assert res["claims"] == []
    assert res["verdict_status"] == "FAIL"


def test_sanitize_rewritten_query_strips_instruction_echo():
    """Rewrite echo ("Expanded Search Query: ...") must not reach retrieval."""
    from app.rag.agent.graph import _sanitize_rewritten_query

    assert (
        _sanitize_rewritten_query("Expanded Search Query: What are the steps of IRS?")
        == "What are the steps of IRS?"
    )
    assert _sanitize_rewritten_query('"Rewritten Query: foo bar baz"') == "foo bar baz"
    assert _sanitize_rewritten_query("   ") == ""
    assert _sanitize_rewritten_query(None) == ""
    assert _sanitize_rewritten_query("What are the steps of IRS?") == ("What are the steps of IRS?")


def test_sanitize_rewritten_query_rejects_full_instruction_echo():
    """A rewrite echoing the prompt body must collapse to empty (→ original query)."""
    from app.rag.agent.graph import _sanitize_rewritten_query

    # Observed production echo from gemma3:1b (analysis f407e23e).
    assert (
        _sanitize_rewritten_query(
            "Expand acronyms/abbreviations to full forms and add synonyms. "
            "Summarize main findings and takeaways."
        )
        == ""
    )
    assert _sanitize_rewritten_query("Your task: rewrite the query to search") == ""
    assert _sanitize_rewritten_query("Findings <ORIGINAL_QUERY> foo </ORIGINAL_QUERY>") == ""
    # Genuine concise rewrites still pass through untouched.
    assert (
        _sanitize_rewritten_query("decision tree confidence measures tutorial")
        == "decision tree confidence measures tutorial"
    )


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.get_collection")
@patch("app.rag.agent.graph.get_verification_model")
@pytest.mark.asyncio
@pytest.mark.parametrize("with_missing_claims", [True, False])
async def test_rewrite_prompt_uses_neutral_acronym_example(
    mock_model, mock_collection, with_missing_claims
):
    """The acronym-expansion example must not bias "IRS" toward
    "Internal Revenue Service" in a domain-agnostic IR system.

    Replaces a source-text lint (`"Internal Revenue Service" not in
    inspect.getsource(recovery_node)`, audit B-19) with a behavioural check on
    the prompt actually sent to the model. The old form passed vacuously if the
    prompt were ever moved into a template, constant, or imported helper, and
    said nothing about which example is present.
    """
    mock_response = MagicMock()
    mock_response.content = "internal revenue service decision tree"
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=mock_response)
    mock_llm.bind = MagicMock(return_value=mock_llm)
    mock_model.return_value = mock_llm

    mock_db = MagicMock()
    mock_db.insert_one = AsyncMock()
    mock_collection.return_value = mock_db

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "query": "What are the steps of IRS?",
        "current_query": "What are the steps of IRS?",
        "answer": "Insufficient evidence.",
        "claims": [{"text": "IRS publishes guidance"}] if with_missing_claims else [],
        "missing_claims_snapshot": ["IRS publishes guidance"] if with_missing_claims else [],
        "chunks": [{"text": "some evidence"}],
        "attempts": 0,
        "recovery_strategy": None,
    }

    await recovery_node(state)

    mock_llm.ainvoke.assert_awaited()
    sent = mock_llm.ainvoke.await_args.args[0]
    prompt = sent if isinstance(sent, str) else str(sent)
    assert "Internal Revenue Service" not in prompt
    # Positive assertion: a domain-neutral example is present instead. The
    # prompt must NOT exemplify any single subject matter, so the example is
    # stated as a rule ("in whichever subject matter the query is about")
    # rather than a concrete expansion, which would bias one domain.
    assert "acronym" in prompt.lower()
    assert "whichever subject" in prompt.lower()
    assert "Application Programming Interface" not in prompt
    # The original query still reaches the model.
    assert "IRS" in prompt


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.get_collection")
@patch("app.rag.agent.graph.get_verification_model")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("answer", "rewrite"),
    [
        ("ABSTAIN", " "),
        ("There is insufficient evidence to answer this.", ""),
        ("ABSTAIN", "helmets original"),
    ],
)
async def test_recovery_unproductive_rewrite_ends_with_refusal(
    mock_model, mock_collection, answer, rewrite
):
    mock_llm = mock_model.return_value
    mock_llm.bind.return_value = mock_llm
    mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content=rewrite))
    mock_collection.return_value.insert_one = AsyncMock()
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "query": "original",
        "current_query": "original helmets",
        "answer": answer,
        "claims": [],
        "chunks": [{"text": "same evidence"}],
        "attempts": 0,
        "diagnosis_type": "RETRIEVAL_FAILURE",
        "verdict_status": "FAIL",
    }
    res = await recovery_node(state)
    assert res["recovery_next"] == "end"
    assert res["recovery_strategy"] is None
    assert res["answer"] == answer
    assert res["diagnosis_type"] == "RETRIEVAL_FAILURE"
    mock_llm.ainvoke.assert_awaited_once()


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.get_collection")
@patch("app.rag.agent.graph.get_verification_model")
@pytest.mark.asyncio
async def test_recovery_empty_rewrite_with_real_answer_retries(mock_model, mock_collection):
    """Empty rewrite after a real failed answer keeps full re-retrieval."""
    mock_response = MagicMock()
    mock_response.content = ""
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=mock_response)
    mock_llm.bind = MagicMock(return_value=mock_llm)
    mock_model.return_value = mock_llm

    mock_db = MagicMock()
    mock_db.insert_one = AsyncMock()
    mock_collection.return_value = mock_db

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "query": "original",
        "current_query": "original",
        "answer": "First attempt answer",
        "claims": [{"text": "Claim", "state": "NEUTRAL"}],
        "chunks": [{"text": "same evidence"}],
        "attempts": 0,
        "recovery_strategy": None,
    }

    res = await recovery_node(state)
    assert res["current_query"] == "original"
    assert res["recovery_strategy"] is None


@pytest.mark.asyncio
async def test_verification_error_at_recovery_limit_remains_failed():
    from app.config import get_model_config

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": "The policy allows access for thirty days.",
        "chunks": [{"text": "some context"}],
        "evidence_ids": [],
        "verdict_status": "FAIL",
        "claims": [],
        "attempts": get_model_config().max_recovery_attempts,
    }

    with (
        patch(
            "app.rag.agent.graph.execute_claim_verification",
            new=AsyncMock(side_effect=RuntimeError("verification unavailable")),
        ),
        patch("app.rag.agent.graph.add_trace_event", new=AsyncMock()),
    ):
        result = await verification_node(state)

    assert result["verdict_status"] == "FAIL"
    assert result["reliability_score"] is None
    assert result["diagnosis_type"] == "VERIFICATION_ERROR"


@pytest.mark.asyncio
@pytest.mark.parametrize("attempts, route", [(1, "recover"), (2, "end")])
async def test_retry_with_no_relevant_fact_cannot_be_trusted(attempts, route):
    from app.rag.verification.verdict import ReliabilityStatus, Thresholds, verdict_from_state

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "query": "What is the postal code of the project headquarters?",
        "answer": "The license mentions MIT. Not applicable - no relevant fact found "
        "about a postal code.",
        "chunks": [{"text": "MIT license."}],
        "evidence_ids": [],
        "claims": [{"state": "SUPPORTED"}],
        "attempts": attempts,
    }
    with (
        patch("app.rag.agent.graph.add_trace_event", AsyncMock()),
        patch(
            "app.rag.agent.graph.execute_claim_verification", AsyncMock(return_value=[])
        ) as execute,
    ):
        result = await verification_node(state)
    execute.assert_not_awaited()
    assert should_recover(result) == route
    verdict = verdict_from_state(result, Thresholds(0.8, 0.1, 0.3))
    assert verdict.reliability_status == ReliabilityStatus.ABSTAINED
    assert verdict.reliability_score == 0


@pytest.mark.asyncio
async def test_verification_node_abstain_triggers_recovery():
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": "ABSTAIN",
        "chunks": [{"text": "some context"}],
        "evidence_ids": [],
        "verdict_status": "FAIL",
        "claims": [],
        "attempts": 0,
    }

    res = await verification_node(state)
    assert res["verdict_status"] == "FAIL"
    assert res["diagnosis_type"] == "RETRIEVAL_FAILURE"
    assert "insufficient information" in res["diagnosis_failures"][0].lower()


@pytest.mark.asyncio
async def test_verification_node_abstain_max_attempts_passes():
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": "ABSTAIN",
        "chunks": [],
        "evidence_ids": [],
        "verdict_status": "FAIL",
        "claims": [],
        "attempts": 2,  # Reached max_recovery_attempts (2)
    }

    res = await verification_node(state)
    assert res["verdict_status"] == "PASS"
    assert res["diagnosis_type"] == "RETRIEVAL_FAILURE"


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.audit_evidence_integrity")
@patch("app.rag.agent.graph.rerank_candidate_chunks")
@patch("app.rag.agent.graph.retrieve_hybrid_chunks")
@patch("app.rag.agent.graph.get_collection")
@pytest.mark.asyncio
async def test_retrieval_node_outage_is_distinct_from_no_evidence(
    mock_collection, mock_retrieve, mock_rerank, mock_audit
):
    from app.config import get_model_config

    mock_retrieve.side_effect = RetrievalOutageError("Vector store unavailable: down")
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "kb_id": "64ee39d09c6292376e191982",
        "query": "original query",
        "current_query": "original query",
        "answer": None,
        "chunks": [],
        "evidence_ids": [],
        "attempts": 0,
        "verdict_status": "FAIL",
        "recovery_strategy": None,
    }
    with patch(
        "app.persistence.qdrant.get_qdrant_client",
        AsyncMock(return_value=MagicMock(collection_exists=AsyncMock(return_value=True))),
    ):
        res = await retrieval_node(state)
    assert res["diagnosis_type"] == "RETRIEVAL_OUTAGE"
    assert res["diagnosis_type"] != "RETRIEVAL_FAILURE"
    assert res["verdict_status"] == "FAIL"
    assert res["chunks"] == []
    assert "temporarily unavailable" in res["answer"]
    assert res["attempts"] == get_model_config().max_recovery_attempts
    mock_rerank.assert_not_called()
    mock_audit.assert_not_called()


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.audit_evidence_integrity")
@patch("app.rag.agent.graph.rerank_candidate_chunks")
@patch("app.rag.agent.graph.retrieve_hybrid_chunks")
@patch("app.rag.agent.graph.get_collection")
@pytest.mark.asyncio
async def test_retrieval_node_self_heals_missing_qdrant_collection(
    mock_collection, mock_retrieve, mock_rerank, mock_audit
):
    """A missing collection must enter Mongo-backed recovery, not outage handling."""
    mock_retrieve.return_value = []
    mock_rerank.side_effect = lambda _q, chunks, **_kwargs: chunks
    mock_audit.side_effect = lambda chunks: chunks

    chunks_coll = MagicMock()
    chunks_coll.count_documents = AsyncMock(return_value=0)
    mock_collection.side_effect = lambda name: (
        chunks_coll if str(name).split(".")[-1] == "document_chunks" else MagicMock()
    )
    qdrant = MagicMock()
    qdrant.collection_exists = AsyncMock(return_value=False)

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "kb_id": "64ee39d09c6292376e191984",
        "query": "query",
        "current_query": "query",
        "answer": None,
        "chunks": [],
        "evidence_ids": [],
        "attempts": 0,
        "verdict_status": "FAIL",
        "recovery_strategy": None,
    }

    with (
        patch("app.persistence.qdrant.get_qdrant_client", AsyncMock(return_value=qdrant)),
        patch("app.persistence.qdrant.init_kb_collection", AsyncMock()),
    ):
        result = await retrieval_node(state)

    assert result["diagnosis_type"] == "RETRIEVAL_FAILURE"
    assert "no indexed document content" in result["answer"].lower()
    mock_retrieve.assert_awaited_once()
    qdrant.collection_exists.assert_awaited_once_with("kb_64ee39d09c6292376e191984")


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.audit_evidence_integrity")
@patch("app.rag.agent.graph.rerank_candidate_chunks")
@patch("app.rag.agent.graph.retrieve_hybrid_chunks")
@patch("app.rag.agent.graph.get_collection")
@pytest.mark.asyncio
async def test_retrieval_node_self_heal_batches_doc_lookup(
    mock_collection, mock_retrieve, mock_rerank, mock_audit
):
    """Self-heal must fetch filenames with ONE $in query, not N+1 find_one calls."""
    from bson import ObjectId

    doc_id_1 = ObjectId("64ee39d09c6292376e191981")
    doc_id_2 = ObjectId("64ee39d09c6292376e191982")

    # First retrieval round finds nothing → self-heal; second round finds candidates.
    mock_retrieve.side_effect = [
        [],
        [{"text": "reindexed segment", "document_id": str(doc_id_1)}],
    ]
    mock_rerank.side_effect = lambda _q, c, **kw: c
    mock_audit.side_effect = lambda c: [{**seg, "integrity_status": "VERIFIED"} for seg in c]

    stored_chunks = [
        {
            "document_id": doc_id_1,
            "chunk_index": 0,
            "text": "chunk one",
            "zone": "body",
            "user_id": "u1",
            "page": 1,
            "character_offset": 0,
        },
        {
            "document_id": doc_id_2,
            "chunk_index": 1,
            "text": "chunk two",
            "zone": "body",
            "user_id": "u1",
            "page": 1,
            "character_offset": 0,
        },
    ]

    class _FakeCursor:
        def __init__(self, docs):
            self._docs = docs

        def __aiter__(self):
            async def _gen():
                for d in self._docs:
                    yield d

            return _gen()

    chunks_coll = MagicMock()
    chunks_coll.count_documents = AsyncMock(return_value=2)
    # The self-heal streams the chunks (bounded batches), so the cursor must
    # be async-iterable rather than a to_list() result.
    chunks_coll.find.return_value.sort.return_value = _FakeCursor(stored_chunks)
    docs_coll = MagicMock()
    docs_coll.find = MagicMock(
        return_value=_FakeCursor(
            [
                {"_id": doc_id_1, "filename": "one.txt"},
                {"_id": doc_id_2, "filename": "two.txt"},
            ]
        )
    )
    evidence_coll = MagicMock()
    evidence_coll.insert_many = AsyncMock(
        return_value=MagicMock(inserted_ids=[ObjectId("64ee39d09c6292376e191985")])
    )

    def fake_get_collection(name):
        return {
            "document_chunks": chunks_coll,
            "documents": docs_coll,
            "evidence": evidence_coll,
        }[str(name).split(".")[-1]]

    mock_collection.side_effect = fake_get_collection

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=True)
    mock_qdrant.get_collection = AsyncMock(return_value=MagicMock(points_count=0))
    mock_qdrant.upsert = AsyncMock()

    mock_embed = MagicMock()
    mock_embed.embed_documents = MagicMock(return_value=[[0.1] * 8, [0.1] * 8])

    with (
        patch("app.persistence.qdrant.get_qdrant_client", AsyncMock(return_value=mock_qdrant)),
        patch("app.persistence.qdrant.init_kb_collection", AsyncMock()),
        patch("app.llm.model_registry.get_embedding_model", return_value=mock_embed),
        patch(
            "app.rag.ingestion.sparse_vector.generate_sparse_vector",
            return_value={"indices": [1], "values": [0.5]},
        ),
        patch("app.rag.ingestion.pipeline.hashlib_qdrant_id", return_value="point-id"),
    ):
        state = {
            "analysis_id": "64ee39d09c6292376e191983",
            "kb_id": "64ee39d09c6292376e191984",
            "query": "original query",
            "current_query": "original query",
            "answer": None,
            "chunks": [],
            "evidence_ids": [],
            "attempts": 0,
            "verdict_status": "FAIL",
            "recovery_strategy": None,
        }
        res = await retrieval_node(state)

    # Filenames resolved via a single batched query covering both documents.
    docs_coll.find.assert_called_once()
    in_clause = docs_coll.find.call_args[0][0]["_id"]["$in"]
    assert {str(i) for i in in_clause} == {str(doc_id_1), str(doc_id_2)}
    assert getattr(docs_coll, "find_one", MagicMock()).call_count == 0
    assert len(res["chunks"]) == 1
    assert res["chunks"][0]["integrity_status"] == "VERIFIED"


@patch("app.rag.agent.graph.audit_evidence_integrity")
@patch("app.rag.agent.graph.rerank_candidate_chunks")
@patch("app.rag.agent.graph.retrieve_hybrid_chunks")
@patch("app.rag.agent.graph.get_collection")
@pytest.mark.asyncio
async def test_retrieval_node_self_heal_embeds_upserts_in_batches(
    mock_collection, mock_retrieve, mock_rerank, mock_audit, monkeypatch
):
    """H-BE-5: 2 chunks with batch size 1 → 2 embed calls + 2 upserts + 2 progress events."""
    from bson import ObjectId

    monkeypatch.setattr("app.rag.agent.graph.SELF_HEAL_BATCH_SIZE", 1)

    doc_id_1 = ObjectId("64ee39d09c6292376e191981")
    doc_id_2 = ObjectId("64ee39d09c6292376e191982")

    mock_retrieve.side_effect = [
        [],
        [{"text": "reindexed segment", "document_id": str(doc_id_1)}],
    ]
    mock_rerank.side_effect = lambda _q, c, **kw: c
    mock_audit.side_effect = lambda c: [{**seg, "integrity_status": "VERIFIED"} for seg in c]

    stored_chunks = [
        {
            "document_id": doc_id_1,
            "chunk_index": 0,
            "text": "chunk one",
            "zone": "body",
            "user_id": "u1",
            "page": 1,
            "character_offset": 0,
        },
        {
            "document_id": doc_id_2,
            "chunk_index": 1,
            "text": "chunk two",
            "zone": "body",
            "user_id": "u1",
            "page": 1,
            "character_offset": 0,
        },
    ]

    class _FakeCursor:
        def __init__(self, docs):
            self._docs = docs

        def __aiter__(self):
            async def _gen():
                for d in self._docs:
                    yield d

            return _gen()

    chunks_coll = MagicMock()
    chunks_coll.count_documents = AsyncMock(return_value=2)
    # The self-heal streams the chunks (bounded batches), so the cursor must
    # be async-iterable rather than a to_list() result.
    chunks_coll.find.return_value.sort.return_value = _FakeCursor(stored_chunks)
    docs_coll = MagicMock()
    docs_coll.find = MagicMock(
        return_value=_FakeCursor(
            [
                {"_id": doc_id_1, "filename": "one.txt"},
                {"_id": doc_id_2, "filename": "two.txt"},
            ]
        )
    )
    evidence_coll = MagicMock()
    evidence_coll.insert_many = AsyncMock(
        return_value=MagicMock(inserted_ids=[ObjectId("64ee39d09c6292376e191985")])
    )

    def fake_get_collection(name):
        return {
            "document_chunks": chunks_coll,
            "documents": docs_coll,
            "evidence": evidence_coll,
        }[str(name).split(".")[-1]]

    mock_collection.side_effect = fake_get_collection

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists = AsyncMock(return_value=True)
    mock_qdrant.get_collection = AsyncMock(return_value=MagicMock(points_count=0))
    mock_qdrant.upsert = AsyncMock()

    mock_embed = MagicMock()
    mock_embed.embed_documents = MagicMock(side_effect=[[[0.1] * 8], [[0.2] * 8]])

    trace_mock = AsyncMock()
    with (
        patch("app.persistence.qdrant.get_qdrant_client", AsyncMock(return_value=mock_qdrant)),
        patch("app.persistence.qdrant.init_kb_collection", AsyncMock()),
        patch("app.llm.model_registry.get_embedding_model", return_value=mock_embed),
        patch(
            "app.rag.ingestion.sparse_vector.generate_sparse_vector",
            return_value={"indices": [1], "values": [0.5]},
        ),
        patch("app.rag.ingestion.pipeline.hashlib_qdrant_id", return_value="point-id"),
        patch("app.rag.agent.graph.add_trace_event", trace_mock),
    ):
        state = {
            "analysis_id": "64ee39d09c6292376e191983",
            "kb_id": "64ee39d09c6292376e191984",
            "query": "original query",
            "current_query": "original query",
            "answer": None,
            "chunks": [],
            "evidence_ids": [],
            "attempts": 0,
            "verdict_status": "FAIL",
            "recovery_strategy": None,
        }
        res = await retrieval_node(state)

    # Two batches → two embed calls and two upserts (never one 10k shot).
    assert mock_embed.embed_documents.call_count == 2
    assert mock_qdrant.upsert.call_count == 2
    progress = [
        call for call in trace_mock.await_args_list if call.args[1] == "retrieval.self_heal_batch"
    ]
    assert len(progress) == 2
    assert progress[0].args[2]["completed"] == 1
    assert progress[0].args[2]["total"] == 2
    assert progress[1].args[2]["completed"] == 2
    assert progress[1].args[2]["total"] == 2
    assert len(res["chunks"]) == 1


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.generate_grounded_answer")
@pytest.mark.asyncio
async def test_generation_node_preserves_outage_answer(mock_generate):
    outage_msg = (
        "The knowledge base search service is temporarily unavailable, "
        "so I could not search for evidence."
    )
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "current_query": "query",
        "chunks": [],
        "answer": outage_msg,
        "diagnosis_type": "RETRIEVAL_OUTAGE",
        "diagnosis_failures": ["Vector store unavailable: down"],
    }

    res = await generation_node(state)
    assert res["answer"] == outage_msg
    mock_generate.assert_not_called()


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.execute_claim_verification")
@pytest.mark.asyncio
async def test_verification_node_outage_fast_path_skips_verification(mock_execute):
    from app.config import get_model_config

    outage_msg = (
        "The knowledge base search service is temporarily unavailable, "
        "so I could not search for evidence."
    )
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": outage_msg,
        "chunks": [],
        "evidence_ids": [],
        "verdict_status": "FAIL",
        "diagnosis_type": "RETRIEVAL_OUTAGE",
        "claims": [],
        "attempts": 0,
    }

    res = await verification_node(state)
    mock_execute.assert_not_called()
    assert res["diagnosis_type"] == "RETRIEVAL_OUTAGE"
    assert res["answer"] == outage_msg
    assert res["verdict_status"] == "FAIL"
    assert res["attempts"] == get_model_config().max_recovery_attempts


# ─── Adaptive recovery tests ───────────────────────────────────────────


def test_select_recovery_strategy_diagnosis_mapping():
    """Test that diagnosis types map to correct recovery strategies."""
    from app.config import get_model_config
    from app.rag.agent.graph import _select_recovery_strategy

    cfg = get_model_config()

    # RETRIEVAL_FAILURE → query_rewrite
    state = {"attempts": 1, "diagnosis_type": "RETRIEVAL_FAILURE"}
    assert _select_recovery_strategy(state, cfg) == "query_rewrite"

    # RETRIEVAL_OUTAGE → query_rewrite
    state = {"attempts": 1, "diagnosis_type": "RETRIEVAL_OUTAGE"}
    assert _select_recovery_strategy(state, cfg) == "query_rewrite"

    # RETRIEVAL_ERROR → query_rewrite
    state = {"attempts": 1, "diagnosis_type": "RETRIEVAL_ERROR"}
    assert _select_recovery_strategy(state, cfg) == "query_rewrite"

    # LOW_COVERAGE → re_retrieve
    state = {"attempts": 1, "diagnosis_type": "LOW_COVERAGE"}
    assert _select_recovery_strategy(state, cfg) == "re_retrieve"

    # EVIDENCE_CONFLICT → re_retrieve
    state = {"attempts": 1, "diagnosis_type": "EVIDENCE_CONFLICT"}
    assert _select_recovery_strategy(state, cfg) == "re_retrieve"

    # VERIFICATION_TIMEOUT → regenerate
    state = {"attempts": 1, "diagnosis_type": "VERIFICATION_TIMEOUT"}
    assert _select_recovery_strategy(state, cfg) == "regenerate"

    # VERIFICATION_ERROR → regenerate
    state = {"attempts": 1, "diagnosis_type": "VERIFICATION_ERROR"}
    assert _select_recovery_strategy(state, cfg) == "regenerate"

    # VERIFICATION_FAILURE (evidence present, zero claims) → regenerate
    state = {"attempts": 1, "diagnosis_type": "VERIFICATION_FAILURE"}
    assert _select_recovery_strategy(state, cfg) == "regenerate"

    # GENERATION_ERROR → regenerate
    state = {"attempts": 1, "diagnosis_type": "GENERATION_ERROR"}
    assert _select_recovery_strategy(state, cfg) == "regenerate"


def test_should_recover_budget_exhaustion_ends_graph():
    """Budget exhaustion should end the graph (force abstention)."""
    state = {
        "verdict_status": "FAIL",
        "attempts": 0,
        "diagnosis_type": "RECOVERY_BUDGET_EXHAUSTED",
    }
    assert should_recover(state) == "end"


def test_should_recover_still_respects_attempts_and_pass():
    """should_recover still respects PASS verdict and max attempts."""
    from app.config import get_model_config

    max_recovery = get_model_config().max_recovery_attempts

    # PASS ends graph even with budget not exhausted
    state_pass = {"verdict_status": "PASS", "attempts": 0, "diagnosis_type": None}
    assert should_recover(state_pass) == "end"

    # Max attempts ends graph
    state_max = {"verdict_status": "FAIL", "attempts": max_recovery, "diagnosis_type": None}
    assert should_recover(state_max) == "end"

    # Normal FAIL under attempts ceiling triggers recover
    state_fail = {"verdict_status": "FAIL", "attempts": max_recovery - 1, "diagnosis_type": None}
    assert should_recover(state_fail) == "recover"


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.get_collection")
@patch("app.rag.agent.graph.get_verification_model")
@pytest.mark.asyncio
async def test_recovery_node_budget_enforcement(mock_get_model, mock_collection):
    """Recovery node should track budget and force abstention when exhausted."""
    from app.config import get_model_config
    from app.rag.agent.graph import recovery_node

    cfg = get_model_config()

    # Mock LLM for query rewrite
    mock_model = MagicMock()
    mock_model.bind.return_value = mock_model
    mock_model.ainvoke = AsyncMock()
    mock_model.ainvoke.return_value.content = "expanded query for missing facts"
    mock_get_model.return_value = mock_model

    # Mock DB
    mock_db = MagicMock()
    mock_db.insert_one = AsyncMock()
    mock_collection.return_value = mock_db

    # Set budget nearly exhausted
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "kb_id": "64ee39d09c6292376e191982",
        "query": "original query",
        "current_query": "original query",
        "answer": "ABSTAIN",
        "chunks": [],
        "evidence_ids": [],
        "claims": [],
        "attempts": 0,
        "verdict_status": "FAIL",
        "recovery_strategy": None,
        "reliability_score": None,
        "diagnosis_type": "RETRIEVAL_FAILURE",
        "diagnosis_failures": ["No evidence"],
        "web_search_enabled": False,
        "web_search_provider": "both",
        "llm_provider": None,
        "llm_model": None,
        "node_errors": [],
        # Budget nearly exhausted - just under the limit
        "recovery_tokens_used": cfg.max_recovery_tokens - 100,
        "recovery_latency_ms": cfg.max_recovery_latency_seconds * 1000 - 100,
    }

    # This attempt should succeed (under budget)
    res = await recovery_node(state)

    # But next attempt would exceed budget
    state = {
        **res,
        "recovery_tokens_used": cfg.max_recovery_tokens + 100,  # Exceeded
        "recovery_latency_ms": cfg.max_recovery_latency_seconds * 1000 + 100,  # Exceeded
    }

    res = await recovery_node(state)
    assert res["diagnosis_type"] == "RECOVERY_BUDGET_EXHAUSTED"
    assert res["verdict_status"] == "FAIL"  # Budget exhausted without a passing verdict
    assert res["attempts"] == cfg.max_recovery_attempts  # Forces end


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.get_collection")
@patch("app.rag.agent.graph.get_verification_model")
@pytest.mark.asyncio
async def test_recovery_node_diagnosis_based_strategy(mock_get_model, mock_collection):
    """Recovery node should select strategy based on diagnosis, not round-robin."""
    from app.rag.agent.graph import recovery_node

    # Mock LLM for query rewrite
    mock_model = MagicMock()
    mock_model.bind.return_value = mock_model
    mock_model.ainvoke = AsyncMock()
    mock_model.ainvoke.return_value.content = "expanded information about the topic"
    mock_get_model.return_value = mock_model

    # Mock DB
    mock_db = MagicMock()
    mock_db.insert_one = AsyncMock()
    mock_collection.return_value = mock_db

    # Test RETRIEVAL_FAILURE → query_rewrite
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "kb_id": "64ee39d09c6292376e191982",
        "query": "original query",
        "current_query": "original query",
        "answer": "ABSTAIN",
        "chunks": [],
        "evidence_ids": [],
        "claims": [],
        "attempts": 0,
        "verdict_status": "FAIL",
        "recovery_strategy": None,
        "reliability_score": None,
        "diagnosis_type": "RETRIEVAL_FAILURE",
        "diagnosis_failures": ["No evidence"],
        "web_search_enabled": False,
        "web_search_provider": "both",
        "llm_provider": None,
        "llm_model": None,
        "node_errors": [],
        "recovery_tokens_used": 0,
        "recovery_latency_ms": 0,
    }

    res = await recovery_node(state)
    assert res["recovery_strategy"] == "query_rewrite"

    # Test LOW_COVERAGE → re_retrieve
    state = {
        **state,
        "diagnosis_type": "LOW_COVERAGE",
        "attempts": 1,
        "recovery_tokens_used": 100,
        "recovery_latency_ms": 500,
    }
    res = await recovery_node(state)
    assert res["recovery_strategy"] == "re_retrieve"

    # Test VERIFICATION_TIMEOUT → regenerate
    state = {
        **state,
        "diagnosis_type": "VERIFICATION_TIMEOUT",
        "attempts": 2,
        "recovery_tokens_used": 200,
        "recovery_latency_ms": 1000,
    }
    res = await recovery_node(state)
    assert res["recovery_strategy"] == "regenerate"


# ─── Audit T-3: graph topology ───────────────────────────────────────────────────


def test_build_agent_graph_has_expected_topology():
    """Pin the workflow shape so a mis-wired edge cannot ship unnoticed.

    Audit T-3: `build_agent_graph` (graph.py:1309-1334) had 0% coverage, so a
    change such as routing recovery back into generation instead of retrieval —
    which would infinite-loop a self-heal run — was invisible to the whole suite.
    """
    from app.rag.agent import graph as graph_mod

    graph_mod._compiled_graph = None
    compiled = graph_mod.build_agent_graph()

    nodes = set(compiled.get_graph().nodes)
    for expected in ("retrieval", "generation", "verification", "recovery"):
        assert expected in nodes, f"missing node: {expected} (have {nodes})"

    edges = {(e.source, e.target) for e in compiled.get_graph().edges}
    assert ("retrieval", "generation") in edges
    assert ("generation", "verification") in edges
    # Recovery must loop back to retrieval, never to generation: re-entering
    # generation with a stale state is the mis-wiring this test exists to catch.
    assert ("recovery", "retrieval") in edges, f"recovery edges wrong: {edges}"
    assert ("recovery", "generation") not in edges

    graph_mod._compiled_graph = None


def test_build_agent_graph_is_cached_singleton():
    """The compiled graph is a module singleton; rebuilding per call would
    recompile the workflow on every analysis."""
    from app.rag.agent import graph as graph_mod

    graph_mod._compiled_graph = None
    first = graph_mod.build_agent_graph()
    second = graph_mod.build_agent_graph()
    assert first is second
    graph_mod._compiled_graph = None


@pytest.mark.asyncio
async def test_retrieval_node_aligns_evidence_ids_and_runs_web_search():
    """Corrupted chunks must not shift evidence_ids, and web_search_enabled must invoke MCP."""
    from types import SimpleNamespace

    from bson import ObjectId

    from app.rag.agent.graph.nodes.retrieval import retrieval_node

    corrupted = {
        "chunk_id": "c0",
        "document_id": "64ee39d09c6292376e191990",
        "chunk_index": 0,
        "text": "tampered",
        "integrity_status": "CORRUPTED",
    }
    verified = {
        "chunk_id": "c1",
        "document_id": "64ee39d09c6292376e191991",
        "chunk_index": 1,
        "text": "valid evidence",
        "integrity_status": "VERIFIED",
    }
    id_corrupt, id_valid, id_web = ObjectId(), ObjectId(), ObjectId()

    coll = MagicMock()
    coll.insert_many = AsyncMock(
        return_value=SimpleNamespace(inserted_ids=[id_corrupt, id_valid, id_web])
    )
    mcp_mock = AsyncMock(
        return_value=[
            {
                "title": "Web",
                "url": "https://example.org",
                "content": "live fact",
                "score": 0.9,
            }
        ]
    )

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "kb_id": "64ee39d09c6292376e191982",
        "user_id": "64ee39d09c6292376e191981",
        "query": "What is the rule?",
        "current_query": "What is the rule?",
        "answer": None,
        "chunks": [],
        "evidence_ids": [],
        "claims": [],
        "attempts": 0,
        "verdict_status": "FAIL",
        "recovery_strategy": None,
        "reliability_score": None,
        "diagnosis_type": None,
        "diagnosis_failures": [],
        "web_search_enabled": True,
        "web_search_provider": "both",
        "llm_provider": "ollama",
        "llm_model": "gemma3:1b",
        "node_errors": [],
        "recovery_tokens_used": 0,
        "recovery_latency_ms": 0,
    }

    with (
        patch(
            "app.rag.agent.graph.retrieve_hybrid_chunks",
            AsyncMock(return_value=[corrupted, verified]),
        ),
        patch(
            "app.rag.agent.graph.rerank_candidate_chunks",
            AsyncMock(return_value=[corrupted, verified]),
        ),
        patch(
            "app.rag.agent.graph.audit_evidence_integrity",
            AsyncMock(return_value=[corrupted, verified]),
        ),
        patch("app.rag.agent.graph.execute_mcp_tool", mcp_mock),
        patch("app.rag.agent.graph.get_collection", return_value=coll),
        patch("app.rag.agent.graph.add_trace_event", AsyncMock()),
    ):
        res = await retrieval_node(state)

    mcp_mock.assert_awaited_once()
    assert [c["chunk_id"] for c in res["chunks"]] == ["c1", "web_0"]
    assert res["evidence_ids"] == [id_valid, id_web]


@pytest.mark.asyncio
async def test_concurrent_self_heal_runs_once_per_kb():
    """Concurrent empty-Qdrant queries for one KB serialize and only self-heal once."""
    import asyncio

    from bson import ObjectId

    from app.rag.agent.graph.nodes.retrieval import retrieval_node

    kb_id = str(ObjectId())
    doc_id = ObjectId()
    healed_points = 0
    upsert_calls = 0

    class _Cursor:
        def __init__(self, docs):
            self._docs = list(docs)

        def sort(self, *_a, **_k):
            return self

        def __aiter__(self):
            return self

        async def __anext__(self):
            if not self._docs:
                raise StopAsyncIteration
            return self._docs.pop(0)

    chunk_doc = {
        "_id": ObjectId(),
        "document_id": doc_id,
        "knowledge_base_id": ObjectId(kb_id),
        "chunk_index": 0,
        "page": 1,
        "text": "healed evidence text",
        "zone": "body",
    }

    chunks_coll = MagicMock()
    chunks_coll.count_documents = AsyncMock(return_value=1)
    chunks_coll.find = MagicMock(side_effect=lambda *_a, **_k: _Cursor([chunk_doc]))

    docs_coll = MagicMock()
    docs_coll.find = MagicMock(
        side_effect=lambda *_a, **_k: _Cursor([{"_id": doc_id, "filename": "a.txt"}])
    )

    kb_coll = MagicMock()
    kb_coll.find_one = AsyncMock(return_value={"_id": ObjectId(kb_id)})
    kb_coll.update_one = AsyncMock()

    evidence_coll = MagicMock()
    evidence_coll.insert_many = AsyncMock(
        side_effect=lambda docs: MagicMock(inserted_ids=[ObjectId() for _ in docs])
    )

    def fake_get_coll(name):
        if name.endswith("document_chunks"):
            return chunks_coll
        if name.endswith("documents"):
            return docs_coll
        if name.endswith("knowledge_bases"):
            return kb_coll
        return evidence_coll

    q_client = MagicMock()
    q_client.collection_exists = AsyncMock(return_value=True)

    async def fake_get_collection(_name):
        return MagicMock(points_count=healed_points)

    async def fake_upsert(**kwargs):
        nonlocal healed_points, upsert_calls
        await asyncio.sleep(0.03)
        upsert_calls += 1
        healed_points += len(kwargs.get("points", []))

    q_client.get_collection = AsyncMock(side_effect=fake_get_collection)
    q_client.upsert = AsyncMock(side_effect=fake_upsert)

    healed_chunk = {
        "chunk_id": "c_healed",
        "text": "healed evidence text",
        "score": 0.9,
        "filename": "a.txt",
        "page": 1,
        "document_id": str(doc_id),
        "integrity_status": "VERIFIED",
    }

    async def fake_retrieve(**_kwargs):
        return [dict(healed_chunk)] if healed_points > 0 else []

    emb_mock = MagicMock()
    emb_mock.embed_documents = MagicMock(side_effect=lambda texts: [[0.1] * 4 for _ in texts])

    def _state(aid: str):
        return {
            "analysis_id": aid,
            "kb_id": kb_id,
            "user_id": str(ObjectId()),
            "query": "what is healed?",
            "current_query": "what is healed?",
            "answer": "",
            "chunks": [],
            "evidence_ids": [],
            "claims": [],
            "attempts": 0,
            "verdict_status": "FAIL",
            "recovery_strategy": None,
            "reliability_score": None,
            "diagnosis_type": None,
            "diagnosis_failures": [],
            "web_search_enabled": False,
            "web_search_provider": "none",
            "llm_provider": "ollama",
            "llm_model": "gemma3:1b",
            "node_errors": [],
            "recovery_tokens_used": 0,
            "recovery_latency_ms": 0,
        }

    with (
        patch("app.rag.agent.graph.retrieve_hybrid_chunks", side_effect=fake_retrieve),
        patch(
            "app.rag.agent.graph.rerank_candidate_chunks",
            AsyncMock(side_effect=lambda _q, c, **_kw: c),
        ),
        patch(
            "app.rag.agent.graph.audit_evidence_integrity",
            AsyncMock(side_effect=lambda c, **_kw: c),
        ),
        patch("app.rag.agent.graph.get_collection", side_effect=fake_get_coll),
        patch("app.rag.agent.graph.add_trace_event", AsyncMock()),
        patch("app.persistence.qdrant.get_qdrant_client", AsyncMock(return_value=q_client)),
        patch("app.persistence.qdrant.init_kb_collection", AsyncMock()),
        patch("app.llm.model_registry.get_embedding_model", return_value=emb_mock),
    ):
        res1, res2 = await asyncio.gather(
            retrieval_node(_state(str(ObjectId()))),
            retrieval_node(_state(str(ObjectId()))),
        )

    assert upsert_calls == 1
    assert len(res1["chunks"]) == 1
    assert len(res2["chunks"]) == 1


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.execute_claim_verification", AsyncMock(return_value=[]))
@pytest.mark.asyncio
async def test_verification_node_empty_claims_with_chunks_distinguishes_message():
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "answer": "Some non-refusal answer.",
        "chunks": [{"text": "Evidence chunk"}],
        "evidence_ids": [],
        "verdict_status": "FAIL",
        "claims": [],
        "attempts": 0,
    }

    res = await verification_node(state)
    assert res["verdict_status"] == "FAIL"
    assert res["diagnosis_type"] == "VERIFICATION_FAILURE"
    assert "retrieved evidence was non-empty" in res["diagnosis_failures"][0]


@pytest.mark.asyncio
async def test_abstention_traces_selected_segment_ids_without_passage_text():
    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "current_query": "Where is the museum?",
        "attempts": 1,
        "chunks": [{"text": "Private museum notes", "chunk_id": "abc", "version_id": "v2"}],
        "evidence_ids": ["ev1"],
    }
    with (
        patch("app.rag.agent.graph.add_trace_event", new_callable=AsyncMock) as trace,
        patch("app.rag.agent.graph.generate_grounded_answer", return_value="ABSTAIN"),
    ):
        result = await generation_node(state)
    event = next(
        call.args[2] for call in trace.await_args_list if call.args[1] == "generation.reasoning"
    )
    assert event["attempt"] == 1
    assert event["selected_segments"] == [
        {"segment": 1, "chunk_id": "abc", "version_id": "v2", "evidence_id": "ev1"}
    ]
    assert "Private museum notes" not in str(event)
    assert result["segment_provenance"] == []
