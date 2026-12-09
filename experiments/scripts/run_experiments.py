#!/usr/bin/env python3
"""Feasible offline experiments (no LLM generation, no NLI weights, no TrustRAG pipeline).

Baselines are detector/retrieval proxies, honestly labeled:
  LEX  = TF-IDF (word 1-2gram) cosine
  EMB  = BAAI/bge-small-en-v1.5 ONNX (TrustRAG's embedding engine)
  EMB+RERANK = EMB top-20 (RGB) / top-5 (sentence tasks) -> ms-marco-MiniLM-L-6-v2 cross-encoder
These do NOT measure generation, Self-RAG, CRAG, or T-Full. See experiments/README.md.

Usage: apps/api/.venv/bin/python experiments/scripts/run_experiments.py [--only rgb|halueval|ragtruth|ragbench|analyze]
"""
import argparse, collections, csv, importlib.util, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = ROOT.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
sys.path.insert(0, str(REPO / "apps/api"))

_spec = importlib.util.spec_from_file_location("evalstats", REPO / "apps/api/tests/eval/statistics.py")
ST = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(ST)

from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402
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
    return np.array(emb_engine().embed_documents(texts), dtype=np.float32)

def rerank_scores(pairs):
    if not pairs: return []
    return list(cross_encoder().predict([(a, b) for a, b in pairs]))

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

def max_cosine_scores(query_vecs, doc_vecs_list):
    """query_vecs: (nq,d); doc_vecs_list: list of (nd,d) -> max cosine per query (vecs L2-normalized by engine)."""
    out = []
    for dv in doc_vecs_list:
        sims = dv @ query_vecs.T if len(dv) else np.zeros((0, len(query_vecs)))
        out.append(sims.max(axis=0) if len(dv) else np.full(len(query_vecs), -1.0))
    return out

def save_json(name, obj):
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / name).write_text(json.dumps(obj, indent=2))
    print("wrote", RESULTS / name)

def bootstrap_ci(a, b, seed=42):
    r = ST.paired_bootstrap_test(a, b, n_resamples=2000, seed=seed)
    return {"mean_diff": r.get("mean_difference", r.get("mean_diff")), "ci_low": r.get("ci_low"), "ci_high": r.get("ci_high"), "p_value": r.get("p_value")}

# ---------------------------------------------------------------- RGB retrieval
def run_rgb(filename, label):
    recs = [json.loads(l) for l in open(DATA / "rgb" / filename) if l.strip()]
    passages = [p for r in recs for p in r["positive"] + r["negative"]]
    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=50000)
    vec.fit(passages)
    print(f"[rgb:{label}] {len(recs)} queries, {len(passages)} passages; embedding...")
    doc_embs = embed(passages)
    q_embs = embed([r["query"] for r in recs])
    lex = vec.transform(passages); qlex = vec.transform([r["query"] for r in recs])
    ce = cross_encoder()
    rows, mrr = [], {k: [] for k in ["LEX", "EMB", "EMB+RERANK"]}
    hits = {k: {1: [], 3: [], 5: []} for k in mrr}
    ans_hit1 = {k: [] for k in mrr}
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
            rr = next((1.0 / (j + 1) for j, p in enumerate(ranked_pos) if p), 0.0); mrr[key].append(rr)
            top_text = (r["positive"] + r["negative"])[order[0]].lower() if order else ""
            ans_hit1[key].append(float(any(a in top_text for a in gold_answers)))
        lex_scores = (lex[idx] @ qlex[i].T).toarray()[0]
        rank_metrics(list(np.argsort(-lex_scores)), "LEX")
        emb_scores = doc_embs[idx] @ q_embs[i]
        order_emb = list(np.argsort(-emb_scores)); rank_metrics(order_emb, "EMB")
        top20 = order_emb[:20]
        cand = [( (r["positive"]+r["negative"])[j], r["query"]) for j in top20]
        rs = np.array(ce.predict(cand)) if cand else np.array([])
        order_rr = [top20[j] for j in np.argsort(-rs)] + order_emb[20:]
        rank_metrics(order_rr, "EMB+RERANK")
        if i == 0: print(f"[rgb:{label}] first query done")
    out = {"dataset": filename, "subset_label": label, "n_queries": len(recs),
           "note": "primary=refine; candidate pool = positive+negative passages as given; no generator",
           "metrics": {}}
    for k in mrr:
        out["metrics"][k] = {f"recall@{kk}": float(np.mean(hits[k][kk])) for kk in (1, 3, 5)}
        out["metrics"][k]["mrr"] = float(np.mean(mrr[k])); out["metrics"][k]["answer_in_top1_passage"] = float(np.mean(ans_hit1[k]))
    out["paired_emb_minus_lex_mrr"] = bootstrap_ci(mrr["EMB"], mrr["LEX"])
    out["paired_rerank_minus_emb_mrr"] = bootstrap_ci(mrr["EMB+RERANK"], mrr["EMB"])
    out["mcnemar_hit3_emb_vs_lex"] = ST.mcnemar_test([bool(x) for x in hits["EMB"][3]], [bool(x) for x in hits["LEX"][3]])
    save_json(f"rgb_retrieval_{label}.json", out)
    return out

# ---------------------------------------------------------------- HaluEval
def run_halueval():
    recs = [json.loads(l) for l in open(DATA / "halueval" / "qa_data.jsonl") if l.strip()] if (DATA/"halueval"/"qa_data.jsonl").exists() else \
           [json.loads(l) for l in open(DATA / "halueval" / "qa_data.json") if l.strip()]
    sample = recs[::5]  # pre-registered deterministic sample, n=2000
    print(f"[halueval] sample n={len(sample)}")
    know_sents = [split_sentences(r["knowledge"]) or [r["knowledge"]] for r in sample]
    flat = [s for ss in know_sents for s in ss]
    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=50000); vec.fit(flat + [r["right_answer"] for r in sample] + [r["hallucinated_answer"] for r in sample])
    lex_docs = vec.transform(flat); lex_right = vec.transform([r["right_answer"] for r in sample]); lex_hall = vec.transform([r["hallucinated_answer"] for r in sample])
    doc_emb = embed(flat); right_emb = embed([r["right_answer"] for r in sample]); hall_emb = embed([r["hallucinated_answer"] for r in sample])
    ce = cross_encoder()
    correct = {"LEX": [], "EMB": [], "RERANK": []}; rows = []
    off = 0
    for i, r in enumerate(sample):
        ns = len(know_sents[i]); sl = slice(off, off + ns); off += ns
        def lex_score(ans_lex):
            return float((lex_docs[sl] @ ans_lex.T).max()) if ns else 0.0
        def emb_score(ans_emb):
            return float((doc_emb[sl] @ ans_emb).max()) if ns else -1.0
        scores = {
            "LEX": (lex_score(lex_right[i]), lex_score(lex_hall[i])),
            "EMB": (emb_score(right_emb[i]), emb_score(hall_emb[i])),
        }
        rr = ce.predict([(s, r["right_answer"]) for s in know_sents[i]]); rh = ce.predict([(s, r["hallucinated_answer"]) for s in know_sents[i]])
        scores["RERANK"] = (float(np.max(rr)) if len(rr) else -99, float(np.max(rh)) if len(rh) else -99)
        row = {"i": i}
        for k, (a, b) in scores.items():
            c = 1.0 if a > b else (0.5 if a == b else 0.0); correct[k].append(c); row[f"{k}_right"] = a; row[f"{k}_hall"] = b; row[f"{k}_correct"] = c
        rows.append(row)
    out = {"dataset": "HaluEval-QA", "sample": "every 5th record of 10000, n=2000", "n": len(sample),
           "note": "pairwise discrimination right>hallucinated given knowledge; EMB/RERANK are relevance proxies, not entailment/NLI",
           "accuracy": {}, "paired": {}}
    for k, v in correct.items():
        acc = float(np.mean(v)); n = len(v); se = float(np.std(v) / np.sqrt(n))
        out["accuracy"][k] = {"pairwise_accuracy": acc, "approx_ci95": [acc - 1.96 * se, acc + 1.96 * se]}
    out["paired"]["emb_vs_lex"] = ST.mcnemar_test([c == 1.0 for c in correct["EMB"]], [c == 1.0 for c in correct["LEX"]])
    out["paired"]["rerank_vs_emb"] = ST.mcnemar_test([c == 1.0 for c in correct["RERANK"]], [c == 1.0 for c in correct["EMB"]])
    save_json("halueval_discrimination.json", out)
    with open(RESULTS / "halueval_pairs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print("wrote", RESULTS / "halueval_pairs.csv")
    return out

# ---------------------------------------------------------------- sentence detector (RAGTruth / RAGBench)
def sentence_scores(responses):
    """responses: list of (text, source_text). Returns per-response list of (score_emb, score_rerank_top5)."""
    ce = cross_encoder()
    all_out = []
    for text, source in responses:
        sents = split_sentences(text); src_sents = split_sentences(source) or [source]
        if not sents: all_out.append([]); continue
        dv = embed(src_sents); qv = embed(sents)
        sims = dv @ qv.T  # (nsrc, nsent)
        emb_max = sims.max(axis=0)
        # two-stage rerank: CE over top-5 source sentences per response sentence
        pairs, pos = [], []
        for j in range(len(sents)):
            top_idx = np.argsort(-sims[:, j])[:5]
            for t in top_idx: pairs.append((src_sents[t], sents[j])); pos.append(j)
        rs = np.array(ce.predict(pairs)) if pairs else np.array([])
        rer_max = np.full(len(sents), -99.0)
        for p, j in enumerate(pos): rer_max[j] = max(rer_max[j], float(rs[p]))
        all_out.append([(float(emb_max[j]), float(rer_max[j])) for j in range(len(sents))])
    return all_out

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

def run_ragtruth():
    src = {}
    for line in open(DATA / "ragtruth" / "source_info.jsonl"):
        d = json.loads(line); src[d["source_id"]] = _to_text(d["source_info"])
    resps = [json.loads(l) for l in open(DATA / "ragtruth" / "response.jsonl")]
    def labels_for(d):
        labs = json.loads(d["labels"]) if isinstance(d["labels"], str) else d["labels"]
        return labs
    train = [d for d in resps if d["split"] == "train"][:1500]
    test = [d for d in resps if d["split"] == "test"]
    print(f"[ragtruth] train sample={len(train)} test={len(test)}; scoring EMB+two-stage RERANK...")
    def flatten(ds):
        meta, pairs = [], []
        for d in ds:
            sents = sentences_with_offsets(d["response"]); labs = labels_for(d)
            types = []
            for (a, b, s) in sents:
                hit = [l["label_type"] for l in labs if a < l["end"] and l["start"] < b]
                types.append(hit); meta.append({"id": d["id"], "source_id": d["source_id"], "sentence": s, "label_types": hit})
            pairs.append((d["response"], src.get(d["source_id"], "")))
        return meta, pairs
    tr_meta, tr_pairs = flatten(train); te_meta, te_pairs = flatten(test)
    tr_scores = sentence_scores(tr_pairs); te_scores = sentence_scores(te_pairs)
    tr_emb = [s[0] for r in tr_scores for s in r]; tr_lab = [1 if m["label_types"] else 0 for m in tr_meta]
    te_emb = [s[0] for r in te_scores for s in r]; te_lab = [1 if m["label_types"] else 0 for m in te_meta]
    te_rer = [s[1] for r in te_scores for s in r]; tr_rer = [s[1] for r in tr_scores for s in r]
    out = {"dataset": "RAGTruth", "design": "threshold tuned on first 1500 train responses, frozen, applied to full test split (2700)",
           "note": "sentence-level detector proxies (EMB max-cosine, two-stage CE relevance). NOT TrustRAG NLI/T-Full, NOT generation.",
           "train_n_sentences": len(tr_lab), "test_n_sentences": len(te_lab), "methods": {}}
    for name, tr_s, te_s in [("EMB", tr_emb, te_emb), ("EMB+RERANK(top5)", tr_rer, te_rer)]:
        t = best_threshold(tr_s, tr_lab)
        m = prf(te_s, te_lab, t)
        try: m["auroc"] = float(roc_auc_score(te_lab, te_s))
        except Exception: m["auroc"] = None
        out["methods"][name] = m
    # conflict-stratified recall at EMB threshold
    t_emb = out["methods"]["EMB"]["threshold"]
    for stratum, keys in [("conflict", {"Evident Conflict", "Subtle Conflict"}), ("baseless", {"Evident Baseless Info", "Subtle Baseless Info"})]:
        idx = [i for i, m in enumerate(te_meta) if set(m["label_types"]) & keys]
        rec = float(np.mean([te_emb[i] >= t_emb for i in idx])) if idx else None
        out[f"recall_{stratum}_at_emb_threshold"] = {"n_sentences": len(idx), "recall": rec}
    save_json("ragtruth_detection.json", out)
    with open(RESULTS / "ragtruth_test_predictions.jsonl", "w") as f:
        for m, (e, r) in zip(te_meta, [s for resp in te_scores for s in resp]):
            f.write(json.dumps({**m, "emb": e, "rerank": r}) + "\n")
    print("wrote ragtruth_test_predictions.jsonl")
    return out

def run_ragbench():
    def load(cfg, split):
        p = DATA / "ragbench" / f"{cfg}_{split}_rows0-100.json"
        if not p.exists(): return []
        d = json.load(open(p))
        return [x["row"] for x in d.get("rows", [])]
    items_tr, items_te = [], []
    for cfg in ["covidqa", "hotpotqa", "msmarco", "expertqa"]:
        for row in load(cfg, "validation"):
            items_tr.append((cfg, row))
        for row in load(cfg, "test"):
            items_te.append((cfg, row))
    def flatten(items):
        meta, pairs = [], []
        for cfg, row in items:
            doc_sents = [s for doc in row.get("documents_sentences", []) for s in (doc if isinstance(doc, list) else [doc])]
            sup = {x["response_sentence_key"]: bool(x["fully_supported"]) for x in row.get("sentence_support_information", [])}
            for s in row.get("response_sentences", []):
                key = s if isinstance(s, str) else str(s)
                meta.append({"config": cfg, "sentence": key, "fully_supported": sup.get(key)})
                pairs.append((key, " ".join(doc_sents)))
        return meta, pairs
    tr_meta, tr_pairs = flatten(items_tr); te_meta, te_pairs = flatten(items_te)
    tr_meta = [m for m in tr_meta if m["fully_supported"] is not None]; te_meta = [m for m in te_meta if m["fully_supported"] is not None]
    tr_pairs = [p for p, m in zip(flatten(items_tr)[1], flatten(items_tr)[0]) if m["fully_supported"] is not None] if False else None
    # (recompute pairs aligned with filtered meta)
    def aligned(items):
        meta, pairs = [], []
        for cfg, row in items:
            doc_sents = [s for doc in row.get("documents_sentences", []) for s in (doc if isinstance(doc, list) else [doc])]
            sup = {x["response_sentence_key"]: bool(x["fully_supported"]) for x in row.get("sentence_support_information", [])}
            for s in row.get("response_sentences", []):
                key = s if isinstance(s, str) else str(s)
                if key not in sup: continue
                meta.append({"config": cfg, "sentence": key, "fully_supported": sup[key]})
                pairs.append((key, " ".join(doc_sents), doc_sents))
        return meta, pairs
    tr_meta, tr_pairs = aligned(items_tr); te_meta, te_pairs = aligned(items_te)
    print(f"[ragbench] train(validation) sentences={len(tr_meta)} test sentences={len(te_meta)}; scoring...")
    # score = synth source text per pair for EMB: use documents_sentences joined (approximation documented)
    def scores(pairs):
        out, cache = [], {}
        for sent, joined, doc_sents in pairs:
            key = tuple(doc_sents)
            if key not in cache: cache[key] = embed(list(doc_sents) or [joined])
            dv = cache[key]; qv = embed([sent])
            out.append(float((dv @ qv[0]).max()) if len(dv) else -1.0)
        return out
    tr_s = scores(tr_pairs); te_s = scores(te_pairs)
    tr_y = [0 if m["fully_supported"] else 1 for m in tr_meta]  # positive class = unsupported
    te_y = [0 if m["fully_supported"] else 1 for m in te_meta]
    t = best_threshold(tr_s, tr_y)
    m = prf(te_s, te_y, t)
    try: m["auroc_unsupported"] = float(roc_auc_score(te_y, te_s))
    except Exception: m["auroc_unsupported"] = None
    out = {"dataset": "RAGBench (sampled rows)", "design": "threshold tuned on validation samples (4 configs x100), frozen, applied to test samples (4x100)",
           "note": "EMB max-cosine to documents_sentences as unsupported-sentence detector proxy; NOT TRACe LLM-judge metrics",
           "test_by_config": {}, "test_overall": m}
    for cfg in ["covidqa", "hotpotqa", "msmarco", "expertqa"]:
        idx = [i for i, mm in enumerate(te_meta) if mm["config"] == cfg]
        if idx: out["test_by_config"][cfg] = prf([te_s[i] for i in idx], [te_y[i] for i in idx], t)
    save_json("ragbench_support_detection.json", out)
    return out

# ---------------------------------------------------------------- dataset analysis (remaining)
def run_analyze():
    import csv as _csv
    out = {}
    # ALCE
    alce_dir = DATA / "alce" / "extracted" / "ALCE-data"
    if alce_dir.exists():
        files = {}
        for p in sorted(alce_dir.glob("*.json")):
            try:
                d = json.load(open(p)); rec = d[0] if isinstance(d, list) and d else {}
                files[p.name] = {"n": len(d) if isinstance(d, list) else None, "keys": list(rec.keys())[:12]}
            except Exception as e:
                files[p.name] = {"error": str(e)[:120]}
        out["ALCE"] = files
    # TimeQA sample
    tq = []
    for p in sorted((DATA / "timeqa").glob("*.json")):
        d = json.load(open(p)); tq += [x["row"] for x in d.get("rows", [])]
    if tq:
        out["TimeQA_hugosousa_sample"] = {"n": len(tq), "keys": list(tq[0].keys()),
            "level_counts": dict(collections.Counter(str(r.get("level")) for r in tq)),
            "n_hard": sum(1 for r in tq if str(r.get("level")).lower() == "hard")}
    # FreshQA
    fpath = DATA / "freshqa" / "freshqa_sheet1.csv"
    if fpath.exists():
        rows = list(_csv.reader(open(fpath)))
        hdr_i = next(i for i, r in enumerate(rows) if r and r[0] == "id")
        hdr, data = rows[hdr_i], rows[hdr_i+1:]
        fi = hdr.index("fact_type") if "fact_type" in hdr else None
        out["FreshQA_sheet1"] = {"header_row": hdr_i, "columns": hdr, "n_rows": len(data),
            "fact_type_counts": dict(collections.Counter(r[fi] for r in data if len(r) > fi))}
    # server-sampled auxiliaries
    for name, p in [("NQ_open", DATA/"auxiliary"/"nq_open_validation_rows0-100.json"),
                    ("HotpotQA_lucadiliello", DATA/"auxiliary"/"hotpotqa_validation_rows0-100.json"),
                    ("FEVER_copenlu", DATA/"auxiliary"/"fever_train_rows0-100.json")]:
        if p.exists():
            d = json.load(open(p)); rr = [x["row"] for x in d.get("rows", [])]
            out[name] = {"n_sampled": len(rr), "keys": list(rr[0].keys()) if rr else []}
    save_json("dataset_analysis.json", out)
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default="all")
    args = ap.parse_args()
    if args.only in ("all", "rgb"):
        run_rgb("rgb_en_refine.json", "refine")
        run_rgb("en_fact.json", "fact")
    if args.only in ("all", "halueval"): run_halueval()
    if args.only in ("all", "ragtruth"): run_ragtruth()
    if args.only in ("all", "ragbench"): run_ragbench()
    if args.only in ("all", "analyze"): run_analyze()
    print("done:", args.only)
