"""
CiteLatch — Claim verification pipeline: orchestration.

Main orchestrator for decompose → batch-verify → individual-fallback flow,
plus claim retrieval and persistence. Coordinates the pipeline sub-modules:

- ``decomposition`` — answer claim decomposition
- ``nli`` — single + batch + fused NLI verification
- ``retrieval`` — targeted claim evidence retrieval & persistence
- ``metrics`` — NLI batch-failure counters
"""

from __future__ import annotations

import asyncio
import inspect
import re
import time
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pydantic import ValidationError

from app.config import get_model_config
from app.llm.llm_ledger import nli_fallback_exhausted, record_nli_fallback_call
from app.llm.local_llm import is_reasoning_model, is_small_model
from app.observability.logging import get_logger
from app.persistence.mongodb import Collections
from app.persistence.mongodb import get_collection as _mongodb_get_collection
from app.rag.generation.context import extract_citations, format_evidence
from app.rag.generation.prompt import neutralize_prompt_fences
from app.rag.ingestion.text.stemming import stem_word
from app.rag.verification.coercion import reconcile_verdict_with_explanation
from app.rag.verification.meta import (
    _filter_degenerate_claims,
    _fused_claims_cover_answer,
    _is_meta_claim,
)
from app.rag.verification.pipeline.infra import _chunk_identity
from app.rag.verification.pipeline.metrics import get_nli_metrics
from app.rag.verification.pipeline.retrieval import (
    _persist_claim_evidence,
    retrieve_evidence_for_claim,
)
from app.rag.verification.triple import extract_claim_triple_heuristic
from app.rag.verification.verdict import is_refusal_answer


def _shim_or(name, default):
    """Resolve `name` from the `app.rag.verification.verifier` shim if present,
    otherwise fall back to `default`. This lets tests patch
    `app.rag.verification.verifier.<name>` and have the orchestrator honor it."""
    import sys

    shim = sys.modules.get("app.rag.verification.verifier")
    if shim is not None and hasattr(shim, name):
        return getattr(shim, name)
    return default


# Module-level `get_collection` so tests can patch
# `app.rag.verification.pipeline.orchestrator.get_collection` and have the
# orchestrator honor the mock (it reads the name at call time).
get_collection = _mongodb_get_collection
_ORIGINAL_GET_COLLECTION = get_collection


def _get_collection(name):
    # Three places can carry a mock, and all three are honoured: this
    # module's own global, the verifier shim, and the live MongoDB module.
    # Prefer this module's global when it has been replaced, then the shim,
    # then the live function.
    if get_collection is not _ORIGINAL_GET_COLLECTION:
        return get_collection(name)
    return _shim_or("get_collection", get_collection)(name)


def fused_decompose_verify(*args, **kwargs):
    from app.rag.verification.pipeline.nli import fused_decompose_verify as _real

    return _shim_or("fused_decompose_verify", _real)(*args, **kwargs)


def verify_claim_nli(*args, **kwargs):
    from app.rag.verification.pipeline.nli import verify_claim_nli as _real

    return _shim_or("verify_claim_nli", _real)(*args, **kwargs)


def batch_verify_claims_nli(*args, **kwargs):
    from app.rag.verification.pipeline.nli import batch_verify_claims_nli as _real

    return _shim_or("batch_verify_claims_nli", _real)(*args, **kwargs)


def decompose_answer_to_claims(*args, **kwargs):
    from app.rag.verification.pipeline.decomposition import decompose_answer_to_claims as _real

    return _shim_or("decompose_answer_to_claims", _real)(*args, **kwargs)


def _is_small(provider: str | None, model: str | None) -> bool:
    """Wrapper for is_small_model to keep the verifier module's re-export stable."""
    return is_small_model(model, provider)


logger = get_logger(__name__)

__all__ = [
    "UNCHECKED_CLAIM_STATE",
    "_await_nli_call",
    "_is_small",
    "_nli_timeout_seconds",
    "_structured_verifier",
    "batch_verify_claims_nli",
    "decompose_answer_to_claims",
    "execute_claim_verification",
    "fused_decompose_verify",
    "get_nli_metrics",
    "is_refusal_answer",
    "verify_claim_nli",
]

# ─── Sentinel ─────────────────────────────────────────────────────────────────
UNCHECKED_CLAIM_STATE = "UNCHECKED"

# ─── Per-call NLI timeout ────────────────────────────────────────────────────
NLI_PER_CALL_TIMEOUT_SECONDS = 90

_CLOUD_PROVIDERS = frozenset({"gemini"})


def _nli_timeout_seconds() -> int:
    """Per-call NLI budget, scaled by provider."""
    try:
        cfg = get_model_config()
        from app.config import normalize_provider

        if normalize_provider(cfg.verification_provider) in _CLOUD_PROVIDERS:
            configured = int(getattr(cfg, "llm_timeout_seconds", 0) or 0)
            if configured > NLI_PER_CALL_TIMEOUT_SECONDS:
                return configured
    except Exception:
        logger.debug("NLI timeout: falling back to default", exc_info=True)
    return NLI_PER_CALL_TIMEOUT_SECONDS


async def _await_nli_call(coro, *, what: str):
    """Await one NLI LLM call with a per-call timeout."""
    import asyncio

    timeout_s = _nli_timeout_seconds()
    try:
        return await asyncio.wait_for(coro, timeout=timeout_s)
    except TimeoutError:
        logger.warning("NLI call timed out", what=what, timeout_s=timeout_s)
        raise


def _structured_verifier(
    model_obj: Any,
    provider: str | None,
    schema: type,
    cap: dict[str, Any],
):
    """Build the structured-output verifier for the active provider."""
    from app.config import get_model_config

    norm = (provider or get_model_config().verification_provider or "").strip().lower()

    if norm in ("gemini", "google_genai"):
        return _apply_cap_via_model_copy(model_obj, cap).with_structured_output(schema)

    return model_obj.with_structured_output(schema, **cap)


def _apply_cap_via_model_copy(model_obj: Any, cap: dict[str, Any]) -> Any:
    """Return a copy of `model_obj` with output-cap fields applied."""
    if not cap:
        return model_obj
    fields = getattr(type(model_obj), "model_fields", None)
    if not fields:
        return model_obj
    applicable = {k: v for k, v in cap.items() if k in fields}
    if not applicable:
        return model_obj
    try:
        return model_obj.model_copy(update=applicable)
    except Exception:
        logger.debug("model_copy cap application failed", exc_info=True)
        return model_obj


def _dedupe_claims_and_map(
    claims_texts: list[str],
    results_map: dict[int, dict[str, Any]] | None = None,
) -> tuple[list[str], dict[int, dict[str, Any]]]:
    """Deduplicate normalized claims in order while preserving aligned NLI results."""
    seen: set[str] = set()
    deduped: list[str] = []
    remapped: dict[int, dict[str, Any]] = {}
    for idx, claim in enumerate(claims_texts, start=1):
        norm = re.sub(r"\s+", " ", claim.strip().rstrip(".")).lower()
        if not norm or norm in seen:
            continue
        seen.add(norm)
        new_pos = len(deduped) + 1
        deduped.append(claim)
        if results_map is not None and idx in results_map:
            remapped[new_pos] = results_map[idx]
    return deduped, remapped


# Check explicit numeric durations against verifier citations before adding
# generator references. A matching duration alone never establishes support.
_DURATION = re.compile(
    r"(?<![\w.])(\d+(?:\.\d+)?)[\s-]+(second|minute|hour|day|week|month|year)s?\b",
)


def _durations(text: str) -> set[tuple[str, str]]:
    return set(_DURATION.findall(text.lower()))


def _splices_evidence_sentences(claim: str, evidence: list[str]) -> bool:
    """Detect near-verbatim claims that join different rules at a shared phrase."""

    def words(text: str) -> list[str]:
        return [stem_word(w) for w in re.findall(r"\w+", text.casefold())]

    tokens = words(re.sub(r"\[Segment\s+\d+\]", "", claim))
    # Two overlapping trigrams are the shortest possible splice.
    if len(tokens) < 4:
        return False
    needed = set(zip(tokens, tokens[1:], tokens[2:], strict=False))
    vocabulary = set(tokens)
    for passage in evidence:
        for sentence in re.split(r"[.!?;]\s+|\n+", passage):
            source = words(sentence)
            if vocabulary.issubset(source):
                return False
            needed.difference_update(zip(source, source[1:], source[2:], strict=False))
    return not needed


# ─── Main orchestrator ──────────────────────────────────────────────────────


async def execute_claim_verification(
    analysis_id_str: str,
    answer: str,
    chunks: list[dict[str, Any]],
    evidence_ids: list[ObjectId],
    user_id_str: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    attempt: int = 0,
    kb_id_str: str | None = None,
    query: str | None = None,
    reference_time: datetime | None = None,
    timings_out: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """
    Decompose answer, execute NLI verifications, and save claims to MongoDB.

    Uses batch verification to minimize API calls and prevent rate limiting (429).
    """
    analysis_id = ObjectId(analysis_id_str)
    claims_coll = _get_collection(Collections.CLAIMS)

    cfg = get_model_config()
    caps = cfg.tier_caps(provider)
    max_claims = caps["max_verification_claims"]
    context_str, context_chunk_indices, bodies = format_evidence(chunks, provider=provider)

    claims_texts: list[str] = []
    results_map: dict[int, dict[str, Any]] = {}
    decomposition_ms = 0
    claim_retrieval_ms = 0
    nli_ms = 0

    def _flush_timings() -> None:
        if timings_out is not None:
            timings_out.update(
                {
                    "decomposition_ms": decomposition_ms,
                    "claim_retrieval_ms": claim_retrieval_ms,
                    "nli_ms": nli_ms,
                }
            )

    # 0. Fused fast path
    fused_enabled = bool(getattr(cfg, "fused_decompose_verify", True))
    if (
        fused_enabled
        and answer
        and not is_refusal_answer(answer)
        and not is_reasoning_model(model)
        and not is_small_model(model, provider)
    ):
        fused_started = time.monotonic()
        try:
            fused_items = await _await_nli_call(
                fused_decompose_verify(
                    answer, chunks, provider=provider, model=model, context_str=context_str
                ),
                what="fused_decompose_verify",
            )
        except TimeoutError:
            fused_items = None
        fused_elapsed = int((time.monotonic() - fused_started) * 1000)
        if fused_items is not None:
            fused_items = [
                it for it in fused_items if it.get("claim") and not _is_meta_claim(it["claim"])
            ]
            if fused_items:
                fused_claims = [it["claim"] for it in fused_items]
                raw_results_map = {
                    i + 1: {
                        "verdict": it["verdict"],
                        "supporting_segments": it["supporting_segments"],
                        "explanation": it["explanation"],
                    }
                    for i, it in enumerate(fused_items)
                }
                fused_claims, remapped_results = _dedupe_claims_and_map(
                    fused_claims, raw_results_map
                )
                if len(fused_claims) > max_claims:
                    fused_claims = fused_claims[:max_claims]
                    remapped_results = {
                        i: remapped_results[i]
                        for i in range(1, len(fused_claims) + 1)
                        if i in remapped_results
                    }
                if not _fused_claims_cover_answer(answer, fused_claims):
                    logger.warning(
                        "Fused verification omitted answer content; using two-step verification"
                    )
                    decomposition_ms += fused_elapsed
                else:
                    claims_texts = fused_claims
                    results_map = remapped_results
                    decomposition_ms += fused_elapsed // 2
                    nli_ms += fused_elapsed - (fused_elapsed // 2)
            else:
                decomposition_ms += fused_elapsed
        else:
            decomposition_ms += fused_elapsed

    if not results_map:
        # 1. Classic two-step path
        decomp_started = time.monotonic()
        try:
            claims_texts = await _await_nli_call(
                decompose_answer_to_claims(answer, provider=provider, model=model),
                what="decompose_answer_to_claims",
            )
        except TimeoutError:
            claims_texts = [answer] if answer and answer.strip() else []
        decomposition_ms += int((time.monotonic() - decomp_started) * 1000)
        claims_texts = [c for c in claims_texts if not _is_meta_claim(c)]
        claims_texts = _filter_degenerate_claims(claims_texts)
        # A single extracted fact must not stand in for a multi-sentence answer.
        single_claim_fallback = len(claims_texts) == 1 and (
            len(claims_texts[0]) > 400 or not _fused_claims_cover_answer(answer, claims_texts)
        )
        if (not claims_texts or single_claim_fallback) and answer and not is_refusal_answer(answer):
            parts = [
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+", answer)
                if s.strip() and not _is_meta_claim(s)
            ]
            if not claims_texts or len(parts) > 1:
                claims_texts = _filter_degenerate_claims(parts)
        if not claims_texts:
            _flush_timings()
            return []

        claims_texts, _ = _dedupe_claims_and_map(claims_texts)

        if len(claims_texts) > max_claims:
            claims_texts = claims_texts[:max_claims]

        # 2. Execute verification (batch first)
        batch_kwargs = {"provider": provider, "model": model, "context_str": context_str}
        batch_started = time.monotonic()
        try:
            results_map = await _await_nli_call(
                batch_verify_claims_nli(claims_texts, chunks, **batch_kwargs),
                what="batch_verify_claims_nli",
            )
        except ValidationError:
            # Repeating the same zero-temperature malformed batch wastes the fallback budget.
            logger.warning("Invalid batch verdict schema, falling back to individual checks")
        except Exception:
            logger.warning("Batch verification failed, retrying once before individual fallback")
            try:
                results_map = await _await_nli_call(
                    batch_verify_claims_nli(claims_texts, chunks, **batch_kwargs),
                    what="batch_verify_claims_nli(retry)",
                )
            except Exception:
                logger.warning("Batch verification retry failed, falling back to individual checks")
        nli_ms += int((time.monotonic() - batch_started) * 1000)
        # A partial batch can cite a claim number instead of a displayed segment.
        # Leave only those rows for the existing budgeted individual fallback.
        if len(claims_texts) > 1:
            for position, row in list(results_map.items()):
                if not isinstance(row, dict) or row.get("verdict") not in (
                    "SUPPORTED",
                    "CONTRADICTED",
                ):
                    continue
                if not any(
                    isinstance(n, int) and 1 <= n <= len(context_chunk_indices)
                    for n in row.get("supporting_segments") or []
                ):
                    logger.warning("Batch verdict lacks a displayed citation", claim_id=position)
                    del results_map[position]

    # 2b. Targeted retrieval for NEUTRAL claims
    claim_evidence_ids: dict[int, list[ObjectId]] = {}
    evidence_text = {
        evidence_ids[idx]: neutralize_prompt_fences(body)
        for idx, body in zip(context_chunk_indices, bodies, strict=True)
        if idx < len(evidence_ids)
    }
    if kb_id_str:
        neutral_positions = [
            i
            for i in range(1, len(claims_texts) + 1)
            if str(results_map.get(i, {}).get("verdict", "")).upper() == "NEUTRAL"
        ]
        retrieval_budget = min(max(0, caps["max_claim_retrievals"]), len(neutral_positions))
        if retrieval_budget:
            seen_keys = {_chunk_identity(c) for c in chunks}
            claim_top_k = int(cfg.claim_retrieval_top_k or 5)
            target_positions = neutral_positions[:retrieval_budget]

            claim_ref_time: datetime | None = reference_time
            if claim_ref_time is None and query and getattr(cfg, "router_enabled", True):
                try:
                    from app.rag.agent.router import route_query

                    claim_ref_time = route_query(query).reference_time
                except Exception:
                    claim_ref_time = None

            retrieve_sig = inspect.signature(retrieve_evidence_for_claim)
            accepts_ref = "reference_time" in retrieve_sig.parameters or any(
                p.kind is inspect.Parameter.VAR_KEYWORD for p in retrieve_sig.parameters.values()
            )

            async def _fetch_claim_chunks(pos: int) -> list[dict[str, Any]]:
                try:
                    call_kwargs: dict[str, Any] = {"top_k": claim_top_k}
                    if claim_ref_time is not None and accepts_ref:
                        call_kwargs["reference_time"] = claim_ref_time
                    fetched: list[dict[str, Any]] = await _await_nli_call(
                        retrieve_evidence_for_claim(
                            claims_texts[pos - 1], kb_id_str, seen_keys, **call_kwargs
                        ),
                        what="retrieve_evidence_for_claim",
                    )
                    return fetched
                except TimeoutError:
                    return []

            retr_started = time.monotonic()
            fetched_lists = await asyncio.gather(
                *(_fetch_claim_chunks(pos) for pos in target_positions)
            )
            claim_retrieval_ms += int((time.monotonic() - retr_started) * 1000)
            for position, candidates in zip(target_positions, fetched_lists, strict=True):
                claim_text = claims_texts[position - 1]
                fresh = [c for c in candidates if _chunk_identity(c) not in seen_keys]
                if not fresh:
                    continue
                seen_keys.update(_chunk_identity(c) for c in fresh)
                persist_started = time.monotonic()
                pairs = await _persist_claim_evidence(analysis_id, user_id_str, fresh)
                claim_retrieval_ms += int((time.monotonic() - persist_started) * 1000)
                if not pairs:
                    continue
                mini_chunks = [chunk for chunk, _ in pairs]
                mini_str, mini_indices, mini_bodies = format_evidence(
                    mini_chunks, provider=provider
                )
                re_nli_started = time.monotonic()
                try:
                    re_res = await _await_nli_call(
                        verify_claim_nli(
                            claim_text,
                            mini_chunks,
                            provider=provider,
                            model=model,
                            context_str=mini_str,
                        ),
                        what="verify_claim_nli(targeted)",
                    )
                except TimeoutError:
                    nli_ms += int((time.monotonic() - re_nli_started) * 1000)
                    continue
                nli_ms += int((time.monotonic() - re_nli_started) * 1000)
                re_verdict = str(re_res.get("verdict", "")).upper()
                if re_verdict in ("SUPPORTED", "CONTRADICTED"):
                    mapped: list[ObjectId] = []
                    for idx in re_res.get("supporting_segments", []):
                        if isinstance(idx, int) and 0 < idx <= len(mini_indices):
                            mini_pos = mini_indices[idx - 1]
                            if 0 <= mini_pos < len(pairs):
                                _, eid = pairs[mini_pos]
                                mapped.append(eid)
                                evidence_text[eid] = neutralize_prompt_fences(mini_bodies[idx - 1])
                    if not mapped:
                        continue
                    results_map[position] = {
                        "verdict": re_res.get("verdict", "NEUTRAL"),
                        "supporting_segments": [],
                        "explanation": f"{re_res.get('explanation', '')} [targeted retrieval]",
                    }
                    claim_evidence_ids[position] = mapped

    # 3. Process each claim and persist
    fallback_budget = max(0, int(cfg.max_individual_nli_fallback or 0))
    # The per-round cap above is not the whole story: a run that recovers
    # twice could otherwise make the per-claim fallback three times over.
    # The ledger carries the whole-analysis ceiling, and it is the one that
    # stops the loop.
    if nli_fallback_exhausted():
        fallback_budget = 0
    try:
        _threshold = float(getattr(cfg, "maximum_contradiction_rate", 0.2) or 0.2)
        _contra = sum(
            1 for _r in results_map.values() if str(_r.get("verdict", "")).upper() == "CONTRADICTED"
        )
        if _contra and len(claims_texts) and (_contra / max(1, len(claims_texts))) > _threshold:
            fallback_budget = 0
    except Exception:
        logger.debug("Contradiction early-exit check skipped", exc_info=True)

    claim_docs = []
    for i, text in enumerate(claims_texts, start=1):
        if i in results_map:
            nli_res = results_map[i]
        elif fallback_budget > 0:
            fallback_budget -= 1
            fb_started = time.monotonic()
            try:
                nli_res = await _await_nli_call(
                    verify_claim_nli(
                        text,
                        chunks,
                        provider=provider,
                        model=model,
                        context_str=context_str,
                    ),
                    what="verify_claim_nli(fallback)",
                )
                record_nli_fallback_call()
            except TimeoutError:
                nli_res = {
                    "verdict": UNCHECKED_CLAIM_STATE,
                    "supporting_segments": [],
                    "explanation": (
                        f"Verification skipped: per-call NLI timeout "
                        f"({NLI_PER_CALL_TIMEOUT_SECONDS}s)."
                    ),
                }
            finally:
                nli_ms += int((time.monotonic() - fb_started) * 1000)
        else:
            nli_res = {
                "verdict": UNCHECKED_CLAIM_STATE,
                "supporting_segments": [],
                "explanation": (
                    "Verification skipped: batch NLI unavailable and the "
                    "per-claim fallback budget is exhausted."
                ),
            }

        raw_segments = nli_res.get("supporting_segments", []) if isinstance(nli_res, dict) else []
        if not isinstance(nli_res, dict):
            # The verifier returned nothing usable. That is an unknown, not a
            # claim the evidence failed to support — and it must not take the
            # whole run down with it.
            nli_res = {
                "verdict": UNCHECKED_CLAIM_STATE,
                "supporting_segments": [],
                "explanation": ("Verification skipped: the verifier returned no usable verdict."),
            }
        supporting_evidence_ids = []
        for idx in raw_segments:
            if not isinstance(idx, int) or not 0 < idx <= len(context_chunk_indices):
                continue
            chunk_idx = context_chunk_indices[idx - 1]
            if 0 <= chunk_idx < len(evidence_ids):
                supporting_evidence_ids.append(evidence_ids[chunk_idx])

        for extra_id in claim_evidence_ids.get(i, []):
            if extra_id not in supporting_evidence_ids:
                supporting_evidence_ids.append(extra_id)

        state = reconcile_verdict_with_explanation(
            nli_res.get("verdict", "NEUTRAL"),
            nli_res.get("explanation", ""),
        )
        explanation = nli_res.get("explanation", "")
        if state in ("SUPPORTED", "CONTRADICTED") and not supporting_evidence_ids:
            # A generator citation is not a substitute for the verifier's evidence.
            state = UNCHECKED_CLAIM_STATE
            explanation = "No verifier citation matched the displayed evidence."

        if state == "SUPPORTED" and (missing := _durations(text)):
            for eid in supporting_evidence_ids:
                missing.difference_update(_durations(evidence_text.get(eid, "")))
            if missing:
                state = UNCHECKED_CLAIM_STATE
                explanation = "The cited evidence does not explicitly verify the claimed duration."
                supporting_evidence_ids = []

        if state == "SUPPORTED" and _splices_evidence_sentences(
            text, [evidence_text.get(eid, "") for eid in supporting_evidence_ids]
        ):
            state = UNCHECKED_CLAIM_STATE
            explanation = "The cited sentences do not establish the combined claim."
            supporting_evidence_ids = []

        if state in ("SUPPORTED", "CONTRADICTED", "NEUTRAL"):
            for cited_num in extract_citations(text):
                if 1 <= cited_num <= len(context_chunk_indices):
                    chunk_idx = context_chunk_indices[cited_num - 1]
                    if 0 <= chunk_idx < len(evidence_ids):
                        cited_id = evidence_ids[chunk_idx]
                        if cited_id not in supporting_evidence_ids:
                            supporting_evidence_ids.append(cited_id)

        subj, pred, obj = extract_claim_triple_heuristic(text)
        claim_doc = {
            "analysis_id": analysis_id,
            "user_id": ObjectId(user_id_str) if user_id_str else None,
            "text": text,
            "subject": subj,
            "predicate": pred,
            "object": obj,
            "state": state,
            "explanation": explanation,
            "evidence_ids": supporting_evidence_ids,
            "attempt": attempt,
            "created_at": datetime.now(UTC),
        }
        claim_docs.append(claim_doc)

    if claim_docs:
        if attempt > 0 and hasattr(claims_coll, "delete_many"):
            try:
                del_res = claims_coll.delete_many(
                    {"analysis_id": analysis_id, "attempt": {"$lt": attempt}}
                )
                if inspect.isawaitable(del_res):
                    await del_res
            except Exception:
                logger.debug("Prior-attempt claim cleanup skipped", exc_info=True)
        try:
            insert_res = await claims_coll.insert_many(claim_docs)
            for doc, inserted_id in zip(claim_docs, insert_res.inserted_ids, strict=False):
                doc["_id"] = inserted_id
        except TypeError:
            for doc in claim_docs:
                res = await claims_coll.insert_one(doc)
                doc["_id"] = res.inserted_id

    _flush_timings()
    return claim_docs
