#!/usr/bin/env python3
"""Gate-3-lite RAGTruth-QA generation pilot (real pipeline, small local model).

Design (identical budgets for every item):
- Items: first 30 QA test sources by sorted source_id (deterministic convenience
  sample — labelled as such, NOT a random draw).
- Per item: fresh KB containing only that item's gold passages, one analysis via
  the HTTP API (ollama/gemma3:1b, models.yaml budgets/temperature).
- External scoring (never the pipeline's own verdict as ground truth): EMB
  max-cosine unsupported detector, score = -maxcos(sentence, source sentences),
  threshold tuned on 300 train-QA responses (labels = gold span overlap) and
  frozen. The same detector scores CiteLatch's answer AND the original RAGTruth
  model response for the item (paired comparison).
- Internal signals (verdict_status, abstention, claim support) recorded but
  labelled system-internal, not ground truth.

Requires the API stack + gate3_lite_setup creds file. Checkpointed: completed
source_ids in the records JSONL are skipped on rerun.

Usage (from repo root):
  apps/api/.venv/bin/python experiments/scripts/gate3_ragtruth_qa.py <creds.json> [provider] [model]
"""

import json
import sys
import time
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (
    DATA,
    best_threshold,
    embed,
    save_json,
    sentence_scores,
    sentences_with_offsets,
    split_sentences,
)  # noqa: E402

BASE = "http://127.0.0.1:8000/api/v1"
HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results" / "gate3-lite"
RECORDS = RESULTS / "ragtruth-qa-records.jsonl"
MODEL = "gemma3:1b"
PROVIDER = "ollama"
N_ITEMS = 30
N_TRAIN_TUNE = 300
TERMINAL = {"completed", "abstained", "failed"}


def call(method, path, token=None, body=None, raw=None, ctype=None, timeout=180):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if ctype:
        req.add_header("Content-Type", ctype)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def upload(kb_id, token, filename, payload_bytes):
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    raw = head + payload_bytes + f"\r\n--{boundary}--\r\n".encode()
    return call(
        "POST",
        f"/knowledge-bases/{kb_id}/documents",
        token=token,
        raw=raw,
        ctype=f"multipart/form-data; boundary={boundary}",
    )


def load_sources():
    src = {}
    for line in open(DATA / "ragtruth" / "source_info.jsonl", encoding="utf-8"):
        d = json.loads(line)
        src[d["source_id"]] = d
    return src


def tune_threshold(src):
    resps = [json.loads(l) for l in open(DATA / "ragtruth" / "response.jsonl", encoding="utf-8")]
    train = [
        r
        for r in resps
        if r.get("split") == "train" and src.get(r["source_id"], {}).get("task_type") == "QA"
    ][:N_TRAIN_TUNE]
    scores, labels = [], []
    pairs = [(r["response"], _source_text(src[r["source_id"]])) for r in train]
    flat = sentence_scores(pairs)
    for resp, per_sent in zip(train, flat):
        labs = json.loads(resp["labels"]) if isinstance(resp["labels"], str) else resp["labels"]
        for (a, b, _s), (emb_max, _rer) in zip(sentences_with_offsets(resp["response"]), per_sent):
            labels.append(1 if any(a < l["end"] and l["start"] < b for l in labs) else 0)
            scores.append(-emb_max)  # unsupported direction
    return best_threshold(scores, labels), {
        "n_train_sentences": len(labels),
        "pos_rate": sum(labels) / max(1, len(labels)),
    }


def _source_text(source_record):
    info = source_record.get("source_info")
    if isinstance(info, dict):
        return str(info.get("passages") or "")
    return str(info or "")


def _question(source_record):
    info = source_record.get("source_info")
    if isinstance(info, dict):
        return str(info.get("question") or "")
    return ""


def unsupported_rate(text, source_text, threshold):
    sents = [s for s in split_sentences(text or "") if s.strip()]
    if not sents:
        return {"n_sentences": 0, "unsupported_rate": None}
    src_sents = split_sentences(source_text) or [source_text]
    src_embs = embed(src_sents)
    sent_embs = embed(sents)
    flagged = sum(1 for v in sent_embs if -float((src_embs @ v).max()) >= threshold)
    return {"n_sentences": len(sents), "unsupported_rate": round(flagged / len(sents), 4)}


def run_item(token, source_id, source_record, original_response):
    question = _question(source_record)
    passages = _source_text(source_record)
    kb = call(
        "POST",
        "/knowledge-bases",
        token=token,
        body={"name": f"gate3-rt-{source_id}", "description": "RAGTruth-QA pilot per-item KB"},
    )
    kb_id = kb.get("id") or kb.get("_id")
    doc = upload(kb_id, token, f"passages-{source_id}.txt", passages.encode())
    doc_id = doc.get("id") or doc.get("_id")
    deadline = time.time() + 300
    while time.time() < deadline:
        docs = call("GET", f"/knowledge-bases/{kb_id}/documents", token=token)
        items = docs if isinstance(docs, list) else docs.get("documents") or []
        status = next(
            (d.get("ingestion_status") for d in items if (d.get("id") or d.get("_id")) == doc_id),
            None,
        )
        if status in ("completed", "degraded"):
            break
        if status == "failed":
            return {"source_id": source_id, "error": "ingestion failed"}
        time.sleep(3)
    created = call(
        "POST",
        "/analyses",
        token=token,
        body={
            "knowledge_base_id": kb_id,
            "query": question,
            "llm_provider": PROVIDER,
            "llm_model": MODEL,
        },
    )
    analysis_id = created.get("id") or created.get("_id") or created.get("analysis_id")
    analysis, status = {}, "timeout"
    deadline = time.time() + 300
    while time.time() < deadline:
        analysis = call("GET", f"/analyses/{analysis_id}", token=token)
        status = str(analysis.get("status") or "unknown")
        if status in TERMINAL:
            break
        time.sleep(3)
    answer = ""
    claims_summary = {"n": 0, "supported": 0}
    if status in TERMINAL:
        try:
            detail = call("GET", f"/analyses/{analysis_id}/detail", token=token)
            da = detail.get("analysis") or {}
            answer = (
                da.get("answer_cited")
                or analysis.get("answer_cited")
                or da.get("answer")
                or analysis.get("answer")
                or ""
            )
            claims = detail.get("claims") or []
            claims_summary = {
                "n": len(claims),
                "supported": sum(1 for c in claims if c.get("state") == "SUPPORTED"),
            }
        except Exception as exc:  # noqa: BLE001 - record and continue the pilot
            print(f"[{source_id}] detail fetch failed: {exc}")
    return {
        "source_id": source_id,
        "question": question[:200],
        "kb_id": kb_id,
        "analysis_id": analysis_id,
        "status": status,
        "verdict_status": analysis.get("verdict_status"),
        "reliability_score": analysis.get("reliability_score"),
        "claims": claims_summary,
        "answer": answer[:4000],
        "original_response": (original_response or "")[:4000],
    }


def main() -> int:
    global MODEL, PROVIDER
    if len(sys.argv) > 2:
        PROVIDER = sys.argv[2]
    if len(sys.argv) > 3:
        MODEL = sys.argv[3]
    print(f"provider={PROVIDER} model={MODEL}")
    creds = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    token = creds["token"]
    src = load_sources()
    threshold, tune_info = tune_threshold(src)
    print(
        f"detector threshold (negated EMB, train-QA tuned): {threshold:.4f} {tune_info}", flush=True
    )

    resps = [json.loads(l) for l in open(DATA / "ragtruth" / "response.jsonl", encoding="utf-8")]
    test_by_source = {}
    for r in resps:
        if r.get("split") == "test" and src.get(r["source_id"], {}).get("task_type") == "QA":
            test_by_source.setdefault(r["source_id"], r)
    source_ids = sorted(test_by_source)[:N_ITEMS]

    RESULTS.mkdir(parents=True, exist_ok=True)
    done = set()
    if RECORDS.exists():
        done = {
            json.loads(l)["source_id"]
            for l in RECORDS.read_text(encoding="utf-8").splitlines()
            if l.strip()
        }

    with open(RECORDS, "a", encoding="utf-8") as fh:
        for sid in source_ids:
            if sid in done:
                print(f"[{sid}] already recorded, skipping", flush=True)
                continue
            rec = run_item(token, sid, src[sid], test_by_source[sid].get("response"))
            if "error" not in rec:
                passages = _source_text(src[sid])
                rec["ours_detector"] = unsupported_rate(rec.get("answer"), passages, threshold)
                rec["original_detector"] = unsupported_rate(
                    rec.get("original_response"), passages, threshold
                )
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(
                f"[{sid}] status={rec.get('status')} verdict={rec.get('verdict_status')} "
                f"ours={rec.get('ours_detector')} orig={rec.get('original_detector')}",
                flush=True,
            )

    records = [json.loads(l) for l in RECORDS.read_text(encoding="utf-8").splitlines() if l.strip()]
    paired = [
        r
        for r in records
        if (r.get("ours_detector") or {}).get("unsupported_rate") is not None
        and (r.get("original_detector") or {}).get("unsupported_rate") is not None
    ]
    summary = {
        "design": (
            "30 deterministic QA test sources (sorted source_id), per-item KB, "
            f"{PROVIDER}/{MODEL} identical budgets"
        ),
        "detector": {
            "threshold_negated_emb": threshold,
            **tune_info,
            "note": "exploratory corrected direction; pipeline verdicts are system-internal, not ground truth",
        },
        "n_items": len(records),
        "status_counts": {
            s: sum(1 for r in records if r.get("status") == s)
            for s in sorted({r.get("status") for r in records})
        },
        "paired_n": len(paired),
        "mean_unsupported_ours": round(
            sum(r["ours_detector"]["unsupported_rate"] for r in paired) / len(paired), 4
        )
        if paired
        else None,
        "mean_unsupported_original": round(
            sum(r["original_detector"]["unsupported_rate"] for r in paired) / len(paired), 4
        )
        if paired
        else None,
    }
    save_json("gate3-lite/ragtruth-qa-summary.json", summary)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
