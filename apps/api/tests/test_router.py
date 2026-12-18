"""
Unit tests for the deterministic query router + fan-out merge.

Router contract (no LLM anywhere on this path):
- SIMPLE: today's single hybrid call, byte-identical kwargs.
- TEMPORAL: single call + explicit reference_time for a year or calendar date.
- COMPARISON: "A vs B" → two parallel retrievals, merged.
- COMPLEX: multi-"?" → deterministic split, capped at max_sub_queries.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId

from app.rag.agent.router import (
    QueryRoute,
    fanout_retrieve,
    merge_fanout_results,
    route_query,
)


def _chunk(id_: str, rrf: float, text: str = "evidence text") -> dict:
    return {"id": id_, "rrf_score": rrf, "text": text}


# ── Classification ───────────────────────────────────────────────────────────


def test_simple_factual_query_takes_todays_path():
    routed = route_query("How long do I have to request a record?")
    assert routed.route == QueryRoute.SIMPLE
    assert routed.sub_queries == ["How long do I have to request a record?"]
    assert routed.reference_time is None


def test_single_question_mark_stays_simple():
    routed = route_query("What is the Pro tier price?")
    assert routed.route == QueryRoute.SIMPLE


def test_temporal_year_sets_reference_time():
    routed = route_query("What was the Pro tier price in 2025?")
    assert routed.route == QueryRoute.TEMPORAL
    assert routed.sub_queries == ["What was the Pro tier price in 2025?"]
    assert routed.reference_time == datetime(2025, 7, 1, tzinfo=UTC)


def test_temporal_keyword_without_year_keeps_caller_time():
    routed = route_query("What is the current Pro tier price?")
    assert routed.route == QueryRoute.TEMPORAL
    assert routed.reference_time is None


def test_comparison_vs_splits_into_two_sub_queries():
    routed = route_query("What is the difference between Pro vs Team storage?")
    assert routed.route == QueryRoute.COMPARISON
    assert routed.sub_queries == ["What is the difference between Pro", "Team storage"]


def test_comparison_difference_between_splits():
    routed = route_query("What is the difference between Pro and Team storage?")
    assert routed.route == QueryRoute.COMPARISON
    assert routed.sub_queries == ["Pro", "Team storage"]


def test_unsubstantiated_comparison_falls_back_to_simple():
    routed = route_query("Compare these plans for me")
    assert routed.route == QueryRoute.SIMPLE
    assert routed.sub_queries == ["Compare these plans for me"]


def test_multi_question_splits_and_caps_sub_queries():
    routed = route_query(
        "What is the token lifetime? How fast are records paid? Where do I send the request? "
        "Is express delivery available?",
        max_sub_queries=3,
    )
    assert routed.route == QueryRoute.COMPLEX
    assert len(routed.sub_queries) == 3
    assert routed.sub_queries[0] == "What is the token lifetime"


# ── Merge ────────────────────────────────────────────────────────────────────


def test_merge_dedupes_by_id_keeping_best_rrf_and_sorts_desc():
    first = [_chunk("a", 0.03), _chunk("b", 0.02)]
    second = [_chunk("b", 0.05), _chunk("c", 0.01)]
    merged = merge_fanout_results([first, second])
    assert [c["id"] for c in merged] == ["b", "a", "c"]
    assert [c["rrf_score"] for c in merged] == [0.05, 0.03, 0.01]
    assert merge_fanout_results([]) == []
    assert merge_fanout_results([[], []]) == []


# ── Fan-out execution ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_fanout_runs_sub_queries_concurrently_and_merges():
    async def fake_hybrid(query, **kwargs):
        return [_chunk(f"hit-{query}", 0.02, text=f"text for {query}")]

    with patch(
        "app.rag.agent.router.retrieve_hybrid_chunks", new=AsyncMock(side_effect=fake_hybrid)
    ):
        merged = await fanout_retrieve(
            ["Pro tier", "Team tier"], {"kb_id": "kb1", "top_k_override": None}
        )
    assert len(merged) == 2
    assert {c["id"] for c in merged} == {"hit-Pro tier", "hit-Team tier"}


@pytest.mark.asyncio
async def test_fanout_degrades_to_healthy_branch_on_partial_outage():
    from app.security.exceptions import RetrievalOutageError

    async def flaky(query, **kwargs):
        if query == "bad side":
            raise RetrievalOutageError("sparse branch down")
        return [_chunk("good-hit", 0.02)]

    with patch("app.rag.agent.router.retrieve_hybrid_chunks", new=AsyncMock(side_effect=flaky)):
        merged = await fanout_retrieve(["bad side", "good side"], {"kb_id": "kb1"})
    assert [c["id"] for c in merged] == ["good-hit"]


@pytest.mark.asyncio
async def test_fanout_total_outage_stays_an_outage():
    from app.security.exceptions import RetrievalOutageError

    with patch(
        "app.rag.agent.router.retrieve_hybrid_chunks",
        new=AsyncMock(side_effect=RetrievalOutageError("all down")),
    ):
        with pytest.raises(RetrievalOutageError):
            await fanout_retrieve(["a side", "b side"], {"kb_id": "kb1"})


# ── Node wiring ──────────────────────────────────────────────────────────────


@patch("app.rag.agent.graph.add_trace_event", AsyncMock())
@patch("app.rag.agent.graph.audit_evidence_integrity", new_callable=AsyncMock)
@patch("app.rag.agent.graph.rerank_candidate_chunks", new_callable=AsyncMock)
@patch("app.rag.agent.router.retrieve_hybrid_chunks", new_callable=AsyncMock)
@patch("app.rag.agent.graph.get_collection")
@pytest.mark.asyncio
async def test_retrieval_node_fans_out_comparison_query(
    mock_collection, mock_retrieve, mock_rerank, mock_audit
):
    from app.rag.agent.graph import retrieval_node

    async def per_side(query, **kwargs):
        return [
            {
                "id": f"chunk-{query}",
                "text": f"segment for {query}",
                "document_id": "64ee39d09c6292376e191981",
                "rrf_score": 0.02,
            }
        ]

    mock_retrieve.side_effect = per_side
    mock_rerank.side_effect = lambda query, chunks, **kw: chunks
    mock_audit.side_effect = lambda chunks: [{**c, "integrity_status": "VERIFIED"} for c in chunks]
    mock_db = MagicMock()
    mock_db.insert_one = AsyncMock(
        return_value=MagicMock(inserted_id=ObjectId("64ee39d09c6292376e191985"))
    )
    mock_collection.return_value = mock_db

    state = {
        "analysis_id": "64ee39d09c6292376e191983",
        "kb_id": "64ee39d09c6292376e191982",
        "query": "Pro vs Team?",
        "current_query": "Pro vs Team?",
        "answer": None,
        "chunks": [],
        "evidence_ids": [],
        "attempts": 0,
        "verdict_status": "FAIL",
        "recovery_strategy": None,
    }
    res = await retrieval_node(state)
    assert mock_retrieve.await_count == 2
    assert len(res["chunks"]) == 2
    assert len(res["evidence_ids"]) == 2


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Which rule applied on 2024-02-29?", datetime(2024, 2, 29, tzinfo=UTC)),
        ("What changed as of 2025-01-15?", datetime(2025, 1, 15, tzinfo=UTC)),
        ("What was valid on 2025-02-29?", None),
        ("Is the maximum payload size 5 megabytes?", None),
        ("Confirm that the default token lifetime is 14 days.", None),
    ],
)
def test_reference_time_respects_calendar_dates(question, expected):
    assert route_query(question).reference_time == expected


@pytest.mark.parametrize(
    ("question", "explicit", "expected"),
    [
        ("What was the default token lifetime in 2025?", None, datetime(2025, 7, 1, tzinfo=UTC)),
        ("What is the current token lifetime?", None, None),
        (
            "What applied in 2025?",
            datetime(2024, 1, 1, tzinfo=UTC),
            datetime(2024, 1, 1, tzinfo=UTC),
        ),
    ],
)
async def test_rewrite_cannot_change_retrieval_date(question, explicit, expected):
    from app.rag.agent.graph import retrieval_node

    state = {
        "analysis_id": str(ObjectId()),
        "kb_id": str(ObjectId()),
        "query": question,
        "current_query": "token lifetime 2026",
        "reference_time": explicit,
        "attempts": 1,
        "recovery_strategy": "query_rewrite",
        "chunks": [],
    }
    with (
        patch("app.rag.agent.graph.add_trace_event", AsyncMock()),
        patch("app.rag.agent.graph.retrieve_hybrid_chunks", AsyncMock(return_value=[])) as retrieve,
    ):
        await retrieval_node(state)
    assert retrieve.await_args.kwargs["query"] == state["current_query"]
    assert retrieve.await_args.kwargs.get("reference_time") == expected
