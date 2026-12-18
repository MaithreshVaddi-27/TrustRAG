"""Shared helpers for per-dataset experiment scripts (offline proxies, no generation).

LEX = TF-IDF cosine · EMB = bge-small ONNX · EMB+RERANK = EMB top-k -> MiniLM cross-encoder.
These are relevance/detector proxies, NOT entailment verifiers or CiteLatch pipeline results.
"""

import hashlib
import importlib.util
import json
import pathlib
import re
import sys
from functools import cache

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = ROOT.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
sys.path.insert(0, str(REPO / "apps/api"))
sys.path.insert(0, str(REPO / "scripts/eval"))
from freeze_manifest import sha256_file  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "evalstats", REPO / "apps/api/tests/eval/statistics.py"
)
ST = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ST)

import numpy as np  # noqa: E402

_emb = _ce = None


def _onnx_paths():
    # Resolve via the app registry so model IDs/cache layout stay single-sourced
    # in apps/api/config/models.yaml (no hardcoded filenames here).
    from app.llm.model_registry import onnx_model_status

    st = onnx_model_status()
    return st["embedding_onnx_path"], st["reranker_onnx_path"]


def emb_engine():
    global _emb
    if _emb is None:
        from app.rag.embedding.engine import ONNXBGEEmbeddings

        emb_path, _ = _onnx_paths()
        _emb = ONNXBGEEmbeddings(str(emb_path))
    return _emb


def cross_encoder():
    global _ce
    if _ce is None:
        from app.rag.retrieval.onnx_reranker import ONNXCrossEncoder

        _, rnk_path = _onnx_paths()
        _ce = ONNXCrossEncoder(str(rnk_path))
    return _ce


_CACHE = RESULTS / "_cache"


@cache
def _embedding_identity():
    from app.core.system.hardware import get_ingest_embed_batch_size
    from app.rag.embedding.engine import _get_ort, _get_tokenizer_revision

    weights, _ = _onnx_paths()
    engine = emb_engine()
    return [
        _get_ort().__version__,
        engine.session.get_providers(),
        engine.session.get_session_options().intra_op_num_threads,
        engine.embed_micro_batch_override or get_ingest_embed_batch_size(),
        sha256_file(REPO / "apps/api/app/llm/onnx_runtime.py"),
        _get_tokenizer_revision(),
        sha256_file(pathlib.Path(weights)),
        sha256_file(REPO / "apps/api/config/models.yaml"),
        sha256_file(REPO / "apps/api/app/rag/embedding/engine.py"),
        sha256_file(pathlib.Path(__file__)),
    ]


def _cached(texts, kind, compute):
    """Isolate results by weights, preprocessing and unambiguous input boundaries."""
    key = hashlib.sha256(json.dumps([_embedding_identity(), texts]).encode()).hexdigest()
    path = _CACHE / f"{kind}-{key}.npy"
    if path.exists():
        return np.load(path)
    out = compute(texts)
    _CACHE.mkdir(parents=True, exist_ok=True)
    np.save(path, out)
    return out


def embed(texts):
    texts = list(texts)
    return _cached(
        texts, "doc", lambda ts: np.array(emb_engine().embed_documents(ts), dtype=np.float32)
    )


def embed_queries(texts):
    texts = list(texts)
    eng = emb_engine()
    return _cached(
        texts, "query", lambda ts: np.array([eng.embed_query(t) for t in ts], dtype=np.float32)
    )


def embed_all(texts, chunk=1000):
    out = []
    for i in range(0, len(texts), chunk):
        out.extend(embed(texts[i : i + chunk]))
    return np.array(out, dtype=np.float32) if out else np.zeros((0, 384), dtype=np.float32)


def _to_text(v):
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return " ".join(_to_text(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return " ".join(_to_text(x) for x in v)
    return str(v)


def sentences_with_offsets(text):
    text = _to_text(text)
    return [
        (m.start(), m.end(), m.group(0).strip())
        for m in re.finditer(r"[^.!?]+(?:[.!?]+|$)", text)
        if m.group(0).strip()
    ]


def split_sentences(text):
    return [s for _, _, s in sentences_with_offsets(text)]


def save_json(name, obj):
    path = RESULTS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2))
    print("wrote", path)


def detector_sample(records, n, dataset):
    """Seeded follow-up draws are distinct from the original file-order studies."""
    import argparse

    from arm_manifest import sample_indices

    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=pathlib.Path)
    args = parser.parse_args()
    indices = sample_indices(len(records), n, args.seed)
    dest = args.out_dir or RESULTS / dataset / f"seed-{args.seed}"
    dest = dest.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    metadata = {"seed": args.seed, "population_n": len(records), "sample_indices": indices}
    return [records[i] for i in indices], dest, metadata


def write_summary(summary, path, family):
    """Adjust the complete, explicitly named set of paired comparisons or refuse."""
    if family:
        if not path or not family.strip():
            raise ValueError("A named Holm family requires --out")
        comparisons = summary["comparisons"]
        if not comparisons or any(c.get("p_value") is None for c in comparisons.values()):
            raise ValueError("Incomplete Holm family: missing paired p-value")
        adjusted = ST.holm_bonferroni([c["p_value"] for c in comparisons.values()])
        artifact = {
            "family": family,
            "alpha": 0.05,
            "method": "Holm-Bonferroni",
            "tests": dict(zip(comparisons, adjusted, strict=True)),
        }
        holm_path = path.with_suffix(".holm.json")
        if path.exists() or holm_path.exists():
            raise FileExistsError("Use fresh summary and Holm paths")
        path.parent.mkdir(parents=True, exist_ok=True)
        with holm_path.open("x", encoding="utf-8") as out:
            json.dump(artifact, out, indent=2, allow_nan=False)
        summary["holm_artifact"] = holm_path.name
    text = json.dumps(summary, indent=2, allow_nan=False)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as out:
            out.write(text + "\n")
    print(text)


def bootstrap_ci(a, b, seed=42, n_resamples=10000):
    r = ST.paired_bootstrap_test(a, b, n_resamples=n_resamples, seed=seed)
    return {
        "seed": seed,
        "n_resamples": n_resamples,
        "mean_diff": r["mean_diff"],
        "ci_low": r.get("ci_low"),
        "ci_high": r.get("ci_high"),
        "p_value": r.get("p_value"),
    }


def best_threshold(scores, labels):
    best = (-1, None)
    for t in np.quantile(scores, np.linspace(0.02, 0.98, 49)):
        pred = [s >= t for s in scores]
        tp = sum(1 for p, y in zip(pred, labels, strict=True) if p and y)
        fp = sum(1 for p, y in zip(pred, labels, strict=True) if p and not y)
        fn = sum(1 for p, y in zip(pred, labels, strict=True) if not p and y)
        f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0
        if f1 > best[0]:
            best = (f1, float(t))
    return best[1]


def prf(scores, labels, t):
    pred = [s >= t for s in scores]
    tp = sum(1 for p, y in zip(pred, labels, strict=True) if p and y)
    fp = sum(1 for p, y in zip(pred, labels, strict=True) if p and not y)
    fn = sum(1 for p, y in zip(pred, labels, strict=True) if not p and y)
    tn = sum(1 for p, y in zip(pred, labels, strict=True) if not p and not y)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {
        "threshold": t,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "n": len(labels),
        "pos_rate": float(np.mean(labels)) if labels else 0,
    }


def sentence_scores(responses):
    """responses: list of (text, source_text) -> per-response [(emb_max, rerank_top5_max)].

    Batched: all texts embedded in bulk, all CE pairs predicted in chunks.
    """
    ce = cross_encoder()
    per_resp, all_src, all_sent = [], [], []
    for text, source in responses:
        sents = split_sentences(text)
        src_sents = split_sentences(source) or [_to_text(source)]
        per_resp.append((sents, src_sents))
        all_src.extend(src_sents)
        all_sent.extend(sents)
    src_emb_all = embed_all(all_src)
    sent_emb_all = embed_all(all_sent)
    pairs, pair_owner, emb_max_all = [], [], []
    src_off = sent_off = 0
    for ri, (sents, src_sents) in enumerate(per_resp):
        ns, nq = len(src_sents), len(sents)
        # Both continue paths MUST advance offsets, or every following
        # response slices the previous response's embeddings (silent corruption).
        if nq == 0:
            emb_max_all.append(np.array([]))
            src_off += ns
            continue
        if ns == 0:
            emb_max_all.append(np.full(nq, -1.0))
            sent_off += nq
            continue
        sims = src_emb_all[src_off : src_off + ns] @ sent_emb_all[sent_off : sent_off + nq].T
        emb_max_all.append(sims.max(axis=0))
        for j in range(nq):
            for t in np.argsort(-sims[:, j])[:5]:
                pairs.append((sents[j], src_sents[t]))
                pair_owner.append((ri, j))
        src_off += ns
        sent_off += nq
    rer_max = {}
    for i in range(0, len(pairs), 1024):
        rs = ce.predict(pairs[i : i + 1024])
        for score, owner in zip(rs, pair_owner[i : i + 1024], strict=True):
            if not np.isfinite(score):
                raise ValueError("Non-finite reranker score")
            if owner not in rer_max or float(score) > rer_max[owner]:
                rer_max[owner] = float(score)
    return [
        [(float(emb_max_all[ri][j]), rer_max.get((ri, j), -99.0)) for j in range(len(sents))]
        for ri, (sents, _) in enumerate(per_resp)
    ]
