# Experiment Results Summary — Recalculated (2026-12-09 audit)

All values below were **recalculated independently from raw files** during this audit where raw predictions exist.
Stored JSON values are shown only where recalculation was impossible (and marked as such).
Full designs/licences/provenance: `experiments/README.md`. Headline comparison: `docs/research/evaluation/evaluation-comparison.md`.

## 1. RGB retrieval ranking (proxy) — executed; interpretation INVALID as retriever comparison (F1/F2)

Candidate pool per query = positive+negative passages as given. LEX = TF-IDF cosine; EMB = bge cosine
(**queries embedded without BGE query prefix — handicapped, F2**); EMB+RERANK = EMB top-20 → MiniLM cross-encoder.

| Subset | Method | Recall@1 | Recall@3 | Recall@5 | MRR | Answer in top-1 |
|---|---|---|---|---|---|---|
| en_refine (n=300) | LEX | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.9967 |
| en_refine (n=300) | EMB | 0.7733 | 0.9467 | 0.9800 | 0.8631 | 0.7700 |
| en_refine (n=300) | EMB+RERANK | 0.6700 | 0.9033 | 0.9700 | 0.7955 | 0.6667 |
| en_fact (n=100) | LEX | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| en_fact (n=100) | EMB | 0.5800 | 0.8700 | 0.9500 | 0.7337 | 0.8400 |
| en_fact (n=100) | EMB+RERANK | 0.5900 | 0.8400 | 0.9400 | 0.7298 | 0.8500 |

Paired (stored; ΔMRR arithmetic independently verified, per-query raw **not saved** — F6):
refine EMB−LEX ΔMRR −0.1369 (95% CI −0.1651..−0.1071, bootstrap p≈0, B=2,000); RERANK−EMB −0.0676 (p=0.001);
McNemar hit@3 EMB-vs-LEX: discordants 0 vs 16, exact p=3.05e-05.
fact EMB−LEX −0.2663 (CI −0.3297..−0.2047); RERANK−EMB −0.0039 (p=0.938, n.s.); McNemar 0 vs 13, p=2.44e-04.

**Auditor verdict:** numbers internally consistent; **not credible as retriever-quality evidence** (pool leakage F1 + EMB handicap F2).

## 2. HaluEval-QA discrimination (proxy) — executed; FULLY RECALCULATED from raw pairs ✓

Sample: every 5th of 10,000 (n=2,000). Score(right) vs score(hallucinated) given knowledge; tie = 0.5.

| Method | Pairwise accuracy (recalc) | Independent bootstrap 95% CI | Stored CI | Match |
|---|---|---|---|---|
| LEX | 0.5477 | [0.5252, 0.5697] | [0.5259, 0.5696] | ✓ |
| EMB | 0.3780 | [0.3570, 0.4000] | [0.3567, 0.3993] | ✓ |
| RERANK | 0.3675 | [0.3465, 0.3890] | [0.3464, 0.3886] | ✓ |

McNemar (independent exact binomial): EMB-vs-LEX discordants 114 vs 453, p=8.8e-49 (stored chi²-corrected 9.9e-46 — same conclusion);
RERANK-vs-EMB 184 vs 205, p=0.3106 (stored 0.31056 ✓).
**Verdict:** recalculation PASS. Substantive finding stands: relevance proxies are below chance at discriminating gold vs hallucinated answers (F4).

## 3. RAGTruth sentence detection — NOT VERIFIED (incomplete)

Design frozen (threshold on first 1,500 train responses → full 2,700-response test; EMB and two-stage RERANK proxies).
At audit time the run had consumed >90 CPU-minutes with no output file and no checkpointing (F5).
Dataset recount ✓: train 15,090 (labelled 6,721) / test 2,700 (labelled 943); spans by type:
Evident Baseless Info 6,237 · Evident Conflict 5,324 · Subtle Baseless Info 2,527 · Subtle Conflict 201 (total 14,289).
**No detection metrics exist yet. Do not cite any.**

## 4. RAGBench / ALCE / TimeQA / FreshQA / auxiliary — NOT RUN (data acquired + analyzed)

| Dataset | Acquired | Recount verified | Experiment |
|---|---|---|---|
| RAGBench samples | 4 configs ×100 validation + ×100 test rows (datasets-server) | 8 files present | NOT RUN (script ready) |
| ALCE | tar 451,297,280 B extracted | ASQA 948 / QAMPARI 1,000 / ELI5 1,000 per file ✓ | NOT RUN (needs generator+NLI judge) |
| TimeQA sample | 500 test rows | 500/500 `hard` ✓ (ordering artifact) | NOT RUN (needs generator) |
| FreshQA | 600-row sheet CSV | never 225 · slow 220 · fast 155 ✓ | NOT RUN (needs live generation); sheet-version ambiguity F8 |
| NQ / HotpotQA / FEVER samples | 100 rows each (mirrors) | schemas recorded | NOT RUN (auxiliary by design) |
| WikiContradict | **not obtained** | — | BLOCKER: no source located |

## 5. Engineering test evidence (independently rerun this audit)

| Suite | Result |
|---|---|
| Backend pytest (full, mocked stores) | **991 passed**, 9 warnings |
| Frontend Vitest (full) | **112 passed (24 files)** |
| Frontend ESLint (`--max-warnings 0`) | clean (exit 0) |
| Freeze manifest hashes (models.yaml + both ONNX) | **verified matching** (manifest at commit `c39bfb0`, `dirty:true`) |

Live-stack behavior: NOT VERIFIED in any session (all service ports unreachable).

## 6. Credibility summary per result

| Result | Recalculated? | Credible as stated? |
|---|---|---|
| HaluEval discrimination (all three methods) | Yes — exact match | **Yes**, as a proxy-detector negative result |
| RGB within-pool ranking gaps | Internal consistency only (F6) | **No** — leakage (F1) + EMB handicap (F2); do not cite as retriever comparison |
| Dataset counts/licences (MIT sets) | Yes — recounts match | Yes |
| RAGTruth detection | No output exists | **No numbers to cite** |
| Everything generation/citation/wrong-version-answering | Not run | No claims supported |
