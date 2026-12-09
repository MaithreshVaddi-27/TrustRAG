#!/usr/bin/env python3
"""RAGBench sampled-rows unsupported-sentence detection (proxy, NOT TRACe LLM-judge).

Design: score = EMB max-cosine(response sentence, documents_sentences); positive class =
unsupported (fully_supported=False). Threshold tuned on validation samples, frozen, applied
to test samples (4 configs x100 each, from data/ragbench/ downloads).
Output: experiments/results/ragbench/ragbench-support-detection.json
"""
from _common import DATA, best_threshold, embed, embed_all, prf, save_json
import json
from sklearn.metrics import roc_auc_score

CONFIGS = ["covidqa", "hotpotqa", "msmarco", "expertqa"]

def load(cfg, split):
    p = DATA / "ragbench" / f"{cfg}_{split}_rows0-100.json"
    if not p.exists(): return []
    return [x["row"] for x in json.load(open(p)).get("rows", [])]

def aligned(items):
    meta, pairs = [], []
    for cfg, row in items:
        doc_sents = []
        for doc in row.get("documents_sentences", []):
            doc_sents.extend(doc if isinstance(doc, list) else [doc])
        sup = {x["response_sentence_key"]: bool(x["fully_supported"]) for x in row.get("sentence_support_information", [])}
        for s in row.get("response_sentences", []):
            key = s if isinstance(s, str) else str(s)
            if key not in sup: continue
            meta.append({"config": cfg, "sentence": key, "fully_supported": sup[key]})
            pairs.append((key, doc_sents))
    return meta, pairs

def scores(pairs):
    sent_embs = embed_all([p[0] for p in pairs])
    out, cache = [], {}
    for idx, (sent, doc_sents) in enumerate(pairs):
        key = tuple(doc_sents)
        if key not in cache: cache[key] = embed(list(doc_sents) or [sent])
        dv = cache[key]
        out.append(float((dv @ sent_embs[idx]).max()) if len(dv) else -1.0)
    return out

def run_ragbench():
    items_tr = [(c, r) for c in CONFIGS for r in load(c, "validation")]
    items_te = [(c, r) for c in CONFIGS for r in load(c, "test")]
    tr_meta, tr_pairs = aligned(items_tr); te_meta, te_pairs = aligned(items_te)
    print(f"[ragbench] validation sentences={len(tr_meta)} test sentences={len(te_meta)}; scoring (batched)...")
    tr_s, te_s = scores(tr_pairs), scores(te_pairs)
    tr_y = [0 if m["fully_supported"] else 1 for m in tr_meta]
    te_y = [0 if m["fully_supported"] else 1 for m in te_meta]
    t = best_threshold(tr_s, tr_y)
    m = prf(te_s, te_y, t)
    try: m["auroc_unsupported"] = float(roc_auc_score(te_y, te_s))
    except Exception: m["auroc_unsupported"] = None
    out = {"dataset": "RAGBench (sampled rows)", "design": "threshold tuned on validation samples (4 configs x100), frozen, applied to test samples (4x100)",
           "note": "EMB max-cosine to documents_sentences as unsupported-sentence detector proxy; NOT TRACe LLM-judge metrics",
           "test_by_config": {}, "test_overall": m}
    for cfg in CONFIGS:
        idx = [i for i, mm in enumerate(te_meta) if mm["config"] == cfg]
        if idx: out["test_by_config"][cfg] = prf([te_s[i] for i in idx], [te_y[i] for i in idx], t)
    save_json("ragbench/ragbench-support-detection.json", out)
    return out

if __name__ == "__main__":
    run_ragbench(); print("done: ragbench")
