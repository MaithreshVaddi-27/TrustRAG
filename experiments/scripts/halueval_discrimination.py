#!/usr/bin/env python3
"""HaluEval-QA pairwise discrimination (proxy): right vs hallucinated answer given knowledge.

Sample: every 5th record (n=2,000 of 10,000), pre-registered. EMB/RERANK are relevance
proxies, not entailment — below-chance results are a finding, not a bug (see EVALUATION_COMPARISON.md).
Output: experiments/results/halueval/halueval-discrimination.json + halueval/halueval-pairs.csv
"""
import csv
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from _common import DATA, RESULTS, ST, cross_encoder, embed, save_json, split_sentences

def run_halueval():
    recs = [__import__("json").loads(l) for l in open(DATA / "halueval" / "qa_data.json") if l.strip()]
    sample = recs[::5]
    print(f"[halueval] sample n={len(sample)}")
    know_sents = [split_sentences(r["knowledge"]) or [r["knowledge"]] for r in sample]
    flat = [s for ss in know_sents for s in ss]
    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=50000)
    vec.fit(flat + [r["right_answer"] for r in sample] + [r["hallucinated_answer"] for r in sample])
    lex_docs = vec.transform(flat)
    lex_right = vec.transform([r["right_answer"] for r in sample]); lex_hall = vec.transform([r["hallucinated_answer"] for r in sample])
    doc_emb = embed(flat); right_emb = embed([r["right_answer"] for r in sample]); hall_emb = embed([r["hallucinated_answer"] for r in sample])
    ce = cross_encoder()
    correct = {"LEX": [], "EMB": [], "RERANK": []}; rows = []; off = 0
    for i, r in enumerate(sample):
        ns = len(know_sents[i]); sl = slice(off, off + ns); off += ns
        lex_r = float((lex_docs[sl] @ lex_right[i].T).max()) if ns else 0.0
        lex_h = float((lex_docs[sl] @ lex_hall[i].T).max()) if ns else 0.0
        emb_r = float((doc_emb[sl] @ right_emb[i]).max()) if ns else -1.0
        emb_h = float((doc_emb[sl] @ hall_emb[i]).max()) if ns else -1.0
        rr = ce.predict([(s, r["right_answer"]) for s in know_sents[i]])
        rh = ce.predict([(s, r["hallucinated_answer"]) for s in know_sents[i]])
        scores = {"LEX": (lex_r, lex_h), "EMB": (emb_r, emb_h),
                  "RERANK": (float(np.max(rr)) if len(rr) else -99, float(np.max(rh)) if len(rh) else -99)}
        row = {"i": i}
        for k, (a, b) in scores.items():
            c = 1.0 if a > b else (0.5 if a == b else 0.0); correct[k].append(c)
            row[f"{k}_right"] = a; row[f"{k}_hall"] = b; row[f"{k}_correct"] = c
        rows.append(row)
    out = {"dataset": "HaluEval-QA", "sample": "every 5th record of 10000, n=2000", "n": len(sample),
           "note": "pairwise discrimination right>hallucinated given knowledge; EMB/RERANK are relevance proxies, not entailment/NLI",
           "accuracy": {}, "paired": {}}
    for k, v in correct.items():
        acc = float(np.mean(v)); se = float(np.std(v) / np.sqrt(len(v)))
        out["accuracy"][k] = {"pairwise_accuracy": acc, "approx_ci95": [acc - 1.96 * se, acc + 1.96 * se]}
    out["paired"]["emb_vs_lex"] = ST.mcnemar_test([c == 1.0 for c in correct["EMB"]], [c == 1.0 for c in correct["LEX"]])
    out["paired"]["rerank_vs_emb"] = ST.mcnemar_test([c == 1.0 for c in correct["RERANK"]], [c == 1.0 for c in correct["EMB"]])
    save_json("halueval/halueval-discrimination.json", out)
    (RESULTS / "halueval").mkdir(parents=True, exist_ok=True)
    with open(RESULTS / "halueval" / "halueval-pairs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print("wrote", RESULTS / "halueval" / "halueval-pairs.csv")
    return out

if __name__ == "__main__":
    run_halueval(); print("done: halueval")
