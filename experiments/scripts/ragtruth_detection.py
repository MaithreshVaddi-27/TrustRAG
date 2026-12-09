#!/usr/bin/env python3
"""RAGTruth sentence-level hallucination detection (proxy detectors, NOT TrustRAG NLI).

Design (pre-registered): sentence label = overlaps a gold span. Threshold tuned on first
1,500 train-split responses ONLY, frozen, applied to full 2,700-response test split.
Conflict-vs-baseless recall reported separately. Output: results/ragtruth/ragtruth-detection.json
+ ragtruth/ragtruth-test-predictions.jsonl (raw per-sentence scores).
"""
import json
from sklearn.metrics import roc_auc_score
from _common import DATA, RESULTS, _to_text, best_threshold, prf, save_json, sentence_scores, sentences_with_offsets

def run_ragtruth():
    src = {}
    for line in open(DATA / "ragtruth" / "source_info.jsonl"):
        d = json.loads(line); src[d["source_id"]] = _to_text(d["source_info"])
    resps = [json.loads(l) for l in open(DATA / "ragtruth" / "response.jsonl")]
    def labels_for(d):
        return json.loads(d["labels"]) if isinstance(d["labels"], str) else d["labels"]
    train = [d for d in resps if d["split"] == "train"][:1500]
    test = [d for d in resps if d["split"] == "test"]
    print(f"[ragtruth] train sample={len(train)} test={len(test)}; scoring EMB+two-stage RERANK (batched)...")
    def flatten(ds):
        meta, pairs = [], []
        for d in ds:
            labs = labels_for(d)
            for (a, b, s) in sentences_with_offsets(d["response"]):
                meta.append({"id": d["id"], "source_id": d["source_id"], "sentence": s,
                             "label_types": [l["label_type"] for l in labs if a < l["end"] and l["start"] < b]})
            pairs.append((d["response"], src.get(d["source_id"], "")))
        return meta, pairs
    tr_meta, tr_pairs = flatten(train); te_meta, te_pairs = flatten(test)
    tr_scores = sentence_scores(tr_pairs); te_scores = sentence_scores(te_pairs)
    tr_emb = [s[0] for r in tr_scores for s in r]; tr_rer = [s[1] for r in tr_scores for s in r]
    te_emb = [s[0] for r in te_scores for s in r]; te_rer = [s[1] for r in te_scores for s in r]
    tr_lab = [1 if m["label_types"] else 0 for m in tr_meta]; te_lab = [1 if m["label_types"] else 0 for m in te_meta]
    out = {"dataset": "RAGTruth", "design": "threshold tuned on first 1500 train responses, frozen, applied to full test split (2700)",
           "note": "sentence-level detector proxies (EMB max-cosine, two-stage CE relevance). NOT TrustRAG NLI/T-Full, NOT generation.",
           "train_n_sentences": len(tr_lab), "test_n_sentences": len(te_lab), "methods": {}}
    for name, tr_s, te_s in [("EMB", tr_emb, te_emb), ("EMB+RERANK(top5)", tr_rer, te_rer)]:
        m = prf(te_s, te_lab, best_threshold(tr_s, tr_lab))
        try: m["auroc"] = float(roc_auc_score(te_lab, te_s))
        except Exception: m["auroc"] = None
        out["methods"][name] = m
    t_emb = out["methods"]["EMB"]["threshold"]
    for stratum, keys in [("conflict", {"Evident Conflict", "Subtle Conflict"}), ("baseless", {"Evident Baseless Info", "Subtle Baseless Info"})]:
        idx = [i for i, m in enumerate(te_meta) if set(m["label_types"]) & keys]
        out[f"recall_{stratum}_at_emb_threshold"] = {"n_sentences": len(idx),
            "recall": float(sum(te_emb[i] >= t_emb for i in idx) / len(idx)) if idx else None}
    save_json("ragtruth/ragtruth-detection.json", out)
    (RESULTS / "ragtruth").mkdir(parents=True, exist_ok=True)
    with open(RESULTS / "ragtruth" / "ragtruth-test-predictions.jsonl", "w") as f:
        for m, (e, r) in zip(te_meta, [s for resp in te_scores for s in resp]):
            f.write(json.dumps({**m, "emb": e, "rerank": r}) + "\n")
    print("wrote ragtruth/ragtruth-test-predictions.jsonl")
    return out

if __name__ == "__main__":
    run_ragtruth(); print("done: ragtruth")
