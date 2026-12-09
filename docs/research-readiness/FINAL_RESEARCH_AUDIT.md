# Final Research Audit — TrustRAG (Independent Peer-Review Audit)

- **Date:** 2026-12-09 · **Auditor role:** independent peer-review research auditor (separate from all prior sessions)
- **Scope:** all prior reports in `docs/research-readiness/`, roadmap/checklist, implementation evidence, datasets under
  `experiments/data/`, raw experimental results under `experiments/results/`. **No application code changed.**
- **Recalculation performed:** HaluEval fully recalculated from raw `halueval_pairs.csv`; RGB checked for internal
  consistency (per-query raw rankings were **not saved** — see F6); all dataset counts recounted from raw files;
  freeze-manifest hashes recomputed; full test suites rerun (backend **991 passed**, frontend **112 passed**, lint clean).

## Verdicts

| Dimension | Verdict | One-line basis |
|---|---|---|
| **Engineering** | **PARTIAL** | Unit/mocked evidence strong and independently reproduced (991 backend + 112 frontend + lint, this audit). Live-stack behavior NOT VERIFIED (all provider/store ports down in every session). Roadmap I-06/I-08/I-10/I-11/I-14 remain partial vs their own acceptance text; branch unprotected; dev-key fallback remains in compose. |
| **Research contribution (novelty)** | **NOT VERIFIED** | No experiment tests T-Full against any baseline. Claim-targeted verification with temporal/provenance constraints is an untested hypothesis (H1–H3), not an established contribution. Asserting novelty now would fail review. |
| **Experiments** | **PARTIAL** | RGB ranking + HaluEval discrimination executed and (HaluEval) independently recalculated exactly. RAGTruth detection still running after >90 CPU-minutes with no checkpoint/output; RAGBench/ALCE/TimeQA/FreshQA experiments NOT RUN. Executed experiments measure relevance proxies on artifact-prone pools, not the pipeline. |
| **Reproducibility** | **PARTIAL** | Scripts + HaluEval raw pairs + verified hashes/manifest support recomputation. Gaps: RGB per-query rankings not saved (MRR/bootstrap not independently recalculable), datasets gitignored with mirror provenance (TimeQA/FEVER/HotpotQA), FreshQA sheet version ambiguous, manifest generated `dirty:true`. |
| **Publication readiness** | **FAIL** (as a submission today) | Gates 2–6 incomplete: no frozen full test splits, no B1–B5/T-Full, no blind human evaluation or κ, no pipeline metrics/ablations, WikiContradict unobtainable from located sources. This is a "not yet", not a quality judgment on the engineering. |

## Findings (methodological weaknesses, leakage, unfairness, unsupported claims)

- **F1 — RGB pool-construction leakage (critical for interpretation).** LEX Recall@1 = 1.0000 on both refine (n=300) and fact (n=100), answer-in-top1 = 0.997/1.000. RGB positives were retrieved for the query by the benchmark builders; lexical overlap therefore separates the pool by construction. Within-pool LEX≫EMB≫EMB+RERANK gaps measure pool construction, not retriever quality in any open corpus. The comparison report flags this; any downstream citation of RGB numbers without the caveat would be misleading.
- **F2 — EMB baseline handicapped in RGB script (baseline unfairness).** `rgb_retrieval.py` embeds queries with `embed_documents` (`is_query=False`), so the BGE query instruction prefix is never applied, while passages use the document path. EMB RGB scores are thus lower bounds and the EMB−LEX gap is overstated (direction of F1's conclusion unaffected; magnitude untrustworthy).
- **F3 — Transductive TF-IDF fits.** RGB vectorizer is fit on the evaluated pools themselves; HaluEval's is fit including the answers being scored. IDF leakage is mild but nonzero and undisclosed in the original result JSONs (disclosed here and in `experiments/README.md` designs).
- **F4 — HaluEval relevance≠entailment, with a length confound.** Recalculated pairwise accuracy: LEX 0.5477, EMB 0.3780, RERANK 0.3675 (chance 0.5; independent bootstrap CIs match stored values). Gold answers are short spans; hallucinated answers are fluent full sentences with more lexical/semantic overlap with knowledge. Relevance proxies are therefore *anti*-correlated with correctness here — a genuine negative result about proxy detectors, and a warning against any relevance-based claim filtering.
- **F5 — RAGTruth experiment incomplete and uncheckpointed.** Sentence-splitting regex will mis-split abbreviations/decimals (noisy sentence labels); Data2txt sources are dicts flattened by joining leaf values in key order (arbitrary text). The run has consumed >90 CPU-minutes (wrapper throughput ≈12 texts/s at lean-tier micro-batching; ~160k texts to embed) with **no intermediate output or resume capability**. Status at audit: NOT VERIFIED. Owner decision needed: let run, subsample pre-registered, or batch-tune embedding micro-batch size (changing wrapper config = implementation change, out of scope here).
- **F6 — RGB raw predictions not preserved.** Only aggregate JSON (metrics, bootstrap, McNemar counts) was saved; per-query rankings/scores were not. Internal consistency verified (ΔMRR stored == metrics arithmetic; McNemar discordants consistent), but independent recalculation of MRR/bootstrap is impossible. HaluEval, by contrast, saved per-pair scores and recalculates exactly.
- **F7 — Convenience sampling biases.** RAGBench: first-100-rows offset samples (file ordering unknown, not random). TimeQA: offsets 0–500 are 500/500 `hard` (ordering artifact; recount verified) — any TimeQA number would describe hard-only slice. HaluEval every-5th is deterministic and defensible but inherits file ordering.
- **F8 — Mirror provenance and licence gaps.** TimeQA (`hugosousa/TimeQA`), FEVER (`copenlu/fever_gold_evidence`), HotpotQA (`lucadiliello/hotpotqa`) are unaudited HF mirrors; server licence fields empty. RAGBench licence field empty via API (card licence unverified). RGB licence = "Other"/NOASSERTION (prior survey: CC BY-NC-SA 4.0 — unverified this audit). FreshQA: README links several spreadsheets; the first-exported sheet (600 rows) was taken without confirming it is the canonical current version. ALCE/RAGTruth/HaluEval licences are solid (MIT, verified at source).
- **F9 — Multiple comparisons uncorrected.** Holm–Bonferroni is implemented and unit-tested but never applied; bootstrap used B=2,000 (checklist requires B=10,000). With few comparisons so far the practical risk is low, but reported p-values are uncorrected.
- **F10 — Missing experiments are the load-bearing ones.** No B1–B5, no T-Full, no identical-budget generation, no ALCE citation scoring, no wrong-version *answering*, no selective-risk/AUARC on system outputs, no systems latency breakdown, no blind human annotation/κ, 5 of 6 ablations absent. The executed proxy experiments cannot substitute for any of these.
- **F11 — Unsupported/overclaimed statements in prior docs.** (a) Roadmap header "I-01–I-14 complete" overstates I-06/I-08/I-10/I-11/I-12/I-14 (see IMPLEMENTATION_VERIFICATION_REPORT). (b) `FINAL_READINESS_REPORT.md` is stale (HEAD `9dee169`, pre-implementation of I-01+). (c) `PROGRESS.md`/`REMEDIATION_PLAN.md`/`FRONTEND_AUDIT.md` (untracked) describe pre-implementation states. (d) Checklist Gate-1 ticks are correctly scoped (I-01–I-03 only). (e) No prior report fabricates metrics — spot-checked numbers all recounted/recalculated consistently.
- **F12 — Live behavior never verified.** Every audit session found all localhost service ports (API, web, Ollama, MLX, Qdrant) unreachable. All "working" evidence is unit/mocked/module-probe level. Production readiness also remains blocked by the verified facts: branch protection absent (previously verified 404), compose dev-key fallback present.

## What is solid (auditor-confirmed)

- Test suites independently rerun: backend 991 passed, frontend 112 passed, lint exit 0.
- HaluEval numbers reproduce exactly from raw CSV (accuracies, CIs, McNemar conclusions; independent exact-binomial p=8.8e-49 vs stored chi²-corrected 9.9e-46 for EMB-vs-LEX — same conclusion, branch-appropriate).
- All dataset counts recount exactly (RAGTruth 17,790 / spans 14,289 by type; HaluEval 10,000; RGB 300/100/100; TimeQA sample 500 all-hard; FreshQA 600 by fact-type; ALCE 948/1,000/1,000 per file).
- Freeze manifest hashes verify: `models.yaml` sha256 and both ONNX weight sha256s recomputed and matching.
- Honest-peers check: limitations, leakage suspects, and NOT RUN items were disclosed in the comparison/README/checklist before this audit found them independently — no concealment detected.

## Auditor recommendation

Do not submit or claim research results from the current evidence base. The fastest path to a defensible eval is:
finish-or-subsample RAGTruth properly (checkpointed, batched), fix the RGB EMB query-prefix unfairness and save per-query raw rankings, then stand up the generator+verifier stack for B1–B5/T-Full. Details and ordering in `REMAINING_PUBLICATION_GAPS.md`.
