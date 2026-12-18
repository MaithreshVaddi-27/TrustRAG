"""
CiteLatch — LangGraph agent state definition.

Centralizes the AgentState TypedDict and all graph-level constants so the
workflow nodes remain thin and focused on their single responsibility.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypedDict

from bson import ObjectId

__all__ = [
    "SELF_HEAL_BATCH_SIZE",
    "AgentState",
    "initial_state",
]


# H-BE-5: self-heal re-index batch size. A 10 k-chunk heal embeds + upserts in
# slices of this many chunks so peak RAM stays flat regardless of KB size.
SELF_HEAL_BATCH_SIZE = 128


class AgentState(TypedDict):
    """Mutable state carried through every LangGraph node."""

    analysis_id: str
    user_id: str | None
    kb_id: str
    query: str
    current_query: str  # Search terms only. Rewrites may omit constraints from query.
    answer: str | None
    chunks: list[dict[str, Any]]
    evidence_ids: list[ObjectId]
    claims: list[dict[str, Any]]
    retrieval_rank_snapshot: dict[str, Any] | None
    segment_provenance: list[dict[str, Any]]
    attempts: int
    verdict_status: str  # "PASS" | "FAIL"
    last_regeneration_fingerprint: str | None
    recovery_strategy: str | None  # "query_rewrite" | "re_retrieve" | "regenerate" | None
    reliability_score: float | None
    diagnosis_type: str | None
    diagnosis_failures: list[str]
    web_search_enabled: bool
    web_search_provider: str  # accepted for API compat; grounding is Tavily-only
    reference_time: datetime | None
    llm_provider: str | None
    llm_model: str | None
    verification_provider: str | None
    verification_model: str | None
    node_errors: list[dict[str, Any]]
    # Recovery budget tracking
    recovery_tokens_used: int
    recovery_latency_ms: int
    # Wall-clock deadline for the WHOLE analysis (audit L-1), not just the
    # recovery node. Set once in execute_agentic_rag_flow from
    # `cost_controls.max_analysis_seconds`; None disables the bound.
    analysis_deadline_monotonic: float | None
    # Cumulative wall-clock spent in retrieval+generation+verification, so the
    # trace can report where the time actually went.
    analysis_elapsed_ms: int
    # Snapshot of the last completed verification, kept by the recovery node so
    # a run that ends after a recovery round still reports the verdict it
    # earned instead of one recomputed from cleared state.
    verification_snapshot: dict[str, Any] | None
    token_usage: dict[str, Any] | None
    # Where the recovery node wants the graph to go next: "retrieve" (another
    # round) or "end" (terminate). The recovery node owns the recovery budget,
    # so it records the decision in the state — a conditional-edge router
    # cannot, because LangGraph does not propagate state mutations made inside
    # a routing function.
    recovery_next: str | None


def initial_state(
    *,
    analysis_id_str: str,
    kb_id_str: str,
    query: str,
    user_id_str: str | None = None,
    web_search_enabled: bool = False,
    web_search_provider: str = "both",
    llm_provider: str | None = None,
    llm_model: str | None = None,
    verification_provider: str | None = None,
    verification_model: str | None = None,
    reference_time: datetime | None = None,
    analysis_deadline_monotonic: float | None = None,
) -> AgentState:
    """Build a fresh AgentState for a new analysis run."""
    return AgentState(
        analysis_id=analysis_id_str,
        user_id=user_id_str,
        kb_id=kb_id_str,
        query=query,
        current_query=query,
        answer=None,
        chunks=[],
        evidence_ids=[],
        claims=[],
        retrieval_rank_snapshot=None,
        segment_provenance=[],
        attempts=0,
        verdict_status="FAIL",
        last_regeneration_fingerprint=None,
        recovery_strategy=None,
        reliability_score=None,
        diagnosis_type=None,
        diagnosis_failures=[],
        web_search_enabled=web_search_enabled,
        web_search_provider=web_search_provider,
        reference_time=reference_time,
        llm_provider=llm_provider,
        llm_model=llm_model,
        verification_provider=verification_provider,
        verification_model=verification_model,
        node_errors=[],
        recovery_tokens_used=0,
        recovery_latency_ms=0,
        analysis_elapsed_ms=0,
        analysis_deadline_monotonic=analysis_deadline_monotonic,
        verification_snapshot=None,
        token_usage=None,
        recovery_next=None,
    )
