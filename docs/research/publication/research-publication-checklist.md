# TrustRAG Peer-Reviewed Publication Readiness Checklist

- **Target Claim Scope:** Bounded evaluation of whether **claim-targeted verification with temporal & provenance constraints (`T-Full`)** improves factual precision, citation alignment, and obsolete/conflicting document detection over non-adaptive, reranked, single-pass NLI, Self-RAG, and CRAG baselines.
- **Companion Plan:** [research-gap-and-evaluation-plan.md](../planning/research-gap-and-evaluation-plan.md)
- **Status:** **1 / 6 Gates Complete** — Engineering prerequisites (`I-01`–`I-03` plus `I-04`–`I-14`) verified and committed; Gate 4/5/6 offline tooling ([statistics.py](../../../apps/api/tests/eval/statistics.py), [freeze_manifest.py](../../../scripts/eval/freeze_manifest.py)) is implemented and unit-tested. External benchmark evaluation & blind human annotation (Gates 2–6) remain for publication execution.
- **2026-12-09 progress (experiments session):** Datasets acquired under repo-root `experiments/data/` (raw downloads gitignored; provenance/licences in `experiments/README.md`); offline proxy experiments run and preserved in `experiments/results/` (comparison: [`docs/research/evaluation/evaluation-comparison.md`](../../../docs/research/evaluation/evaluation-comparison.md), commit `c39bfb0`). **No generation, Self-RAG/CRAG, T-Full, or human annotation has been run** (no LLM/NLI stack available) — items below are ticked only where evidence exists. Still **1/6 gates complete**; Gates 2/4/5/6 advanced partially as annotated per item.
- **2026-12-09 independent audit** ([final-research-audit.md](../audit/final-research-audit.md)): Engineering **PARTIAL** · Research contribution **NOT VERIFIED** · Experiments **PARTIAL** · Reproducibility **PARTIAL** · Publication readiness **FAIL** (as a submission today). Metrics recalculated where raw data exist (HaluEval exact ✓; RGB internal-consistency only — per-query raw not saved; dataset counts + manifest hashes verified ✓). Key findings: RGB pool leakage, EMB query-prefix handicap in RGB script, RAGTruth run incomplete/uncheckpointed, mirror-provenance + FreshQA sheet-version gaps. Ordered remaining work: [remaining-publication-gaps.md](../planning/remaining-publication-gaps.md); recalculated evidence: [experiment-results-summary.md](../evaluation/experiment-results-summary.md).

---

## Gate 1 — Mandatory Engineering & Evaluator Integrity Prerequisites

- [x] **Resolve `I-01` (Evaluation Runner & Unit Suite):** Fixed `scripts/eval/run_baseline_eval.py` (`--judge-profile`, `score_retrieval` contract, separate accept/client/server latencies); `apps/api/tests/eval/test_baseline_runner.py` passes (`fd71548`).
- [x] **Resolve `I-02` (Unpolluted Provenance Capture):** Separated **initial reranked KB candidate ranks** (`(chunk_id, document_id, version_id, score)`) from downstream claim-targeted retrieval records, and persisted exact `[Segment N] -> chunk_id` segment mapping (`fd71548`, plus live Qdrant `chunk_id` fallback in `5a3cd2f`).
- [x] **Resolve `I-03` (Break Verifier Circularity & Stamp Runtime Metadata):** Prevented silent `<= 2B` self-verification without warning/decoupling; enforced contradiction-consistency checks in NLI coercion (`reconcile_verdict_with_explanation`); recorded exact `verification_provider` and `verification_model` in `config_snapshot` (`fd71548`).
- [x] **Separate Regression Smoke from Benchmark Evidence:** Labeled the 27-query `baseline_v1.jsonl` corpus as an internal unit/regression fixture only and aligned `q006` and `q009` queries with their fixture snippets and answer keywords. Never cite `baseline_v1` as primary benchmark proof.

---

## Gate 2 — Benchmark Selection, Train/Dev/Test Isolation & Leakage Prevention

- [ ] **Freeze Held-Out Test Splits (0% Prompt/Threshold Tuning on Test):** *(partial — see per-dataset notes; WikiContradict not obtained)*
  - [x] **RAGTruth Test** (`~2,700` samples; QA / Summarization / Data-to-Text human span-level hallucination attribution) — *full corpus downloaded (`experiments/data/ragtruth/`, MIT); experiment tunes threshold on first 1,500 train responses only, frozen for test (**detection run completed 2026-12-09 (1h07m) and independently recalculated exact: EMB P=0.070/R=0.750/F1=0.128, AUROC 0.294 as-run (polarity-inverted; inverted AUROC 0.706 exploratory) — see evaluation-comparison.md. Sentence-detection proxy only, not Span F1 of generated answers**).*
  - [ ] **RAGBench Test** (`CC BY 4.0`, multi-domain TRACe Relevance / Adherence / Completeness) — *sampled rows only (4 configs ×100 test, datasets-server API); licence field empty via server API, unverified; TRACe judging needs an LLM judge.*
  - [ ] **ALCE Test** (`ASQA` / `QAMPARI` / `ELI5`, human-verified Citation Precision & Citation Recall) — *data tar (451,297,280 B, MIT) downloaded+extracted; citation scoring NOT RUN (needs generator + citation NLI).*
  - [ ] **WikiContradict** (`253` instances + `55` human-eval subset, explicit/implicit passage contradiction) — *BLOCKER: no GitHub repo (0 search results) and no HF dataset located 2026-12-09.*
  - [x] **RGB English Subset** (`AAAI 2024`, Negative Rejection & Counterfactual Robustness) — *`en_refine.json` (300) + `en_fact.json` (100) obtained and ranking-run; unrefined `en.json` retained for provenance only. Negative-rejection generation NOT RUN; pool-leakage caveat in comparison.*
  - [ ] **TimeQA Hard Test** & **FreshQA** (`false-premise`, `slow`, `fast` post-cutoff temporal validity) — *samples obtained (TimeQA test 500 rows, all hard, mirror provenance unverified; FreshQA 600-row CSV, fact-type mix recorded); answering NOT RUN.*
  - [ ] **Auxiliary Sanity Benchmarks:** **Natural Questions Dev/Test** (null/abstention), **HotpotQA Distractor** (multi-hop), **FEVER** (isolated NLI calibration only — **not** end-to-end RAG) — *100-row samples obtained via HF mirrors; schemas recorded, no experiment run, not frozen.*
  - [x] **Verify Exclusions Documented:** Explicitly exclude **CRUD-RAG** (Chinese-language news benchmark) from primary English evaluation and note limitations of synthetic **HaluEval** splits. — *documented in `experiments/README.md` (CRUD-RAG Apache-2.0 badge verified, excluded on language/scope; HaluEval synthetic-negative caveat recorded).*
- [ ] **Strict Dev-Only Calibration:** Tune hyperparameters (`abstain_below`, `fusion_top_k`, `max_context_chunks`, NLI batch size, CRAFT prompt wording) **exclusively** on `RAGBench Validation`, `FEVER labelled_dev`, and a held-out split carved from `RAGTruth Train`. — *protocol followed in offline proxy experiments (train/validation-only tuning); full pipeline hyperparameters NOT calibrated (no pipeline runs).*
- [ ] **Parametric Leakage & Version Controls:** Document knowledge cutoffs of every generator model (`Llama-3.2-3B`, `Qwen3-4B`, frontier API model) and verify post-cutoff / multi-version superiority using `FreshQA`, `RGB`, and versioned enterprise document pairs (`2024`–`2026`). — *FreshQA/RGB data acquired; generator cutoffs not yet documented (no generators run).*

---

## Gate 3 — Identical-Budget Baseline Implementation

All systems must run over the **exact same chunker (`sliding_window`, 512/64)**, **embedding model (`BAAI/bge-small-en-v1.5` 384-d ONNX)**, **BM25/IDF Qdrant hybrid index**, **generator models** (one open local 3B–4B + one stronger frontier/cloud generator), and **token/decoding settings (`temperature=0.0`)**:

> **Status 2026-12-09:** NOT implemented. Only retrieval/detector *proxies* (LEX TF-IDF, EMB bge cosine, EMB+RERANK cross-encoder) were run on RGB/HaluEval pools. No B1–B5 generation baseline and no T-Full run exists (no LLM/NLI stack). Do not read proxy numbers as B1/B2 results. *Audit F2: RGB EMB queries were embedded via `embed_documents` (no BGE query prefix) — EMB proxy numbers are handicapped lower bounds.*

- [ ] **B1 — Vanilla Hybrid RAG (No Verification):** Single-pass hybrid retrieval (`k=3` and `k=8`) + CRAFT prompt without decomposition/NLI.
- [ ] **B2 — Hybrid + Cross-Encoder Reranker:** TrustRAG's `ms-marco-MiniLM-L-6-v2` ONNX reranker (`top-20 -> top-3` / `top-8`) without atomic claim NLI.
- [ ] **B3 — Single-Pass Faithfulness Filter (`FActScore`-style / Fixed-Context NLI):** Decomposes draft claims and checks strictly against the initial served `k` chunks without claim-targeted re-retrieval or recovery iterations.
- [ ] **B4 — Self-RAG (`Asai et al., ICLR 2024`):** Critique/reflection retrieval-and-support baseline under identical index and context budgets.
- [ ] **B5 — CRAG (`Yan et al., 2024`):** Retrieval-correctness grading + corrective re-retrieval baseline without claim-level decomposition/NLI.
- [ ] **T-Full — Remediated TrustRAG:** Full pipeline (`I-02` provenance + `I-03` decoupled verifier + `I-05` temporal propagation & claim deduplication), reported alongside pre-fix behavior where relevant as a controlled ablation anchor.

---

## Gate 4 — Independent Human Evaluation (Zero Circularity)

- [x] **Non-Circular Evaluator Rule:** Never rely solely on an LLM judge (especially never the same model family as the generator) as ground truth for faithfulness or contradiction claims. — *applied in all experiments to date: ground truth is human dataset labels (RAGTruth spans, HaluEval pair labels, RGB answer-bearing flags); no LLM judge used anywhere.*
- [ ] **Blind Dual Human Annotation (`n >= 200` Stratified Sample):**
  - Sample queries equally across **Factual/Multi-Hop**, **Temporal/Superseded Version**, **Conflicting Multi-Document**, and **Unanswerable/False-Premise** strata.
  - Strip model/system names and randomize presentation order across `B1`–`B5` & `T-Full`.
  - Score: (a) atomic factual precision, (b) inline citation entailment (`ALCE` rubric), (c) wrong-version/contradiction handling, (d) abstention appropriateness.
- [ ] **Inter-Annotator Agreement & Adjudication:** Measure and report **Cohen's $\kappa$ / Fleiss' $\kappa$** across dual annotators (**target $\kappa \ge 0.75$**), with blind third-reviewer adjudication for disagreements.

---

## Gate 5 — Metrics, Ablations & Statistical Significance

- [ ] **Complete Metric Reporting (No Selective Cherry-Picking):**
  - [ ] **Retrieval:** `Recall@k`, `Precision@k`, `HitRate@k`, `MRR` at both `k=3` and `k=8` using un-compressed candidate ranks (`I-01` / `I-02`). — *partial: RGB pools report Recall@{1,3,5}+MRR with pool-leakage caveat; served-context k=3/k=8 protocol NOT RUN.*
  - [ ] **Factuality & Citation:** RAGTruth Span F1, FActScore Atomic Precision, Unsupported (`NEUTRAL`) + Contradicted rates on *both* final delivered answers and withheld/repaired drafts, plus **ALCE Citation Precision / Recall** & Version-Match rate. — *RAGTruth sentence-detection proxy complete 2026-12-09 (as-run F1 0.128 EMB / 0.118 EMB+RERANK, polarity-inverted, inverted AUROC 0.706/0.709 exploratory; not Span F1 of generated answers); ALCE NOT RUN.*
  - [ ] **Selective Risk & Abstention:** Answerable Coverage (`Completed%`), Unanswerable Abstention TPR, False-Abstention FPR, Accuracy–Rejection Curve, and **AUARC** (reporting matched-coverage comparisons so selective abstention cannot disguise accuracy drops). — *statistics functions implemented+unit-tested; NOT applied to system outputs (no system outputs exist).*
  - [ ] **Systems Cost & Latency (`I-08` / `I-09`):** `p50` / `p95` separated into Accept (`ms`), Server (`ms`), Retrieval (`ms`), Generation (`ms`), Verification (`ms`), LLM calls/query, actual prompt+completion tokens/query, and peak RAM/swap telemetry. — *token telemetry implemented (I-09 verified); latency benchmark NOT RUN (I-08 partial).*
- [ ] **Mandatory Single-Factor Ablations:**
  - [ ] `w/o Claim Decomposition` (passage NLI vs atomic claims)
  - [ ] `w/o Claim-Targeted Retrieval` (initial `k=8` / reranked context vs secondary claim search)
  - [ ] `Temporal Filter in Targeted Retrieval: Off vs Propagated`
  - [x] `ONNX Cross-Encoder Reranker: Off vs On` — *retrieval-proxy slice only: EMB vs EMB+RERANK on RGB refine/fact pools (ΔMRR refine −0.068 p=0.001; fact −0.004 p=0.938 n.s.), pool-leakage caveat applies. Pipeline-level ablation NOT RUN.*
  - [ ] `Verifier Coupling: Same 3B Model vs Decoupled Specialist / Stronger NLI Verifier`
  - [ ] `Recovery Budget: 0 vs 1 vs 2 Attempts`
- [ ] **Statistical Significance:**
  - [x] **McNemar's test** (exact binomial when discordant counts `< 25`) for paired binary outcomes (exact correctness, abstention, conflict detection). — *implemented (exact-binomial + chi² branches, unit-tested) and applied: RGB hit@3 EMB-vs-LEX, HaluEval EMB/RERANK-vs-LEX paired comparisons. Independent audit recalculation from raw pairs matches (HaluEval exact p=8.8e-49 vs stored chi² 9.9e-46, same conclusion).*
  - [ ] **Paired Bootstrap Resampling (`B = 10,000`)** with 95% confidence intervals and two-sided $p$-values for continuous metrics (`MRR`, `FActScore`, `Citation F1`, `AUARC`). — *applied at B=2,000 for RGB ΔMRR; HaluEval CIs independently recalculated by audit (match). B=10,000 NOT YET RUN.*
  - [ ] **Holm–Bonferroni correction** across multi-baseline/ablation comparisons per metric family ($\alpha = 0.05$). — *function implemented+unit-tested; NOT YET APPLIED across a comparison family (too few comparisons so far; audit F9).*

---

## Gate 6 — Reproducibility & Limitations Disclosure Package

- [x] **Artifact Freeze:** Pin exact `git` commit SHA, `apps/api/config/models.yaml` digest, Qdrant collection schema, SHA-256 hashes of ONNX weights (`bge-small-en-v1.5.onnx`, `reranker-ms-marco-MiniLM-L-6-v2_int8.onnx`), decoding settings (`temperature=0.0`, seed), and unmodified benchmark runner scripts (`scripts/eval/`). — *manifest generated 2026-12-09 at commit `c39bfb0` ([`experiments/results/freeze-manifest.json`](../../../experiments/results/freeze-manifest.json)); recorded `dirty:true` — re-freeze clean-tree before submission. Qdrant schema pinning unverified in manifest. Auditor recomputed models.yaml + both ONNX sha256s: all match manifest.*
- [ ] **Raw Prediction & Trace Release:** Export anonymized raw prediction JSONLs and human annotation rubrics under a versioned release directory (`docs/evaluation/results/`). — *partial: raw results preserved in `experiments/results/` (JSON/CSV; RAGTruth predictions pending run completion); not yet a versioned release, no annotation rubrics (Gate 4 not run).*
- [x] **Honest Limitations Section:** Explicitly document 4-bit `<= 3B` local model quantization failures & JSON instability, verification latency domination (`~70–85%` of server runtime under single-GPU serialization), English-only retrieval embeddings (`bge-small-en-v1.5`), and domain shift between static Wikipedia/news benchmarks and live temporal enterprise corpora. — *documented in [research-gap-and-evaluation-plan.md](../planning/research-gap-and-evaluation-plan.md) §3.6, [final-readiness-report.md](../archive/final-readiness-report.md), and `experiments/README.md` blockers (incl. RGB pool leakage, HaluEval synthetic negatives, mirror provenance).*
