"""
Unit tests for targeted per-claim evidence retrieval .

RED: retrieve_evidence_for_claim does not exist; execute_claim_verification
takes no kb_id; dead reliability weights still sit in models.yaml.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml
from bson import ObjectId

from app.rag.verification.verifier import execute_claim_verification, retrieve_evidence_for_claim

ANALYSIS_ID = "64ee39d09c6292376e191983"


def _fused_chunk(doc_suffix: str, idx: int, text: str) -> dict:
    return {
        "document_id": f"64ee39d09c6292376e19198{doc_suffix}",
        "chunk_index": idx,
        "text": text,
        "filename": "service-api.md",
        "page": 1,
        "dense_score": 0.5,
        "rrf_score": 0.02,
    }


class _AsyncCursor:
    """Minimal stand-in for the async cursor ``Collection.find()`` returns."""

    def __init__(self, docs: list[dict]) -> None:
        self._docs = docs

    def __aiter__(self):
        async def _gen():
            for doc in self._docs:
                yield doc

        return _gen()


def _mock_collections():
    """One mock serving CLAIMS + EVIDENCE collections: nothing pre-exists."""
    mock_collection = MagicMock()
    mock_collection.find_one = AsyncMock(return_value=None)
    mock_collection.find = MagicMock(return_value=_AsyncCursor([]))
    mock_collection.insert_many = AsyncMock(
        return_value=MagicMock(inserted_ids=[ObjectId("64ee39d09c6292376e191990")])
    )
    mock_collection.insert_one = AsyncMock(
        return_value=MagicMock(inserted_id=ObjectId("64ee39d09c6292376e191991"))
    )
    return mock_collection


def _no_fused_two_step(neutral_claims: list[str]):
    """Patch stack: fused off, two-step decomposes to neutral_claims, batch all-NEUTRAL."""
    batch_map = {
        i + 1: {"verdict": "NEUTRAL", "supporting_segments": [], "explanation": "Missing"}
        for i in range(len(neutral_claims))
    }
    return (
        patch(
            "app.rag.verification.pipeline.orchestrator.fused_decompose_verify",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "app.rag.verification.pipeline.orchestrator.decompose_answer_to_claims",
            new=AsyncMock(return_value=list(neutral_claims)),
        ),
        patch(
            "app.rag.verification.pipeline.orchestrator.batch_verify_claims_nli",
            new=AsyncMock(return_value=batch_map),
        ),
    )


# ── retrieve_evidence_for_claim ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_claim_retrieval_drops_seen_chunks_and_caps_top_k():
    seen = {("64ee39d09c6292376e19198A", 0, "already seen text")}
    hybrid = [
        _fused_chunk("A", 0, "already seen text"),
        _fused_chunk("B", 3, "fresh evidence text one"),
        _fused_chunk("C", 4, "fresh evidence text two"),
    ]
    with patch(
        "app.rag.retrieval.retriever.retrieve_hybrid_chunks", new=AsyncMock(return_value=hybrid)
    ):
        fresh = await retrieve_evidence_for_claim("some claim", "kb1", seen, top_k=5)
    assert [c["text"] for c in fresh] == ["fresh evidence text one", "fresh evidence text two"]


@pytest.mark.asyncio
async def test_claim_retrieval_returns_empty_on_outage():
    with patch(
        "app.rag.retrieval.retriever.retrieve_hybrid_chunks",
        new=AsyncMock(side_effect=Exception("Qdrant down")),
    ):
        assert await retrieve_evidence_for_claim("some claim", "kb1", set()) == []


# ── execute-level flip ───────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("segment, expected_state", [(1, "SUPPORTED"), (2, "NEUTRAL")])
async def test_targeted_verdict_requires_linkage_to_new_evidence(segment, expected_state):
    p1, p2, p3 = _no_fused_two_step(["Revocations are fast."])
    fresh = _fused_chunk("B", 3, "Revocations are completed within one business day.")
    reverify = {
        "verdict": "SUPPORTED",
        "supporting_segments": [segment],
        "explanation": "Targeted retrieval found support.",
    }
    with (
        p1,
        p2,
        p3,
        patch(
            "app.rag.retrieval.retriever.retrieve_hybrid_chunks",
            new=AsyncMock(return_value=[fresh]),
        ),
        patch(
            "app.rag.verification.pipeline.orchestrator.verify_claim_nli",
            new=AsyncMock(return_value=reverify),
        ),
        patch(
            "app.rag.verification.integrity.audit_evidence_integrity",
            new=AsyncMock(
                side_effect=lambda chunks: [{**c, "integrity_status": "VERIFIED"} for c in chunks]
            ),
        ),
        patch(
            "app.rag.verification.pipeline.orchestrator.get_collection",
            return_value=_mock_collections(),
        ),
        patch(
            "app.rag.verification.pipeline.retrieval.get_collection",
            return_value=_mock_collections(),
        ),
    ):
        claims = await execute_claim_verification(
            analysis_id_str=ANALYSIS_ID,
            answer="Revocations are fast.",
            chunks=[_fused_chunk("A", 0, "Unrelated background prose here.")],
            evidence_ids=[ObjectId("64ee39d09c6292376e191985")],
            kb_id_str="kb1",
        )
    assert len(claims) == 1
    evidence_ids = [ObjectId("64ee39d09c6292376e191990")] if segment == 1 else []
    assert (claims[0]["state"], claims[0]["evidence_ids"]) == (expected_state, evidence_ids)
    assert ("targeted" in claims[0]["explanation"].lower()) == (segment == 1)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "verdict, claim, segments, expected_state",
    [
        ("SUPPORTED", "Adult admission costs 12 credits.", [1, 2], "SUPPORTED"),
        ("CONTRADICTED", "Adult admission costs 100 credits.", [1], "CONTRADICTED"),
        ("SUPPORTED", "Parking costs 99 credits.", [2], "UNCHECKED"),
        ("SUPPORTED", "Parking costs 99 credits [Segment 1].", [], "UNCHECKED"),
        ("CONTRADICTED", "Adult admission costs 12 credits.", [2], "UNCHECKED"),
        ("NEUTRAL", "Parking costs 99 credits.", [], "NEUTRAL"),
    ],
)
async def test_decisive_verdict_requires_displayed_verifier_citation(
    verdict, claim, segments, expected_state
):
    p1, p2, _ = _no_fused_two_step([claim])
    evidence_ids = [ObjectId(), ObjectId()]
    # Duplicate chunks have stored IDs but the verifier sees only segment 1.
    chunk = _fused_chunk("A", 0, "Adult admission costs 12 credits.")
    with (
        p1,
        p2,
        patch(
            "app.rag.verification.pipeline.orchestrator.batch_verify_claims_nli",
            new=AsyncMock(
                return_value={
                    1: {"verdict": verdict, "supporting_segments": segments, "explanation": ""}
                }
            ),
        ),
        patch(
            "app.rag.verification.pipeline.orchestrator.get_collection",
            return_value=_mock_collections(),
        ),
    ):
        (row,) = await execute_claim_verification(
            analysis_id_str=ANALYSIS_ID,
            answer=claim,
            chunks=[chunk, {**chunk, "chunk_index": 1}],
            evidence_ids=evidence_ids,
        )
    expected_ids = evidence_ids[:1] if expected_state in ("SUPPORTED", "CONTRADICTED") else []
    assert (row["state"], row["evidence_ids"]) == (expected_state, expected_ids)


@pytest.mark.asyncio
async def test_claim_retrieval_budget_caps_hybrid_calls():
    p1, p2, p3 = _no_fused_two_step([f"Claim number {i}." for i in range(5)])
    hybrid_mock = AsyncMock(return_value=[])
    with (
        p1,
        p2,
        p3,
        patch("app.rag.retrieval.retriever.retrieve_hybrid_chunks", new=hybrid_mock),
        patch(
            "app.rag.verification.pipeline.orchestrator.get_collection",
            return_value=_mock_collections(),
        ),
    ):
        claims = await execute_claim_verification(
            analysis_id_str=ANALYSIS_ID,
            answer="Five neutral claims here.",
            chunks=[_fused_chunk("A", 0, "Some unrelated context text.")],
            evidence_ids=[ObjectId("64ee39d09c6292376e191985")],
            kb_id_str="kb1",
        )
    assert len(claims) == 5
    assert all(c["state"] == "NEUTRAL" for c in claims)
    # Budget is tier-aware (tier_caps override cost_controls.max_claim_retrievals:
    # lean local tier == 2, balanced/cloud == 3) — 5 neutral claims must still
    # be capped, never re-retrieved one-by-one.
    from app.config import get_model_config

    expected_budget = get_model_config().tier_caps()["max_claim_retrievals"]
    assert hybrid_mock.await_count == expected_budget
    assert hybrid_mock.await_count < len(claims)


@pytest.mark.asyncio
async def test_contradicted_claims_are_never_re_retrieved():
    p1 = patch(
        "app.rag.verification.pipeline.orchestrator.fused_decompose_verify",
        new=AsyncMock(return_value=None),
    )
    p2 = patch(
        "app.rag.verification.pipeline.orchestrator.decompose_answer_to_claims",
        new=AsyncMock(return_value=["Adult admission costs 100 credits."]),
    )
    p3 = patch(
        "app.rag.verification.pipeline.orchestrator.batch_verify_claims_nli",
        new=AsyncMock(
            return_value={
                1: {"verdict": "CONTRADICTED", "supporting_segments": [1], "explanation": "No"}
            }
        ),
    )
    hybrid_mock = AsyncMock(return_value=[])
    with (
        p1,
        p2,
        p3,
        patch("app.rag.retrieval.retriever.retrieve_hybrid_chunks", new=hybrid_mock),
        patch(
            "app.rag.verification.pipeline.orchestrator.get_collection",
            return_value=_mock_collections(),
        ),
    ):
        claims = await execute_claim_verification(
            analysis_id_str=ANALYSIS_ID,
            answer="Adult admission costs 100 credits.",
            chunks=[_fused_chunk("A", 0, "Adult admission costs 12 credits.")],
            evidence_ids=[ObjectId("64ee39d09c6292376e191985")],
            kb_id_str="kb1",
        )
    assert claims[0]["state"] == "CONTRADICTED"
    hybrid_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_no_kb_id_skips_claim_retrieval_entirely():
    p1, p2, p3 = _no_fused_two_step(["Revocations are fast."])
    hybrid_mock = AsyncMock(return_value=[])
    with (
        p1,
        p2,
        p3,
        patch("app.rag.retrieval.retriever.retrieve_hybrid_chunks", new=hybrid_mock),
        patch(
            "app.rag.verification.pipeline.orchestrator.get_collection",
            return_value=_mock_collections(),
        ),
    ):
        claims = await execute_claim_verification(
            analysis_id_str=ANALYSIS_ID,
            answer="Revocations are fast.",
            chunks=[_fused_chunk("A", 0, "Unrelated background prose here.")],
            evidence_ids=[ObjectId("64ee39d09c6292376e191985")],
        )
    assert claims[0]["state"] == "NEUTRAL"
    hybrid_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_inline_answer_citations_augment_verified_evidence_ids():
    """Inline citations can augment, but not replace, a verifier's evidence."""
    p1 = patch(
        "app.rag.verification.pipeline.orchestrator.fused_decompose_verify",
        new=AsyncMock(return_value=None),
    )
    p2 = patch(
        "app.rag.verification.pipeline.orchestrator.decompose_answer_to_claims",
        new=AsyncMock(return_value=["Revocations are fast [Segment 1]."]),
    )
    p3 = patch(
        "app.rag.verification.pipeline.orchestrator.batch_verify_claims_nli",
        new=AsyncMock(
            return_value={
                1: {"verdict": "SUPPORTED", "supporting_segments": [2], "explanation": "Ok"}
            }
        ),
    )
    evidence_ids = [ObjectId(), ObjectId()]
    with (
        p1,
        p2,
        p3,
        patch(
            "app.rag.verification.pipeline.orchestrator.get_collection",
            return_value=_mock_collections(),
        ),
    ):
        claims = await execute_claim_verification(
            analysis_id_str=ANALYSIS_ID,
            answer="Revocations are fast [Segment 1].",
            chunks=[
                _fused_chunk("A", 0, "Most revocations take less than a day."),
                _fused_chunk("B", 0, "Revocations are fast, processed quickly."),
            ],
            evidence_ids=evidence_ids,
        )
    assert claims[0]["state"] == "SUPPORTED"
    assert claims[0]["evidence_ids"] == [evidence_ids[1], evidence_ids[0]]


def test_dead_reliability_weights_removed_from_models_yaml():
    import os

    config_path = os.path.join(os.path.dirname(__file__), "..", "config", "models.yaml")
    with open(config_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    for dead_key in (
        "citation_correctness_weight",
        "evidence_coverage_weight",
        "source_integrity_weight",
    ):
        assert dead_key not in data.get("reliability", {}), f"dead config: {dead_key}"


# ── Evidence persistence: one round-trip, not one per chunk ───────────────────


@pytest.mark.asyncio
async def test_evidence_persistence_uses_one_query_not_one_per_chunk():
    """The already-persisted lookup must not be an N+1.

    It used to run `find_one` once per chunk. With `max_claim_retrievals`
    chunks per claim and up to `max_verification_claims` claims, that was
    dozens of MongoDB round-trips per analysis.
    """
    from app.rag.verification.pipeline.retrieval import _persist_claim_evidence

    coll = _mock_collections()
    with (
        patch(
            "app.rag.verification.pipeline.retrieval.get_collection",
            return_value=coll,
        ),
        patch(
            "app.rag.verification.pipeline.retrieval.integrity_mod.audit_evidence_integrity",
            new=AsyncMock(
                side_effect=lambda chunks: [{**c, "integrity_status": "VERIFIED"} for c in chunks]
            ),
        ),
    ):
        await _persist_claim_evidence(
            analysis_id=ObjectId(ANALYSIS_ID),
            user_id_str="64ee39d09c6292376e191981",
            chunks=[
                _fused_chunk("A", 0, "first evidence text"),
                _fused_chunk("B", 1, "second evidence text"),
                _fused_chunk("C", 2, "third evidence text"),
            ],
        )

    assert coll.find.call_count == 1, f"expected one lookup, got {coll.find.call_count}"
    coll.find_one.assert_not_called()


@pytest.mark.asyncio
async def test_evidence_persistence_reuses_existing_rows():
    """An already-persisted chunk must be linked, not inserted again."""
    from app.rag.verification.pipeline.retrieval import _persist_claim_evidence

    existing_id = ObjectId("64ee39d09c6292376e1919aa")
    existing_doc = {
        "_id": existing_id,
        "document_id": ObjectId("64ee39d09c6292376e19198A"),
        "text": "first evidence text",
    }
    coll = _mock_collections()
    coll.find = MagicMock(return_value=_AsyncCursor([existing_doc]))
    with (
        patch(
            "app.rag.verification.pipeline.retrieval.get_collection",
            return_value=coll,
        ),
        patch(
            "app.rag.verification.pipeline.retrieval.integrity_mod.audit_evidence_integrity",
            new=AsyncMock(
                side_effect=lambda chunks: [{**c, "integrity_status": "VERIFIED"} for c in chunks]
            ),
        ),
    ):
        pairs = await _persist_claim_evidence(
            analysis_id=ObjectId(ANALYSIS_ID),
            user_id_str="64ee39d09c6292376e191981",
            chunks=[
                _fused_chunk("A", 0, "first evidence text"),
                _fused_chunk("B", 1, "second evidence text"),
            ],
        )

    linked = {chunk["text"]: evid for chunk, evid in pairs}
    assert linked["first evidence text"] == existing_id
    # The chunk that was NOT persisted yet is inserted.
    assert linked["second evidence text"] != existing_id
    coll.insert_many.assert_called_once()
