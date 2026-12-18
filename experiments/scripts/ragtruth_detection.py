#!/usr/bin/env python3
"""RAGTruth sentence-level hallucination detection (proxy detectors, NOT CiteLatch NLI).

Seeded follow-up to the first-N study. Tune the overlap detector on
1,500 train-split responses ONLY, frozen, applied to full 2,700-response test split.
Use --seed and a fresh --out-dir. Retain the as-run unsupported direction.
"""

import json

from _common import (
    DATA,
    _to_text,
    best_threshold,
    detector_sample,
    prf,
    save_json,
    sentence_scores,
    sentences_with_offsets,
)
from sklearn.metrics import roc_auc_score


def run_ragtruth():
    src = {}
    for line in open(DATA / "ragtruth" / "source_info.jsonl"):
        d = json.loads(line)
        src[d["source_id"]] = _to_text(d["source_info"])
    with (DATA / "ragtruth" / "response.jsonl").open() as f:
        resps = [json.loads(line) for line in f]

    def labels_for(d):
        return json.loads(d["labels"]) if isinstance(d["labels"], str) else d["labels"]

    train, dest, draw = detector_sample(
        [d for d in resps if d["split"] == "train"], 1500, "ragtruth"
    )
    test = [d for d in resps if d["split"] == "test"]
    print(f"[ragtruth] train sample={len(train)} test={len(test)}; scoring EMB and CE")

    def flatten(ds):
        meta, pairs = [], []
        for d in ds:
            labs = labels_for(d)
            for a, b, s in sentences_with_offsets(d["response"]):
                meta.append(
                    {
                        "id": d["id"],
                        "source_id": d["source_id"],
                        "sentence": s,
                        "label_types": [
                            lab["label_type"] for lab in labs if a < lab["end"] and lab["start"] < b
                        ],
                    }
                )
            pairs.append((d["response"], src.get(d["source_id"], "")))
        return meta, pairs

    tr_meta, tr_pairs = flatten(train)
    te_meta, te_pairs = flatten(test)
    tr_scores = sentence_scores(tr_pairs)
    te_scores = sentence_scores(te_pairs)
    tr_emb = [s[0] for r in tr_scores for s in r]
    tr_rer = [s[1] for r in tr_scores for s in r]
    te_emb = [s[0] for r in te_scores for s in r]
    te_rer = [s[1] for r in te_scores for s in r]
    tr_lab = [1 if m["label_types"] else 0 for m in tr_meta]
    te_lab = [1 if m["label_types"] else 0 for m in te_meta]
    out = {
        "dataset": "RAGTruth",
        "design": "threshold tuned on seeded 1500 train responses, applied to full test split",
        "train_draw": draw,
        "note": "Sentence-level EMB and CE relevance proxies, higher score predicts unsupported.",
        "train_n_sentences": len(tr_lab),
        "test_n_sentences": len(te_lab),
        "methods": {},
    }
    for name, tr_s, te_s in [("EMB", tr_emb, te_emb), ("EMB+RERANK(top5)", tr_rer, te_rer)]:
        m = prf(te_s, te_lab, best_threshold(tr_s, tr_lab))
        try:
            m["auroc"] = float(roc_auc_score(te_lab, te_s))
        except ValueError:
            m["auroc"] = None
        out["methods"][name] = m
    t_emb = out["methods"]["EMB"]["threshold"]
    for stratum, keys in [
        ("conflict", {"Evident Conflict", "Subtle Conflict"}),
        ("baseless", {"Evident Baseless Info", "Subtle Baseless Info"}),
    ]:
        idx = [i for i, m in enumerate(te_meta) if set(m["label_types"]) & keys]
        out[f"recall_{stratum}_at_emb_threshold"] = {
            "n_sentences": len(idx),
            "recall": float(sum(te_emb[i] >= t_emb for i in idx) / len(idx)) if idx else None,
        }
    save_json(dest / "ragtruth-detection.json", out)
    with open(dest / "ragtruth-test-predictions.jsonl", "x") as f:
        for m, (e, r) in zip(te_meta, [s for resp in te_scores for s in resp], strict=True):
            f.write(json.dumps({**m, "emb": e, "rerank": r}) + "\n")
    print("wrote", dest / "ragtruth-test-predictions.jsonl")
    return out


if __name__ == "__main__":
    run_ragtruth()
    print("done: ragtruth")
