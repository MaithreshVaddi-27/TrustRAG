# Research Readiness Gap Report

> **Date:** 2026-12-09 · **Branch:** `feature/trustrag-refined` · **HEAD:** `6582f22`  
> **Source Evidence:** [`research-publication-checklist.md`](../research/publication/research-publication-checklist.md), [`remaining-publication-gaps.md`](../research/planning/remaining-publication-gaps.md), [`final-research-audit.md`](../research/audit/final-research-audit.md).  
> **Note:** No research results were fabricated or regenerated in this session.

---

## 1. Gate Status Summary (1 / 6 Complete)

| Gate | Status | What Exists | What Is Missing |
|---|---|---|---|
| **Gate 1 — Engineering & Evaluator Integrity** | **COMPLETE** | `I-01`–`I-14` implemented; 991 backend + 112 frontend unit tests pass; provenance & decoupled verifier fields wired. | None. |
| **Gate 2 — Benchmarks, Splits & Leakage** | **PARTIAL** | Datasets acquired under `experiments/data/` (RAGTruth, ALCE, RGB, TimeQA, FreshQA, HaluEval, etc.); CRUD-RAG exclusion & HaluEval caveats documented. | **WikiContradict** not located; mirror provenance audits (`TimeQA`, `FEVER`, `HotpotQA`) & licences (`RAGBench`, `RGB`) incomplete; `FreshQA` canonical CSV not frozen; generator cutoffs undocumented; RGB pool-leakage & EMB query-prefix handicap (`embed_documents` vs `embed_query`) unresolved. |
| **Gate 3 — Identical-Budget Baselines (B1–B5 vs T-Full)** | **NOT RUN** | Offline retrieval/detector proxies (LEX, EMB, EMB+RERANK) only. | Full generation/verification runs for **B1** (Vanilla Hybrid), **B2** (+Reranker), **B3** (Single-pass NLI), **B4** (Self-RAG), **B5** (CRAG), and **T-Full** under identical `512/64` chunker, `bge-small-en-v1.5`, `temperature=0.0`, and decoupled `>=3B`/cloud verifier. |
| **Gate 4 — Independent Human Evaluation** | **NOT RUN** | Non-circular rule enforced (no LLM-only ground truth in proxy runs). | Blind dual human annotation (`n >= 200` stratified across Factual, Temporal, Conflicting, Unanswerable), Cohen's/Fleiss' $\kappa \ge 0.75$, and third-reviewer adjudication. |
| **Gate 5 — Metrics, Ablations & Statistics** | **PARTIAL** | `tests/eval/statistics.py` unit-tested; McNemar's exact/chi² on RGB/HaluEval; RAGTruth sentence-detection proxy completed (polarity-inverted as-run). | Served `k=3/k=8` retrieval metrics on real outputs; RAGTruth Span F1, FActScore, ALCE Citation P/R, AUARC; 5 remaining single-factor ablations (only proxy reranker slice done); bootstrap `B=10,000` (was `2,000`) and Holm–Bonferroni correction across comparison families. |
| **Gate 6 — Reproducibility & Release Package** | **PARTIAL** | `experiments/results/freeze-manifest.json` (`c39bfb0`), ONNX SHA-256s verified, limitations documented. | Clean-tree freeze manifest (`dirty:false`, Qdrant schema pinned) at submission commit; versioned raw prediction JSONLs + traces + annotation rubrics under `docs/evaluation/results/`. |

---

## 2. Critical Path to Publication

1. **Fix offline proxy caveats (P0):** Retire or re-pool RGB without pool leakage (and fix `embed_query`); run `experiments/scripts/ragbench_support.py`; regenerate clean-tree freeze manifest.
2. **Freeze Gate 2 splits & provenance (P1):** Source or formally exclude WikiContradict; audit HF mirrors (`TimeQA`, `FEVER`, `HotpotQA`); freeze `FreshQA` snapshot.
3. **Execute B1–B5 + T-Full generation runs (P2):** Run identical-budget pipeline evaluations with a `>=3B` local or cloud generator + decoupled verifier, capturing `I-08`/`I-09` latency and token telemetry.
4. **Execute blind human annotation & Gate 5 statistics (P3–P4):** `n >= 200` dual annotation ($\kappa \ge 0.75$), all 6 ablations, `B=10,000` bootstrap, and Holm–Bonferroni correction.
5. **Publish clean-tree release package (P5).**
