# TrustRAG Peer-Reviewed Publication Readiness Checklist

- **Target Claim Scope:** Bounded evaluation of whether **claim-targeted verification with temporal & provenance constraints (`T-Full`)** improves factual precision, citation alignment, and obsolete/conflicting document detection over non-adaptive, reranked, single-pass NLI, Self-RAG, and CRAG baselines.
- **Companion Plan:** [RESEARCH_GAP_AND_EVALUATION_PLAN.md](RESEARCH_GAP_AND_EVALUATION_PLAN.md)
- **Status:** **1 / 6 Gates Complete** — Engineering prerequisites (`I-01`–`I-03` plus `I-04`–`I-14`) verified and committed; Gate 4/5/6 offline tooling ([statistics.py](../../apps/api/tests/eval/statistics.py), [freeze_manifest.py](../../scripts/eval/freeze_manifest.py)) is implemented and unit-tested. External benchmark evaluation & blind human annotation (Gates 2–6) remain for publication execution.

---

## Gate 1 — Mandatory Engineering & Evaluator Integrity Prerequisites

- [x] **Resolve `I-01` (Evaluation Runner & Unit Suite):** Fixed `scripts/eval/run_baseline_eval.py` (`--judge-profile`, `score_retrieval` contract, separate accept/client/server latencies); `apps/api/tests/eval/test_baseline_runner.py` passes (`fd71548`).
- [x] **Resolve `I-02` (Unpolluted Provenance Capture):** Separated **initial reranked KB candidate ranks** (`(chunk_id, document_id, version_id, score)`) from downstream claim-targeted retrieval records, and persisted exact `[Segment N] -> chunk_id` segment mapping (`fd71548`, plus live Qdrant `chunk_id` fallback in `5a3cd2f`).
- [x] **Resolve `I-03` (Break Verifier Circularity & Stamp Runtime Metadata):** Prevented silent `<= 2B` self-verification without warning/decoupling; enforced contradiction-consistency checks in NLI coercion (`reconcile_verdict_with_explanation`); recorded exact `verification_provider` and `verification_model` in `config_snapshot` (`fd71548`).
- [x] **Separate Regression Smoke from Benchmark Evidence:** Labeled the 27-query `baseline_v1.jsonl` corpus as an internal unit/regression fixture only and aligned `q006` and `q009` queries with their fixture snippets and answer keywords. Never cite `baseline_v1` as primary benchmark proof.

---

## Gate 2 — Benchmark Selection, Train/Dev/Test Isolation & Leakage Prevention

- [ ] **Freeze Held-Out Test Splits (0% Prompt/Threshold Tuning on Test):**
  - [ ] **RAGTruth Test** (`~2,700` samples; QA / Summarization / Data-to-Text human span-level hallucination attribution)
  - [ ] **RAGBench Test** (`CC BY 4.0`, multi-domain TRACe Relevance / Adherence / Completeness)
  - [ ] **ALCE Test** (`ASQA` / `QAMPARI` / `ELI5`, human-verified Citation Precision & Citation Recall)
  - [ ] **WikiContradict** (`253` instances + `55` human-eval subset, explicit/implicit passage contradiction)
  - [ ] **RGB English Subset** (`AAAI 2024`, Negative Rejection & Counterfactual Robustness)
  - [ ] **TimeQA Hard Test** & **FreshQA** (`false-premise`, `slow`, `fast` post-cutoff temporal validity)
  - [ ] **Auxiliary Sanity Benchmarks:** **Natural Questions Dev/Test** (null/abstention), **HotpotQA Distractor** (multi-hop), **FEVER** (isolated NLI calibration only — **not** end-to-end RAG)
  - [ ] **Verify Exclusions Documented:** Explicitly exclude **CRUD-RAG** (Chinese-language news benchmark) from primary English evaluation and note limitations of synthetic **HaluEval** splits.
- [ ] **Strict Dev-Only Calibration:** Tune hyperparameters (`abstain_below`, `fusion_top_k`, `max_context_chunks`, NLI batch size, CRAFT prompt wording) **exclusively** on `RAGBench Validation`, `FEVER labelled_dev`, and a held-out split carved from `RAGTruth Train`.
- [ ] **Parametric Leakage & Version Controls:** Document knowledge cutoffs of every generator model (`Llama-3.2-3B`, `Qwen3-4B`, frontier API model) and verify post-cutoff / multi-version superiority using `FreshQA`, `RGB`, and versioned enterprise document pairs (`2024`–`2026`).

---

## Gate 3 — Identical-Budget Baseline Implementation

All systems must run over the **exact same chunker (`sliding_window`, 512/64)**, **embedding model (`BAAI/bge-small-en-v1.5` 384-d ONNX)**, **BM25/IDF Qdrant hybrid index**, **generator models** (one open local 3B–4B + one stronger frontier/cloud generator), and **token/decoding settings (`temperature=0.0`)**:

- [ ] **B1 — Vanilla Hybrid RAG (No Verification):** Single-pass hybrid retrieval (`k=3` and `k=8`) + CRAFT prompt without decomposition/NLI.
- [ ] **B2 — Hybrid + Cross-Encoder Reranker:** TrustRAG's `ms-marco-MiniLM-L-6-v2` ONNX reranker (`top-20 -> top-3` / `top-8`) without atomic claim NLI.
- [ ] **B3 — Single-Pass Faithfulness Filter (`FActScore`-style / Fixed-Context NLI):** Decomposes draft claims and checks strictly against the initial served `k` chunks without claim-targeted re-retrieval or recovery iterations.
- [ ] **B4 — Self-RAG (`Asai et al., ICLR 2024`):** Critique/reflection retrieval-and-support baseline under identical index and context budgets.
- [ ] **B5 — CRAG (`Yan et al., 2024`):** Retrieval-correctness grading + corrective re-retrieval baseline without claim-level decomposition/NLI.
- [ ] **T-Full — Remediated TrustRAG:** Full pipeline (`I-02` provenance + `I-03` decoupled verifier + `I-05` temporal propagation & claim deduplication), reported alongside pre-fix behavior where relevant as a controlled ablation anchor.

---

## Gate 4 — Independent Human Evaluation (Zero Circularity)

- [ ] **Non-Circular Evaluator Rule:** Never rely solely on an LLM judge (especially never the same model family as the generator) as ground truth for faithfulness or contradiction claims.
- [ ] **Blind Dual Human Annotation (`n >= 200` Stratified Sample):**
  - Sample queries equally across **Factual/Multi-Hop**, **Temporal/Superseded Version**, **Conflicting Multi-Document**, and **Unanswerable/False-Premise** strata.
  - Strip model/system names and randomize presentation order across `B1`–`B5` & `T-Full`.
  - Score: (a) atomic factual precision, (b) inline citation entailment (`ALCE` rubric), (c) wrong-version/contradiction handling, (d) abstention appropriateness.
- [ ] **Inter-Annotator Agreement & Adjudication:** Measure and report **Cohen's $\kappa$ / Fleiss' $\kappa$** across dual annotators (**target $\kappa \ge 0.75$**), with blind third-reviewer adjudication for disagreements.

---

## Gate 5 — Metrics, Ablations & Statistical Significance

- [ ] **Complete Metric Reporting (No Selective Cherry-Picking):**
  - [ ] **Retrieval:** `Recall@k`, `Precision@k`, `HitRate@k`, `MRR` at both `k=3` and `k=8` using un-compressed candidate ranks (`I-01` / `I-02`).
  - [ ] **Factuality & Citation:** RAGTruth Span F1, FActScore Atomic Precision, Unsupported (`NEUTRAL`) + Contradicted rates on *both* final delivered answers and withheld/repaired drafts, plus **ALCE Citation Precision / Recall** & Version-Match rate.
  - [ ] **Selective Risk & Abstention:** Answerable Coverage (`Completed%`), Unanswerable Abstention TPR, False-Abstention FPR, Accuracy–Rejection Curve, and **AUARC** (reporting matched-coverage comparisons so selective abstention cannot disguise accuracy drops).
  - [ ] **Systems Cost & Latency (`I-08` / `I-09`):** `p50` / `p95` separated into Accept (`ms`), Server (`ms`), Retrieval (`ms`), Generation (`ms`), Verification (`ms`), LLM calls/query, actual prompt+completion tokens/query, and peak RAM/swap telemetry.
- [ ] **Mandatory Single-Factor Ablations:**
  - [ ] `w/o Claim Decomposition` (passage NLI vs atomic claims)
  - [ ] `w/o Claim-Targeted Retrieval` (initial `k=8` / reranked context vs secondary claim search)
  - [ ] `Temporal Filter in Targeted Retrieval: Off vs Propagated`
  - [ ] `ONNX Cross-Encoder Reranker: Off vs On`
  - [ ] `Verifier Coupling: Same 3B Model vs Decoupled Specialist / Stronger NLI Verifier`
  - [ ] `Recovery Budget: 0 vs 1 vs 2 Attempts`
- [ ] **Statistical Significance:**
  - [ ] **McNemar's test** (exact binomial when discordant counts `< 25`) for paired binary outcomes (exact correctness, abstention, conflict detection).
  - [ ] **Paired Bootstrap Resampling (`B = 10,000`)** with 95% confidence intervals and two-sided $p$-values for continuous metrics (`MRR`, `FActScore`, `Citation F1`, `AUARC`).
  - [ ] **Holm–Bonferroni correction** across multi-baseline/ablation comparisons per metric family ($\alpha = 0.05$).

---

## Gate 6 — Reproducibility & Limitations Disclosure Package

- [ ] **Artifact Freeze:** Pin exact `git` commit SHA, `apps/api/config/models.yaml` digest, Qdrant collection schema, SHA-256 hashes of ONNX weights (`bge-small-en-v1.5.onnx`, `reranker-ms-marco-MiniLM-L-6-v2_int8.onnx`), decoding settings (`temperature=0.0`, seed), and unmodified benchmark runner scripts (`scripts/eval/`).
- [ ] **Raw Prediction & Trace Release:** Export anonymized raw prediction JSONLs and human annotation rubrics under a versioned release directory (`docs/evaluation/results/`).
- [ ] **Honest Limitations Section:** Explicitly document 4-bit `<= 3B` local model quantization failures & JSON instability, verification latency domination (`~70–85%` of server runtime under single-GPU serialization), English-only retrieval embeddings (`bge-small-en-v1.5`), and domain shift between static Wikipedia/news benchmarks and live temporal enterprise corpora.
