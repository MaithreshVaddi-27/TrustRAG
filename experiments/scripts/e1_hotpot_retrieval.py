#!/usr/bin/env python3
"""E1 (scoped): open-corpus retrieval on MRQA HotpotQA validation.

Source: lucadiliello/hotpotqa validation parquet (MRQA-2019 formatted
HotpotQA; official hotpotqa.org unreachable from this host — provenance
disclosed, licence untagged on the mirror). Passage = full context string
(BEIR-style passage-level retrieval; CiteLatch's 512-char chunking is NOT
modelled here). Corpus = all unique contexts (open corpus, no per-query
pools). Queries = seeded sample (seed 42, n=1000) of validation items.

Arms: LEX (TF-IDF, fit on corpus — transductive, disclosed) · EMB (BGE ONNX,
query prefix applied) · HYBRID (RRF k=60 of EMB+LEX ranks, proxy for the
Qdrant dense+sparse leg) · EMB+RERANK (EMB top-20 -> MiniLM CE, top-8
re-ordered, remainder EMB order).

Gold = the item's own context (single relevant passage; Hit@k = Recall@k).
Metrics: Hit@1/3/8/20, MRR, nDCG@8. Paired bootstrap (B=10,000, seed 42) +
Holm-Bonferroni across the 3 arm comparisons x 2 metrics (hit@8, mrr) family.

Usage: apps/api/.venv/bin/python experiments/scripts/e1_hotpot_retrieval.py
Output: experiments/results/e1/e1-hotpot-retrieval.json
"""
import json

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from _common import DATA, ST, bootstrap_ci, cross_encoder, embed, embed_queries, save_json

SRC = DATA / "hotpotqa-mrqa" / "validation.parquet"
SEED, N_SAMPLE = 42, 1000
KS = (1, 3, 8, 20)


def rrf(order_a: list[int], order_b: list[int], k: int = 60) -> list[int]:
    seen: dict[int, float] = {}
    for rank, idx in enumerate(order_a, start=1):
        seen[idx] = seen.get(idx, 0.0) + 1.0 / (rank + k)
    for rank, idx in enumerate(order_b, start=1):
        seen[idx] = seen.get(idx, 0.0) + 1.0 / (rank + k)
    return [i for i, _ in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))]


def main() -> None:
    df = pd.read_parquet(SRC)
    df = df.drop_duplicates(subset=["context"]).reset_index(drop=True)
    corpus = df["context"].astype(str).tolist()
    rng = np.random.RandomState(SEED)
    sample_idx = sorted(rng.choice(len(df), size=N_SAMPLE, replace=False).tolist())
    queries = df.iloc[sample_idx]
    print(f"corpus={len(corpus)} passages; sampled queries={len(queries)} (seed={SEED})")

    print("embedding corpus + queries... (cached by corpus hash)")
    import hashlib

    from _common import RESULTS

    cache_dir = RESULTS / "e1" / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    corpus_hash = hashlib.sha256("\n".join(corpus).encode()).hexdigest()[:16]
    q_hash = hashlib.sha256(
        "\n".join(queries["question"].astype(str)).encode()
    ).hexdigest()[:16]
    doc_cache, q_cache = cache_dir / f"doc-{corpus_hash}.npy", cache_dir / f"q-{q_hash}.npy"
    if doc_cache.exists() and q_cache.exists():
        doc_embs, q_embs = np.load(doc_cache), np.load(q_cache)
        print("  loaded cached embeddings")
    else:
        doc_embs = embed(corpus)
        q_embs = embed_queries(queries["question"].astype(str).tolist())
        np.save(doc_cache, doc_embs)
        np.save(q_cache, q_embs)
    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=50000)
    lex_mat = vec.fit_transform(corpus)
    q_lex = vec.transform(queries["question"].astype(str).tolist())
    ce = cross_encoder()

    arms = ["LEX", "EMB", "HYBRID", "EMB+RERANK"]
    hit = {a: {k: [] for k in KS} for a in arms}
    mrr = {a: [] for a in arms}
    ndcg8 = {a: [] for a in arms}
    per_query = []

    # Pass 1: rankings without CE; collect top-20 candidates for one batched
    # CE predict (per-query predict calls dominated the first run's runtime).
    staged = []
    all_pairs: list[tuple[str, str]] = []
    for pos, (idx, row) in enumerate(zip(sample_idx, queries.itertuples())):
        lex_scores = np.asarray((lex_mat @ q_lex[pos].T).todense()).ravel()
        emb_scores = doc_embs @ q_embs[pos]
        lex_order = list(np.argsort(-lex_scores))
        emb_order = list(np.argsort(-emb_scores))
        top20 = emb_order[:20]
        staged.append((idx, row, lex_order, emb_order, top20))
        # CE convention: (query, document) — see onnx_reranker.predict
        all_pairs.extend((row.question, corpus[j]) for j in top20)
    print(f"scoring {len(all_pairs)} CE pairs (batched)...")
    ce_scores = np.concatenate(
        [np.asarray(ce.predict(all_pairs[i : i + 1024])) for i in range(0, len(all_pairs), 1024)]
    ) if all_pairs else np.array([])

    for pos, (idx, row, lex_order, emb_order, top20) in enumerate(staged):
        gold = idx  # deduped corpus index == df row index after reset
        rs = ce_scores[pos * 20 : (pos + 1) * 20]
        rerank_order = [top20[j] for j in np.argsort(-rs)] + emb_order[20:]
        orders = {
            "LEX": lex_order,
            "EMB": emb_order,
            "HYBRID": rrf(emb_order, lex_order),
            "EMB+RERANK": rerank_order,
        }
        rec = {"key": row.key, "corpus_idx": int(idx)}
        for arm_name, order in orders.items():
            rank = int(np.where(np.asarray(order) == gold)[0][0]) + 1
            for k in KS:
                hit[arm_name][k].append(float(rank <= k))
            mrr[arm_name].append(1.0 / rank)
            ndcg8[arm_name].append(1.0 / np.log2(rank + 1) if rank <= 8 else 0.0)
            rec[f"{arm_name}_rank"] = rank
        per_query.append(rec)
        if (pos + 1) % 200 == 0:
            print(f"  {pos + 1}/{len(queries)}")

    def wilson(k_: int, n: int) -> list[float]:
        if n == 0:
            return [0.0, 0.0]
        z, phat = 1.959964, k_ / n
        den = 1 + z * z / n
        centre = (phat + z * z / (2 * n)) / den
        half = z * ((phat * (1 - phat) / n + z * z / (4 * n * n)) ** 0.5) / den
        return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]

    metrics = {}
    for arm_name in arms:
        metrics[arm_name] = {
            f"hit@{k}": {
                "rate": float(np.mean(hit[arm_name][k])),
                "wilson95": wilson(int(sum(hit[arm_name][k])), len(per_query)),
            }
            for k in KS
        }
        metrics[arm_name]["mrr"] = float(np.mean(mrr[arm_name]))
        metrics[arm_name]["ndcg@8"] = float(np.mean(ndcg8[arm_name]))

    comparisons = []
    raw_ps = []
    for other in ("LEX", "HYBRID", "EMB+RERANK"):
        for metric_name, series_a, series_b in (
            ("hit@8", hit["EMB"][8], hit[other][8]),
            ("mrr", mrr["EMB"], mrr[other]),
        ):
            d = bootstrap_ci(series_a, series_b)
            comparisons.append({"comparison": f"EMB vs {other}", "metric": metric_name, **d})
            raw_ps.append(d["p_value"])
    holm = ST.holm_bonferroni(raw_ps)
    for comp, h in zip(comparisons, holm, strict=True):
        comp["holm_adjusted_p"] = h["adjusted_p"]
        comp["holm_reject"] = h["reject"]

    out = {
        "experiment": "E1 scoped open-corpus retrieval (MRQA HotpotQA validation)",
        "provenance": "lucadiliello/hotpotqa validation parquet via HF (MRQA-2019 format; licence untagged — mirror, not official release)",
        "seed": SEED,
        "n_corpus": len(corpus),
        "n_queries": len(per_query),
        "sample_keys_sha256_note": "sample = RandomState(42).choice(5860, 1000, replace=False), sorted; per-query keys saved",
        "note": "Passage-level (full context), not CiteLatch chunking. HYBRID = RRF proxy fusion, not Qdrant. LEX fit transductive on corpus. CE pairs (query, document), batched; supersedes pair-order-invalid first run (see git history).",
        "metrics": metrics,
        "comparisons_emb_vs_others": comparisons,
        "per_query_raw": per_query,
    }
    save_json("e1/e1-hotpot-retrieval.json", out)
    print(json.dumps(metrics, indent=2))
    print(json.dumps(comparisons, indent=2))


if __name__ == "__main__":
    main()
