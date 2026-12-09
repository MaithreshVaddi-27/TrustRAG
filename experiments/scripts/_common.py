"""Shared helpers for per-dataset experiment scripts (offline proxies, no generation).

Methods: LEX = TF-IDF cosine · EMB = bge-small ONNX · EMB+RERANK = EMB top-k -> MiniLM cross-encoder.
These are relevance/detector proxies, NOT entailment verifiers or TrustRAG pipeline results.
"""
import importlib.util, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = ROOT.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
sys.path.insert(0, str(REPO / "apps/api"))

_spec = importlib.util.spec_from_file_location("evalstats", REPO / "apps/api/tests/eval/statistics.py")
ST = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(ST)

import numpy as np  # noqa: E402

_emb = _ce = None

def emb_engine():
    global _emb
    if _emb is None:
        from app.rag.embedding.engine import ONNXBGEEmbeddings
        _emb = ONNXBGEEmbeddings(str(REPO / "apps/api/.model_cache/bge-small-en-v1.5.onnx"))
    return _emb

def cross_encoder():
    global _ce
    if _ce is None:
        from app.rag.retrieval.onnx_reranker import ONNXCrossEncoder
        _ce = ONNXCrossEncoder(str(REPO / "apps/api/.model_cache/reranker-ms-marco-MiniLM-L-6-v2_int8.onnx"))
    return _ce

def embed(texts):
    return np.array(emb_engine().embed_documents(list(texts)), dtype=np.float32)

def embed_all(texts, chunk=1000):
    out = []
    for i in range(0, len(texts), chunk):
        out.extend(embed(texts[i:i+chunk]))
    return np.array(out, dtype=np.float32) if out else np.zeros((0, 384), dtype=np.float32)

def _to_text(v):
    if isinstance(v, str): return v
    if isinstance(v, dict): return " ".join(_to_text(x) for x in v.values())
    if isinstance(v, (list, tuple)): return " ".join(_to_text(x) for x in v)
    return str(v)

def sentences_with_offsets(text):
    text = _to_text(text)
    return [(m.start(), m.end(), m.group(0).strip()) for m in re.finditer(r"[^.!?]+(?:[.!?]+|$)", text) if m.group(0).strip()]

def split_sentences(text):
    return [s for _, _, s in sentences_with_offsets(text)]

def save_json(name, obj):
    path = RESULTS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2))
    print("wrote", path)

def bootstrap_ci(a, b, seed=42):
    r = ST.paired_bootstrap_test(a, b, n_resamples=2000, seed=seed)
    return {"mean_diff": r.get("mean_difference", r.get("mean_diff")), "ci_low": r.get("ci_low"), "ci_high": r.get("ci_high"), "p_value": r.get("p_value")}

def best_threshold(scores, labels):
    best = (-1, None)
    for t in np.quantile(scores, np.linspace(0.02, 0.98, 49)):
        pred = [s >= t for s in scores]
        tp = sum(1 for p, y in zip(pred, labels) if p and y); fp = sum(1 for p, y in zip(pred, labels) if p and not y); fn = sum(1 for p, y in zip(pred, labels) if not p and y)
        f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0
        if f1 > best[0]: best = (f1, float(t))
    return best[1]

def prf(scores, labels, t):
    pred = [s >= t for s in scores]
    tp = sum(1 for p, y in zip(pred, labels) if p and y); fp = sum(1 for p, y in zip(pred, labels) if p and not y)
    fn = sum(1 for p, y in zip(pred, labels) if not p and y); tn = sum(1 for p, y in zip(pred, labels) if not p and not y)
    prec = tp / (tp + fp) if tp + fp else 0.0; rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"threshold": t, "precision": prec, "recall": rec, "f1": f1, "tp": tp, "fp": fp, "fn": fn, "tn": tn, "n": len(labels), "pos_rate": float(np.mean(labels)) if labels else 0}

def sentence_scores(responses):
    """responses: list of (text, source_text) -> per-response [(emb_max, rerank_top5_max)].

    Batched: all texts embedded in bulk, all CE pairs predicted in chunks.
    """
    ce = cross_encoder()
    per_resp, all_src, all_sent = [], [], []
    for text, source in responses:
        sents = split_sentences(text); src_sents = split_sentences(source) or [_to_text(source)]
        per_resp.append((sents, src_sents)); all_src.extend(src_sents); all_sent.extend(sents)
    src_emb_all = embed_all(all_src); sent_emb_all = embed_all(all_sent)
    pairs, pair_owner, emb_max_all = [], [], []
    src_off = sent_off = 0
    for ri, (sents, src_sents) in enumerate(per_resp):
        ns, nq = len(src_sents), len(sents)
        if nq == 0: emb_max_all.append(np.array([])); continue
        if ns == 0: emb_max_all.append(np.full(nq, -1.0)); continue
        sims = src_emb_all[src_off:src_off+ns] @ sent_emb_all[sent_off:sent_off+nq].T
        emb_max_all.append(sims.max(axis=0))
        for j in range(nq):
            for t in np.argsort(-sims[:, j])[:5]:
                pairs.append((src_sents[t], sents[j])); pair_owner.append((ri, j))
        src_off += ns; sent_off += nq
    rer_max = {}
    for i in range(0, len(pairs), 1024):
        rs = ce.predict(pairs[i:i+1024])
        for p, owner in enumerate(pair_owner[i:i+1024]):
            if owner not in rer_max or float(rs[p]) > rer_max[owner]: rer_max[owner] = float(rs[p])
    return [[(float(emb_max_all[ri][j]), rer_max.get((ri, j), -99.0)) for j in range(len(sents))]
            for ri, (sents, _) in enumerate(per_resp)]
