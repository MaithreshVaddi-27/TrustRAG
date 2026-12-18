"""
CiteLatch — End-to-end accuracy evaluation.

Runs the ground-truth probe set in `eval/eval_set.py` against a live API and scores
the two halves of the product's promise:

- **answer accuracy** — an answerable probe must be answered, and the answer
  must contain the expected substring;
- **abstention accuracy** — an unanswerable probe must abstain.

It also reports substring-match metrics over served evidence. These help
separate evidence misses from answer misses, but do not judge grounding.
Service failures are reported separately from answer and abstention scores.

Unlike `analyze_quality.py` (which scores evidence that is already stored),
this harness creates the knowledge base, uploads the corpus and runs the
analyses, so it measures the whole path.

Usage:
    python scripts/eval/eval_accuracy.py --out eval_accuracy_v2.json
    python scripts/eval/eval_accuracy.py --kb-id <existing>   # reuse a seeded KB
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.bench.bench_auth import register_or_login
from scripts.eval.eval_set import CORPUS, PROBES

_QUALITY_STATUSES = ("completed", "abstained")
_SERVICE_DIAGNOSES = ("VERIFICATION_UNAVAILABLE", "RETRIEVAL_OUTAGE", "GENERATION_ERROR")


async def _seed_kb(client, base_url: str, token: str) -> str:
    """Create a knowledge base and upload the evaluation corpus."""
    headers = {"Authorization": f"Bearer {token}"}
    r = await client.post(
        f"{base_url}/api/v1/knowledge-bases",
        headers=headers,
        json={"name": "eval-corpus", "description": "ground-truth evaluation corpus"},
    )
    if r.status_code not in (200, 201):
        raise RuntimeError(f"create kb failed: {r.status_code} {r.text[:200]}")
    kb_id = r.json()["id"]

    for filename, content in CORPUS:
        r = await client.post(
            f"{base_url}/api/v1/knowledge-bases/{kb_id}/documents",
            headers=headers,
            files={"file": (filename, content.encode(), "text/plain")},
        )
        if r.status_code not in (200, 201, 202):
            raise RuntimeError(f"upload {filename} failed: {r.status_code} {r.text[:200]}")
    return kb_id


async def _wait_for_indexing(client, base_url: str, token: str, kb_id: str) -> None:
    """Wait until every document has been ingested."""
    headers = {"Authorization": f"Bearer {token}"}
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        r = await client.get(
            f"{base_url}/api/v1/knowledge-bases/{kb_id}/documents", headers=headers
        )
        if r.status_code == 200:
            docs = r.json()
            if docs and all(
                d.get("ingestion_status") in ("indexed", "ready", "completed") for d in docs
            ):
                return
        await asyncio.sleep(2)
    raise RuntimeError("documents were not indexed in time")


async def _run_probe(
    client,
    base_url: str,
    token: str,
    kb_id: str,
    query: str,
    timeout: float = 300.0,
    provider: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Run one analysis and return its terminal document."""
    headers = {"Authorization": f"Bearer {token}"}
    payload: dict[str, Any] = {
        "knowledge_base_id": kb_id,
        "query": query,
        "enable_web_search": False,
    }
    if provider:
        payload["llm_provider"] = provider
    if model:
        payload["llm_model"] = model
    r = await client.post(
        f"{base_url}/api/v1/analyses",
        headers=headers,
        json=payload,
    )
    if r.status_code not in (200, 201):
        return {
            "status": f"http_{r.status_code}",
            "answer": "",
            "reliability": None,
            "diagnosis": None,
        }
    analysis_id = r.json()["id"]

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = await client.get(f"{base_url}/api/v1/analyses/{analysis_id}", headers=headers)
        if r.status_code == 200:
            doc = r.json()
            if doc.get("status") in (*_QUALITY_STATUSES, "failed", "outage"):
                return doc
        await asyncio.sleep(1)
    return {"status": "timeout", "answer": "", "reliability": None, "diagnosis": None}


async def _fetch_evidence(
    client, base_url: str, headers: dict[str, str], analysis_id: str
) -> list[dict[str, Any]] | None:
    """Return None if evidence could not be observed; [] is a valid miss."""
    r = await client.get(f"{base_url}/api/v1/analyses/{analysis_id}/evidence", headers=headers)
    if r.status_code != 200:
        return None
    payload = r.json()
    if isinstance(payload, dict):
        payload = payload.get("evidence", payload.get("items"))
    return payload if isinstance(payload, list) else None


async def _fetch_documents(
    client, base_url: str, headers: dict[str, str], kb_id: str
) -> dict[str, Any]:
    """The documents that were indexed into the evaluation knowledge base."""
    r = await client.get(f"{base_url}/api/v1/knowledge-bases/{kb_id}/documents", headers=headers)
    docs = r.json() if r.status_code == 200 else []
    return {"count": len(docs), "filenames": [d.get("filename") for d in docs]}


def _retrieval_scores(expected: str | None, evidence: list[dict[str, Any]]) -> dict[str, Any]:
    """Recall@K / Precision@K / MRR over the served evidence."""
    texts = []
    for item in evidence:
        if isinstance(item, dict):
            texts.append(str(item.get("text") or "").lower())
        else:
            texts.append(str(item).lower())
    if expected is None:
        return {"n_evidence": len(texts)}
    want = expected.lower()
    matches = [i for i, text in enumerate(texts, start=1) if want in text]
    rank = matches[0] if matches else None
    return {
        "n_evidence": len(texts),
        "hit": rank is not None,
        "rank": rank,
        "recall_at_k": float(bool(matches)),
        "precision_at_k": round(len(matches) / len(texts), 4) if texts else 0.0,
        "mrr": round(1.0 / rank, 4) if rank is not None else 0.0,
    }


def _score(expected: str | None, doc: dict[str, Any]) -> dict[str, Any]:
    """Score one probe against its expectation."""
    status = doc.get("status")
    diagnosis = (doc.get("diagnosis") or {}).get("type")
    reason = (status or "unknown") if status not in _QUALITY_STATUSES else None
    if reason is None and diagnosis in _SERVICE_DIAGNOSES:
        reason = diagnosis
    row = {"actual": status, "unscored_reason": reason}
    if expected is None:
        return {
            **row,
            "kind": "unanswerable",
            "correct": status == "abstained" if reason is None else None,
            "expected": "abstain",
        }
    contains_expected = expected.lower() in (doc.get("answer") or "").lower()
    return {
        **row,
        "kind": "answerable",
        "correct": status == "completed" and contains_expected if reason is None else None,
        "expected": expected,
        "answer_contains_expected": contains_expected,
    }


def _summarize_quality(rows: list[dict[str, Any]]) -> dict[str, Any]:
    answerable = [r for r in rows if r["kind"] == "answerable"]
    unanswerable = [r for r in rows if r["kind"] == "unanswerable"]
    scored_answers = [r for r in answerable if r["correct"] is not None]
    scored_abstentions = [r for r in unanswerable if r["correct"] is not None]
    answered = sum(r["correct"] for r in scored_answers)
    abstained = sum(r["correct"] for r in scored_abstentions)
    n_scored = len(scored_answers) + len(scored_abstentions)
    return {
        "n_probes": len(rows),
        "n_answerable": len(answerable),
        "n_unanswerable": len(unanswerable),
        "n_scored": n_scored,
        "n_answerable_scored": len(scored_answers),
        "n_unanswerable_scored": len(scored_abstentions),
        "scored_fraction": round(n_scored / len(rows), 4) if rows else None,
        "unscored_status_counts": dict(
            Counter(r["unscored_reason"] for r in rows if r["correct"] is None)
        ),
        "answer_accuracy": round(answered / len(scored_answers), 4) if scored_answers else None,
        "abstention_accuracy": round(abstained / len(scored_abstentions), 4)
        if scored_abstentions
        else None,
        "answerable_answered": answered,
        "unanswerable_abstained": abstained,
        "false_abstentions": [r["query"] for r in scored_answers if r["actual"] == "abstained"],
        "false_answers": [r["query"] for r in scored_abstentions if r["actual"] == "completed"],
        "answer_substring_misses": [
            r["query"] for r in scored_answers if r["actual"] == "completed" and not r["correct"]
        ],
    }


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--out", default="eval_accuracy_v2.json")
    ap.add_argument("--kb-id", default="", help="reuse an existing knowledge base")
    ap.add_argument("--label", default="", help="label for this run (e.g. 'gemma3-1b')")
    ap.add_argument("--provider", default="", help="llm provider override for the analyses")
    ap.add_argument("--model", default="", help="llm model override for the analyses")
    args = ap.parse_args()

    import httpx

    async with httpx.AsyncClient(timeout=httpx.Timeout(600.0)) as client:
        token, _ = await register_or_login(client, args.base_url)
        headers = {"Authorization": f"Bearer {token}"}

        kb_id = args.kb_id
        if not kb_id:
            kb_id = await _seed_kb(client, args.base_url, token)
            await _wait_for_indexing(client, args.base_url, token, kb_id)

        rows: list[dict[str, Any]] = []
        for query, expected in PROBES:
            started = time.perf_counter()
            try:
                doc = await _run_probe(
                    client,
                    args.base_url,
                    token,
                    kb_id,
                    query,
                    provider=args.provider or None,
                    model=args.model or None,
                )
            except httpx.RequestError:
                # An ambiguous POST may already have created a run; don't retry it.
                doc = {"status": "transport_error"}
            elapsed = (time.perf_counter() - started) * 1000
            score = _score(expected, doc)
            analysis_id = doc.get("id")
            if score["correct"] is not None and analysis_id:
                try:
                    evidence = await _fetch_evidence(client, args.base_url, headers, analysis_id)
                except (httpx.RequestError, ValueError):
                    evidence = None
                score["retrieval"] = (
                    _retrieval_scores(expected, evidence) if evidence is not None else None
                )
            score.update(
                {
                    "query": query,
                    "latency_ms": round(elapsed),
                    "answer": (doc.get("answer") or "")[:400],
                    "llm_provider": doc.get("llm_provider"),
                    "llm_model": doc.get("llm_model"),
                    "config_snapshot": doc.get("config_snapshot"),
                    "diagnosis_type": (doc.get("diagnosis") or {}).get("type"),
                    "diagnosis_failures": (doc.get("diagnosis") or {}).get("failures") or [],
                    "reliability_score": (doc.get("reliability") or {}).get("score"),
                    "reliability_status": (doc.get("reliability") or {}).get("status"),
                }
            )
            rows.append(score)

        # Retrieval quality over the evidence actually stored for this KB.
        documents = await _fetch_documents(client, args.base_url, headers, kb_id)

    quality = _summarize_quality(rows)
    answerable_evidence = [
        r["retrieval"] for r in rows if r["kind"] == "answerable" and r.get("retrieval") is not None
    ]
    retrieval_summary = {
        "n": len(answerable_evidence),
        "recall_at_k": round(
            sum(1 for e in answerable_evidence if e.get("hit")) / len(answerable_evidence), 4
        )
        if answerable_evidence
        else None,
        "precision_at_k": round(
            sum(e.get("precision_at_k", 0.0) for e in answerable_evidence)
            / len(answerable_evidence),
            4,
        )
        if answerable_evidence
        else None,
        "mrr": round(
            sum(e.get("mrr", 0.0) for e in answerable_evidence) / len(answerable_evidence), 4
        )
        if answerable_evidence
        else None,
    }

    report: dict[str, Any] = {
        "schema_version": 2,
        "label": args.label,
        "provider": args.provider or "default",
        "model": args.model or "default",
        "kb_id": kb_id,
        **quality,
        "mean_latency_ms": round(sum(r["latency_ms"] for r in rows) / len(rows)) if rows else None,
        "mean_scored_latency_ms": round(
            sum(r["latency_ms"] for r in rows if r["correct"] is not None) / quality["n_scored"]
        )
        if quality["n_scored"]
        else None,
        "retrieval_quality": retrieval_summary,
        "documents": documents,
        "rows": rows,
    }

    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"[eval] wrote {args.out}")


if __name__ == "__main__":
    asyncio.run(main())
