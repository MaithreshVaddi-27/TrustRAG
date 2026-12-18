"""
CiteLatch — Analysis service: claims and evidence CRUD.

Read operations for claims, evidence, and conflicts across analyses.
"""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime
from typing import Any, cast

from bson import ObjectId

from app.api.v1.schemas.analysis import ClaimResponse, EvidenceResponse
from app.persistence.mongodb import Collections
from app.rag.verification.verdict import extract_content_tokens

# Lazy reference to the analysis_service shim, resolved at call time so tests
# that monkeypatch app.services.analysis_service.get_collection take effect.
# Importing it at module scope would be circular: analysis_service imports this
# module.
_svc_mod = None


def _svc():
    global _svc_mod
    if _svc_mod is None:
        import app.services.analysis_service as _m

        _svc_mod = _m
    return _svc_mod


def _get_collection(name):
    return _svc().get_collection(name)


__all__ = [
    "list_all_user_claims",
    "list_all_user_conflicts",
    "list_all_user_evidence",
    "list_analysis_claims",
    "list_analysis_evidence",
    "list_corpus_conflicts",
]


async def list_analysis_claims(
    analysis_id_str: str, user_id_str: str | None = None, limit: int = 200, skip: int = 0
) -> list[ClaimResponse]:
    """Fetch claims for a single analysis."""
    claims_coll = _get_collection(Collections.CLAIMS)
    query: dict[str, Any] = {"analysis_id": ObjectId(analysis_id_str)}
    cursor = claims_coll.find(query).sort("created_at", -1).skip(skip).limit(min(limit, 200))
    results = []
    async for c in cursor:
        results.append(_serialize_claim(c))
    return results


def _serialize_claim(c: dict[str, Any]) -> ClaimResponse:
    """Serialize a stored claim.

    The canonical serializer lives in ``pipeline.py`` and is re-exported by
    the analysis_service shim. It is the one that knows a Mongo ObjectId
    has to become a string before Pydantic will accept it. This module
    used to carry a second copy that did not, which is why every claim
    with an evidence reference failed validation and the endpoint answered
    500.
    """
    return cast(ClaimResponse, _svc().serialize_claim(c))


async def list_all_user_claims(
    user_id_str: str, limit: int = 200, skip: int = 0
) -> list[ClaimResponse]:
    """Fetch all claims for a user across all analyses."""
    analyses_coll = _get_collection(Collections.ANALYSES)
    user_analyses = (
        await analyses_coll.find({"user_id": ObjectId(user_id_str)}, {"_id": 1})
        .sort("created_at", -1)
        .to_list(1000)
    )
    if not user_analyses:
        return []
    a_ids = [a["_id"] for a in user_analyses]

    claims_coll = _get_collection(Collections.CLAIMS)
    cursor = (
        claims_coll.find({"analysis_id": {"$in": a_ids}})
        .sort("created_at", -1)
        .skip(skip)
        .limit(min(limit, 200))
    )
    results = []
    async for c in cursor:
        results.append(_serialize_claim(c))
    return results


async def list_analysis_evidence(
    analysis_id_str: str, limit: int = 200, skip: int = 0
) -> list[EvidenceResponse]:
    """Fetch evidence for a single analysis."""
    evidence_coll = _get_collection(Collections.EVIDENCE)
    cursor = (
        evidence_coll.find({"analysis_id": ObjectId(analysis_id_str)})
        .sort("_id", 1)
        .skip(skip)
        .limit(min(limit, 200))
    )
    rows = [e async for e in cursor]
    await _fill_document_metadata(rows)
    return [_serialize_evidence(e) for e in rows]


async def _fill_document_metadata(rows: list[dict[str, Any]]) -> None:
    """Fill in the document fields an evidence row does not carry.

    The agent graph used to write a narrower evidence document than the one
    the claim-retrieval path writes, so every run it produced has no
    filename and no scores — the vault could only show a raw ObjectId. The
    writer is fixed, but the rows that are already stored still need the
    names, so they are joined back to their parent document here, in one
    batched lookup per request.
    """
    if not rows:
        return

    doc_ids = list(
        dict.fromkeys(
            row["document_id"]
            for row in rows
            if not row.get("filename") and isinstance(row.get("document_id"), ObjectId)
        )
    )

    if not doc_ids:
        return

    documents_coll = _get_collection(Collections.DOCUMENTS)
    docs_map: dict[str, dict[str, Any]] = {}
    async for doc in documents_coll.find(
        {"_id": {"$in": doc_ids}},
        {"filename": 1, "effective_from": 1, "effective_until": 1},
    ):
        docs_map[str(doc["_id"])] = doc

    if not docs_map:
        return

    for row in rows:
        raw_id = row.get("document_id")
        if not isinstance(raw_id, ObjectId):
            continue
        meta = docs_map.get(str(raw_id))
        if not meta:
            continue
        if not row.get("filename"):
            row["filename"] = meta.get("filename")
        if row.get("effective_from") is None:
            row["effective_from"] = meta.get("effective_from")
        if row.get("effective_until") is None:
            row["effective_until"] = meta.get("effective_until")


def _serialize_evidence(e: dict[str, Any]) -> EvidenceResponse:
    """Serialize a stored evidence chunk.

    The canonical serializer lives in ``pipeline.py``. This module used to
    carry a second copy that dropped ``analysis_id`` and handed the raw
    ObjectId straight to the response model, so every evidence row failed
    validation and the vault answered 500.
    """
    return cast(EvidenceResponse, _svc().serialize_evidence(e))


async def list_all_user_evidence(
    user_id_str: str, limit: int = 200, skip: int = 0
) -> list[EvidenceResponse]:
    """Fetch all evidence for a user across all analyses."""
    analyses_coll = _get_collection(Collections.ANALYSES)
    user_analyses = (
        await analyses_coll.find({"user_id": ObjectId(user_id_str)}, {"_id": 1})
        .sort("created_at", -1)
        .to_list(1000)
    )
    if not user_analyses:
        return []
    a_ids = [a["_id"] for a in user_analyses]

    evidence_coll = _get_collection(Collections.EVIDENCE)
    cursor = (
        evidence_coll.find({"analysis_id": {"$in": a_ids}})
        .sort("created_at", -1)
        .skip(skip)
        .limit(min(limit, 200))
    )
    rows = [e async for e in cursor]
    await _fill_document_metadata(rows)
    return [_serialize_evidence(e) for e in rows]


async def list_all_user_conflicts(
    user_id_str: str, limit: int = 50, skip: int = 0
) -> list[dict[str, Any]]:
    """Fetch all detected conflicts across all analyses for this user."""
    analyses_coll = _get_collection(Collections.ANALYSES)
    user_analyses = (
        await analyses_coll.find({"user_id": ObjectId(user_id_str)}, {"_id": 1, "query": 1})
        .sort("created_at", -1)
        .to_list(1000)
    )
    if not user_analyses:
        return []

    analysis_map = {str(a["_id"]): a.get("query", "") for a in user_analyses}
    a_ids = [a["_id"] for a in user_analyses]

    claims_coll = _get_collection(Collections.CLAIMS)
    evidence_coll = _get_collection(Collections.EVIDENCE)

    # The two sources are merged and re-sorted, so each must supply the FULL
    # skip+limit window — capping at 100 silently emptied pages beyond it.
    per_source = skip + limit
    cursor_claims = (
        claims_coll.find({"analysis_id": {"$in": a_ids}, "state": "CONTRADICTED"})
        .sort("created_at", -1)
        .limit(per_source)
    )
    cursor_evidence = (
        evidence_coll.find(
            # EXTERNAL_UNAUDITED (web evidence, never audited by design) is
            # not an integrity compromise — excluding it keeps this list to
            # genuinely flagged evidence.
            {
                "analysis_id": {"$in": a_ids},
                "integrity_status": {"$nin": ["VERIFIED", "EXTERNAL_UNAUDITED", None]},
            }
        )
        .sort("created_at", -1)
        .limit(per_source)
    )

    claim_docs, evidence_docs = await asyncio.gather(
        cursor_claims.to_list(per_source),
        cursor_evidence.to_list(per_source),
    )

    conflicts = [
        {
            "id": str(c["_id"]),
            "type": "claim_contradiction",
            "title": "Claim Contradicted by Retrieved Evidence",
            "claim": c["text"],
            "explanation": c.get("explanation") or "Evidence contradicts this assertion.",
            "analysis_id": str(c["analysis_id"]),
            "query": analysis_map.get(str(c["analysis_id"]), ""),
            "created_at": c.get("created_at"),
        }
        for c in claim_docs
    ]

    for e in evidence_docs:
        conflicts.append(
            {
                "id": str(e["_id"]),
                "type": "integrity_compromise",
                "title": f"Evidence Integrity Compromised: {e.get('integrity_status')}",
                "claim": (e["text"][:200] + "...")
                if len(e.get("text", "")) > 200
                else e.get("text", ""),
                "explanation": f"Integrity check flagged status: {e.get('integrity_status')}",
                "analysis_id": str(e["analysis_id"]),
                "query": analysis_map.get(str(e["analysis_id"]), ""),
                "created_at": e.get("created_at") if e else None,
            }
        )

    conflicts.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
    return conflicts[skip : skip + limit]


_CORPUS_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_CORPUS_QUANTITY_RE = re.compile(
    r"(?:(?:\$|€|£)\s*\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s*(?:%|days?|hours?|minutes?|seconds?|months?|years?|gb|mb|ms)\b|\b\d[\d,]*(?:\.\d+)?\b)",
    re.IGNORECASE,
)


def _extract_quantities(sentence: str) -> set[str]:
    """Return normalized numeric/unit quantities, excluding bare calendar years."""
    out: set[str] = set()
    for raw in _CORPUS_QUANTITY_RE.findall(sentence):
        norm = re.sub(r"[\s,]+", "", raw.lower())
        if norm.isdigit() and 1900 <= int(norm) <= 2100:
            continue
        out.add(norm)
    return out


async def list_corpus_conflicts(
    user_id_str: str, limit: int = 50, skip: int = 0
) -> list[dict[str, Any]]:
    """Detect divergent factual values across active documents within user KBs."""
    kb_coll = _get_collection(Collections.KNOWLEDGE_BASES)
    user_kbs = await kb_coll.find(
        {"user_id": ObjectId(user_id_str)}, {"_id": 1, "name": 1}
    ).to_list(200)
    if not user_kbs:
        return []

    now = datetime.now(UTC)
    kb_names = {str(kb["_id"]): kb.get("name", "Knowledge Base") for kb in user_kbs}
    kb_ids = [kb["_id"] for kb in user_kbs]

    docs_coll = _get_collection(Collections.DOCUMENTS)
    chunks_coll = _get_collection(Collections.DOCUMENT_CHUNKS)
    raw_docs, raw_chunks = await asyncio.gather(
        docs_coll.find(
            {"knowledge_base_id": {"$in": kb_ids}},
            {"_id": 1, "filename": 1, "effective_until": 1, "created_at": 1},
        ).to_list(500),
        chunks_coll.find(
            {"knowledge_base_id": {"$in": kb_ids}},
            {"document_id": 1, "knowledge_base_id": 1, "text": 1},
        ).to_list(300),
    )

    active_docs: dict[str, dict[str, Any]] = {}
    for d in raw_docs:
        eff_until = d.get("effective_until")
        if eff_until is not None:
            if getattr(eff_until, "tzinfo", None) is None:
                eff_until = eff_until.replace(tzinfo=UTC)
            if eff_until < now:
                continue
        active_docs[str(d["_id"])] = d

    by_kb: dict[str, list[tuple[str, str, set[str], set[str]]]] = {}
    for ch in raw_chunks:
        doc_id = str(ch.get("document_id") or "")
        kb_id = str(ch.get("knowledge_base_id") or "")
        if not doc_id or doc_id not in active_docs:
            continue
        for sent in _CORPUS_SENTENCE_RE.split(ch.get("text") or ""):
            s = sent.strip()
            if len(s) < 20:
                continue
            quantities = _extract_quantities(s)
            if not quantities:
                continue
            topics = {t for t in extract_content_tokens(s) if not t.isdigit()}
            if len(topics) < 3:
                continue
            by_kb.setdefault(kb_id, []).append((doc_id, s, topics, quantities))

    divergences: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = set()
    for kb_id, entries in by_kb.items():
        # Bound the pairwise scan: 400 entries/KB caps the O(n^2) loop at
        # ~80k comparisons (the 300-chunk fetch above already bounds this;
        # sentences-per-chunk is the unbounded factor).
        entries = entries[:400]
        kb_name = kb_names.get(kb_id, "Knowledge Base")
        for idx_a, (doc_a, sent_a, topics_a, qty_a) in enumerate(entries):
            for doc_b, sent_b, topics_b, qty_b in entries[idx_a + 1 :]:
                if doc_a == doc_b or qty_a == qty_b:
                    continue
                if len(topics_a & topics_b) < 3:
                    continue
                pair_docs = tuple(sorted((doc_a, doc_b)))
                pair_vals = (tuple(sorted(qty_a)), tuple(sorted(qty_b)))
                sig = (pair_docs[0], pair_docs[1], min(pair_vals), max(pair_vals))
                if sig in seen_pairs:
                    continue
                seen_pairs.add(sig)
                file_a = active_docs[doc_a].get("filename") or doc_a
                file_b = active_docs[doc_b].get("filename") or doc_b
                divergences.append(
                    {
                        "id": f"corpus:{pair_docs[0]}:{pair_docs[1]}:{len(divergences)}",
                        "type": "corpus_divergence",
                        "title": f"Cross-Document Divergence: {file_a} vs {file_b}",
                        "claim": f'{file_a}: "{sent_a}" vs {file_b}: "{sent_b}"',
                        "explanation": (
                            f"Active documents in '{kb_name}' report conflicting values "
                            f"({', '.join(sorted(qty_a))} vs {', '.join(sorted(qty_b))})."
                        ),
                        "kb_id": kb_id,
                        "kb_name": kb_name,
                        "document_ids": list(pair_docs),
                        "created_at": active_docs[doc_b].get("created_at")
                        or active_docs[doc_a].get("created_at"),
                    }
                )

    divergences.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
    return divergences[skip : skip + limit]
