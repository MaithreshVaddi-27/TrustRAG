#!/usr/bin/env python3
"""RGB retrieval ranking (proxy): LEX vs EMB vs EMB+RERANK over positive+negative pools.

Usage: apps/api/.venv/bin/python experiments/scripts/rgb_retrieval.py [--only refine|fact|all]
Output: experiments/results/rgb/rgb-retrieval-{refine,fact}.json
Caveat: RGB pools were constructed by retrieving positives for the query — LEX perfection
is a suspected pool-construction artifact (see experiments/EVALUATION_COMPARISON.md).
"""
import argparse, json
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from _common import DATA, ST, bootstrap_ci, cross_encoder, embed, save_json

def run_rgb(filename, label):
    recs = [json.loads(l) for l in open(DATA / "rgb" / filename) if l.strip()]
    passages = [p for r in recs for p in r["positive"] + r["negative"]]
    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=50000); vec.fit(passages)
    print(f"[rgb:{label}] {len(recs)} queries, {len(passages)} passages; embedding...")
    doc_embs = embed(passages); q_embs = embed([r["query"] for r in recs])
    lex = vec.transform(passages); qlex = vec.transform([r["query"] for r in recs])
    ce = cross_encoder()
    mrr = {k: [] for k in ["LEX", "EMB", "EMB+RERANK"]}
    hits = {k: {1: [], 3: [], 5: []} for k in mrr}; ans_hit1 = {k: [] for k in mrr}
    off = 0
    for i, r in enumerate(recs):
        np_, nn_ = len(r["positive"]), len(r["negative"])
        idx = list(range(off, off + np_ + nn_)); off += np_ + nn_
        ispos = np.zeros(len(idx), bool); ispos[:np_] = True
        _ans = r["answer"]
        gold_answers = [a.lower() for grp in _ans for a in (grp if isinstance(grp, list) else [grp])]
        def rank_metrics(order, key):
            ranked_pos = [ispos[j] for j in order]
            for k in (1, 3, 5): hits[key][k].append(float(any(ranked_pos[:k])))
            mrr[key].append(next((1.0 / (j + 1) for j, p in enumerate(ranked_pos) if p), 0.0))
            top_text = (r["positive"] + r["negative"])[order[0]].lower() if order else ""
            ans_hit1[key].append(float(any(a in top_text for a in gold_answers)))
        lex_scores = (lex[idx] @ qlex[i].T).toarray()[0]
        rank_metrics(list(np.argsort(-lex_scores)), "LEX")
        emb_scores = doc_embs[idx] @ q_embs[i]
        order_emb = list(np.argsort(-emb_scores)); rank_metrics(order_emb, "EMB")
        top20 = order_emb[:20]
        cand = [((r["positive"] + r["negative"])[j], r["query"]) for j in top20]
        rs = np.array(ce.predict(cand)) if cand else np.array([])
        rank_metrics([top20[j] for j in np.argsort(-rs)] + order_emb[20:], "EMB+RERANK")
    out = {"dataset": filename, "subset_label": label, "n_queries": len(recs),
           "note": "primary=refine; candidate pool = positive+negative passages as given; no generator", "metrics": {}}
    for k in mrr:
        out["metrics"][k] = {f"recall@{kk}": float(np.mean(hits[k][kk])) for kk in (1, 3, 5)}
        out["metrics"][k]["mrr"] = float(np.mean(mrr[k])); out["metrics"][k]["answer_in_top1_passage"] = float(np.mean(ans_hit1[k]))
    out["paired_emb_minus_lex_mrr"] = bootstrap_ci(mrr["EMB"], mrr["LEX"])
    out["paired_rerank_minus_emb_mrr"] = bootstrap_ci(mrr["EMB+RERANK"], mrr["EMB"])
    out["mcnemar_hit3_emb_vs_lex"] = ST.mcnemar_test([bool(x) for x in hits["EMB"][3]], [bool(x) for x in hits["LEX"][3]])
    save_json(f"rgb/rgb-retrieval-{label}.json", out)
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default="all", choices=["refine", "fact", "all"])
    a = ap.parse_args()
    if a.only in ("refine", "all"): run_rgb("rgb_en_refine.json", "refine")
    if a.only in ("fact", "all"): run_rgb("en_fact.json", "fact")
    print("done:", a.only)
