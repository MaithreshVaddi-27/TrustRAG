# CiteLatch research experiments

For a quick application regression, use the [27-question fixture](../docs/evaluation/methodology.md). This directory covers separate research datasets, scripts and retained measurements.

Start with the [experiment matrix](../docs/agent-handoff/r04-experiment-matrix.md) and [decision log](../docs/agent-handoff/decision-log.md). Formal collection remains on hold. Use new output paths for approved analyses and keep original records, failed attempts and dataset manifests unchanged. A fresh checkout excludes the raw dataset directory and some live pilot records.

The [offline RAGTruth analysis](../docs/agent-handoff/r05-experiment-report.md) reports results under the original score direction. The [paired WikiContradict pilot](../docs/agent-handoff/p04-e4-paired-pilot.md) and the earlier unpaired pilot used different protocols. Report them separately.

## Local scoped run safeguards

The following protocol was prepared under configuration 1.32. Check the current [model settings](../apps/api/config/models.yaml) before interpreting or repeating any run.

Export `MLX_MODEL` for generation and a distinct cached `MLX_VERIFICATION_MODEL` for verification in both the runner and API environments. The scoped runner checks the local weight hashes, records the expected verifier revision and rejects a mismatched API snapshot. A snapshot alone cannot prove which weights served a request. Inspect the inference server’s load events as well.

E2, E3 and paired E4 require one fully indexed document per question with a matching SHA-256. Each E4 arm uses the same knowledge bases. Pass `--arm B2` or `--arm T-Full` to `e4_wikicontradict_live.py` with the corresponding server preset and separate output paths. Omitting the flag retains the historical unpaired mode. The E4 sequencer now runs both arms. New lexical checks strip citation markers. Report mentions only on completed answers and include abstentions in delivery counts.

The [D-028 input freeze](../docs/agent-handoff/p04-e2-input-freeze.md) supersedes D-024 for ASQA. Development draws up to 120 retain the original behavior. Larger ASQA draws exclude all 135 questions from two pilots. The 400-question draw must match the [approved indices](results/e2-preparation-20261215/approved-indices.json). ELI5 is unchanged. Use `e2_scoped_preparation.py` for offline preparation of both datasets. The scoped live runner handles ASQA only. Formal collection remains deferred.

## Layout

```text
experiments/
  data/        raw downloads (gitignored): ragtruth/ rgb/ halueval/ ragbench/ timeqa/ alce/ freshqa/ auxiliary/ wikicontradict/
  scripts/     download_datasets.py (sampled rows); one script per dataset:
               rgb_retrieval.py · halueval_discrimination.py · ragtruth_detection.py ·
               ragbench_support.py · dataset_analysis.py · _common.py (shared ONNX/stats helpers)
  results/     raw result JSON/CSV/JSONL produced by the scripts — never hand-edited
```

Run (per dataset): `apps/api/.venv/bin/python experiments/scripts/<dataset_script>.py`
(e.g. `ragtruth_detection.py`, `rgb_retrieval.py --only fact`). Scripts share `_common.py` (same
scoring math as the original monolith `run_experiments.py`, split 2026-12-09; RAGTruth/RAGBench
sentence scoring is batched in bulk ONNX calls — identical per-text math, far fewer calls).
Models reused as-is from CiteLatch's own engines: `BAAI/bge-small-en-v1.5` ONNX (384-d) and
`cross-encoder/ms-marco-MiniLM-L-6-v2` int8 ONNX. No generator LLM, no NLI weights, no live stack were available
(all localhost provider ports refused connections), so the initial offline run excluded generation, Self-RAG, CRAG and T-Full.
Detector/retrieval "baselines" below are relevance proxies — not entailment verifiers. See `../docs/research/publication/research-publication-checklist.md` Gate 3.

## Dataset provenance, licensing, ground truth (web-verified 2026-12-09)

| Dataset | Source used | Records obtained | License (verified) | Ground truth |
|---|---|---|---|---|
| RAGTruth | GitHub `ParticleMedia/RAGTruth`, `dataset/response.jsonl` + `source_info.jsonl` | 17,790 responses; split train 15,090 / test 2,700; 14,289 hallucination spans | MIT (repo LICENSE, Particle Media) | Human span labels (`label_type`: Evident Baseless Info 6,237 · Evident Conflict 5,324 · Subtle Baseless 2,527 · Subtle Conflict 201) |
| HaluEval-QA | GitHub `pminervini/HaluEval`, `data/qa_data.json` | 10,000 pairs; experiment sample = every 5th (n=2,000) | MIT (GitHub API + LICENSE) | Right vs ChatGPT-hallucinated answer given knowledge — synthetic negatives (weak primary evidence) |
| RGB (en) | GitHub `chen700564/RGB`, `data/en_refine.json` (primary), `en_fact.json`, `en_int.json`; unrefined `en.json` retained for provenance only | refine 300 queries (~8 pos/18 neg per query); fact 100 queries | Repo licence field "Other"/NOASSERTION; README has a Licence section (text not retrieved via API this session; prior survey recorded CC BY-NC-SA 4.0). **Treat as non-commercial-restricted; verify before redistribution** | Positive passages contain the answer; negatives are distractors. Pool-construction leakage suspected (see Results) |
| RAGBench | HF `galileo-ai/ragbench` via datasets-server rows API, sampled | 4 configs (covidqa, hotpotqa, msmarco, expertqa) × validation/test × first 100 rows | Server `info` license field empty; card-level licence unverified this session | Per-sentence `fully_supported` + supporting keys (LLM-annotated TRACe support info) |
| ALCE | HF `princeton-nlp/ALCE-data` tar (451,297,280 bytes, exact size match), extracted | ASQA 948 · QAMPARI 1,000 · ELI5 1,000 per retriever file (top-100 docs) | MIT (repo `princeton-nlp/ALCE` LICENSE) | Gold answers + human citation annotations; needs generation + citation-NLI judge → **analyzed only, not run** |
| TimeQA | HF `hugosousa/TimeQA` (mirror; original repo not located via GitHub search) via datasets-server | Test sample 500 rows (offsets 0–500); **all 500 are `level=hard`** (ordering artifact) | Server license field empty — **unverified mirror provenance** | `targets` answer list per question+context; reader task needs a generator → **analyzed only** |
| FreshQA | `freshllms/freshqa` README-linked Google Sheet, CSV export (sheet 1) | 600 rows (never-changing 225 · slow 220 · fast 155); `false_premise` column present | Apache-2.0 (repo LICENSE) | Time-sensitive answers with review dates; needs live generation → **analyzed only** |
| NQ-open / HotpotQA / FEVER (auxiliary) | HF datasets-server samples (100 rows each): `google-research-datasets/nq_open`, `lucadiliello/hotpotqa`, `copenlu/fever_gold_evidence` (mirror) | 100 rows each in `data/auxiliary/` | Server license fields empty; mirrors (original licences: NQ Apache-2.0, HotpotQA CC BY-SA 4.0, FEVER CC BY-SA 3.0 per prior survey) | Auxiliary/calibration only, per checklist — schemas recorded, no experiment run |
| WikiContradict | [IBM Research](https://huggingface.co/datasets/ibm-research/Wikipedia_contradict_benchmark) (source correction 2026-12-13) | 253 RAG-QA questions in the [dataset freeze](results/dataset-freeze-manifest.json) | MIT | Paired conflicting passages and answers. [E4-lite retrieval](results/wikicontradict/wikicontradict-retrieval.json) and [30-question live pilot](results/e4/wikicontradict-live-records.jsonl) are separate evaluations. |
| CRUD-RAG | GitHub `IAAR-Shanghai/CRUD_RAG` README (Apache-2.0 badge) | Not downloaded | Apache-2.0 badge (dataset terms for scraped news unverified) | Chinese-language news benchmark → **excluded from English primary by design** (checklist Gate 2) |

Full per-file schemas/counts: `results/dataset-analysis.json`.

## Pre-registered designs (fixed before running)

- **RGB retrieval**: candidate pool = each record's positive+negative passages (identical pool for all methods).
  LEX = TF-IDF word 1–2-gram cosine (fit on the file's passages). EMB = bge cosine. EMB+RERANK = EMB top-20 → cross-encoder.
  Metrics Recall@{1,3,5}/MRR + gold-answer-string-in-top1-passage; paired bootstrap (B=2,000, seed 42) + McNemar on hit@3.
- **HaluEval discrimination**: pairwise accuracy (right scored above hallucinated; tie=0.5), approx 95% CI, McNemar between methods.
- **RAGTruth detection**: sentence = hallucinated iff it overlaps a gold span. Score = EMB max-cosine to source sentences;
  EMB+RERANK = two-stage cross-encoder over EMB top-5 source sentences. **Threshold tuned on first 1,500 train responses
  only, frozen, applied to the full 2,700-response test split.** Conflict-vs-baseless recall reported separately at the EMB threshold.
- **RAGBench support detection**: score = EMB max-cosine of response sentence to `documents_sentences`; positive class = unsupported.
  Threshold tuned on validation samples, frozen, applied to test samples. NOT TRACe (which needs an LLM judge).

## Novelty / hypotheses status (no claims beyond evidence)

- **Novelty: NOT ESTABLISHED.** Closest prior work (Self-RAG, CRAG, FActScore-style filters, RAGTruth detectors) was not
  implemented; T-Full was not run (no generator/NLI). CiteLatch's defensible increment at this point is engineering
  (rank provenance, segment→chunk mapping, temporal propagation, verifier decoupling — verified unit-level in
  `docs/research/audit/implementation-verification-report.md`), not a validated research novelty claim.
- **H1 (targeted verification improves factual precision): NOT TESTED** — needs generation + decoupled NLI + baselines.
  Proxy detectors (below) measure related but different things.
- **H2 (temporal propagation improves wrong-version/conflict detection): NOT TESTED end-to-end.** Unit evidence only:
  temporal filter probe keeps v1-only for 2024 / v2-only for now; RAGTruth conflict-stratified detector recall is in `results/ragtruth/ragtruth-detection.json`.
- **H3 (selective-risk/latency trade-off): NOT TESTED.** Verification sub-stage timings exist in-app; no latency benchmark was run (I-08 partial).

## Blockers during the initial offline run (2026-12-09)

1. No LLM inference server or NLI model weights available → Gates 3 (B3–B5, T-Full generation), ALCE citation scoring,
   TimeQA/FreshQA answering, TRACe judging all blocked. Detector-proxy results must not be read as pipeline results.
2. TimeQA/FEVER used unaudited HF mirrors — provenance unverified.
3. RAGBench/RGB/TimeQA licence fields empty/"Other" via APIs — verify licence text before any redistribution.
4. No blind human annotation (Gate 4) — annotators not engaged; κ not measurable.
