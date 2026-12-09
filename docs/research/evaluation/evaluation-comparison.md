# Evaluation Comparison — All Experiment Reports (2026-12-09)

Generated from raw results in `experiments/results/` (never hand-edited). RAGTruth sentence-detection was still running at generation time and is marked IN PROGRESS; RAGBench support detection had not been run. All methods are offline retrieval/detector proxies (LEX TF-IDF · EMB bge-small ONNX · EMB+RERANK MiniLM cross-encoder) — **not** generation, Self-RAG, CRAG, or T-Full. See `experiments/README.md` for designs, licences, and blockers.

## 1. Headline metrics by dataset × method

| Dataset (n) | Method | Primary metric(s) | Value | Notes |
|---|---|---|---|---|
| RGB en_refine retrieval ranking (n=300) | LEX | Recall@1 / @3 / @5 · MRR | 1.0000 / 1.0000 / 1.0000 · 1.0000 | Answer in top-1 passage 0.997 — see leakage note |
| RGB en_refine retrieval ranking (n=300) | EMB | Recall@1 / @3 / @5 · MRR | 0.7733 / 0.9467 / 0.9800 · 0.8631 | Paired ΔMRR EMB−LEX -0.1369 (95% CI -0.1651..-0.1071, p=0.0) |
| RGB en_refine retrieval ranking (n=300) | EMB+RERANK | Recall@1 / @3 / @5 · MRR | 0.6700 / 0.9033 / 0.9700 · 0.7955 | Paired ΔMRR vs EMB -0.0676 (p=0.001); McNemar hit@3 EMB-vs-LEX p=3.05e-05 |
| RGB en_fact counterfactual ranking (n=100) | LEX | Recall@1 / @3 / @5 · MRR | 1.0000 / 1.0000 / 1.0000 · 1.0000 | Counterfactual-retrieval slice; same leakage caveat |
| RGB en_fact counterfactual ranking (n=100) | EMB | Recall@1 / @3 / @5 · MRR | 0.5800 / 0.8700 / 0.9500 · 0.7337 | Paired ΔMRR EMB−LEX -0.2663 (CI -0.3297..-0.2047) |
| RGB en_fact counterfactual ranking (n=100) | EMB+RERANK | Recall@1 / @3 / @5 · MRR | 0.5900 / 0.8400 / 0.9400 · 0.7298 | Paired ΔMRR vs EMB -0.0039 (p=0.938) — n.s. |
| HaluEval-QA pairwise discrimination (n=2000, every 5th of 10,000) | LEX | Pairwise accuracy right>hallucinated | 0.5477 (95% CI 0.526..0.570) | Chance = 0.500; EMB/RERANK below chance — relevance proxies prefer hallucinated full-sentence answers |
| HaluEval-QA pairwise discrimination (n=2000, every 5th of 10,000) | EMB | Pairwise accuracy right>hallucinated | 0.3780 (95% CI 0.357..0.399) | Chance = 0.500; EMB/RERANK below chance — relevance proxies prefer hallucinated full-sentence answers |
| HaluEval-QA pairwise discrimination (n=2000, every 5th of 10,000) | RERANK | Pairwise accuracy right>hallucinated | 0.3675 (95% CI 0.346..0.389) | Chance = 0.500; EMB/RERANK below chance — relevance proxies prefer hallucinated full-sentence answers |
| HaluEval-QA paired tests | — | McNemar EMB-vs-LEX · RERANK-vs-EMB | p=9.89e-46 · p=0.311 | RERANK−EMB not significant |
| RAGTruth sentence detection (test 2,700 responses) | EMB / EMB+RERANK | P / R / F1 · AUROC · conflict-vs-baseless recall | **IN PROGRESS** (background run at generation time) | Raw output will land in `results/ragtruth/ragtruth-detection.json` — not fabricated here |
| RAGBench support detection (4 configs ×100 val/test sampled) | EMB | F1 @ validation-tuned threshold · AUROC | **NOT RUN** this session | Sampled raw rows in `data/ragbench/`; script `--only ragbench` ready |
| ALCE citation scoring (ASQA 948 · QAMPARI 1,000 · ELI5 1,000) | — | Citation P/R | **NOT RUN** (needs generator + citation-NLI) | Data downloaded+extracted; schemas in `dataset-analysis.json` |
| TimeQA (500-row test sample, all hard) · FreshQA (600 rows) | — | Temporal QA accuracy | **NOT RUN** (needs generator) | Schemas/counts in `dataset-analysis.json` |

## 2. Interpretation (evidence-bounded)

- **RGB LEX = 1.000 Recall@1 is a pool-construction artifact suspect, not a retriever ranking result:** positives were retrieved for the query by the benchmark builders, so lexical overlap separates the pool by construction. Within-pool comparisons on RGB therefore have weak external validity for open-corpus retrieval. EMB+RERANK *hurting* on refine (ΔMRR −0.068, p=0.001) likewise reflects this pool, not reranker quality in general.
- **HaluEval:** relevance (EMB/cross-encoder) is an anti-correlated proxy for correctness on short gold answers vs fluent hallucinated sentences (0.378/0.368 < 0.5 chance). Any claim-deletion/verification design based on relevance alone is unsafe; entailment-style scoring is required — which needs an NLI model not available here.
- **No generation claim is supported by anything in this table.** Hallucination-reduction, citation-reliability, and wrong-version *answering* (vs ranking/detection proxies) remain untested until a generator + decoupled verifier run exists (Gates 3–5).

## 3. Dataset inventory (downloaded this session)

| Dataset | Records obtained | Licence | Status |
|---|---|---|---|
| RAGTruth | 17,790 responses (train 15,090 / test 2,700); 14,289 spans | MIT (repo) | Full data in `data/ragtruth/`; detection IN PROGRESS |
| HaluEval-QA | 10,000 pairs | MIT | Sample n=2,000 run (above) |
| RGB en_refine / en_fact / en_int (+ unrefined en for provenance) | 300 / 100 / (int file) queries | Other/NOASSERTION; prior survey CC BY-NC-SA 4.0 — verify before redistribution | refine+fact ranking run |
| RAGBench | 4 configs ×100 val + ×100 test sampled rows | Server licence field empty — unverified | Raw rows in `data/ragbench/`; experiment NOT RUN |
| ALCE | 948 + 1,000 + 1,000 (× retriever files) | MIT | Tar 451,297,280 B downloaded+extracted; NOT RUN |
| TimeQA (hugosousa mirror) | 500 test rows (all hard) | Unverified (mirror) | Analyzed only |
| FreshQA (Google Sheet CSV) | 600 rows | Apache-2.0 (repo) | Analyzed only |
| NQ-open / HotpotQA / FEVER (auxiliary mirrors) | 100 sampled rows each | Mirrors; originals per prior survey | Schemas only |
| WikiContradict | **0 — not obtained** | — | BLOCKER: no GitHub/HF source found |
| CRUD-RAG | Not downloaded | Apache-2.0 badge | Excluded by design (Chinese benchmark) |

Raw per-file evidence: `experiments/results/*.json`, `halueval/halueval-pairs.csv`; designs + licences in `experiments/README.md`.
