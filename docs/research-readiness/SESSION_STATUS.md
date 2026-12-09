# TrustRAG Session Status — Research-Readiness Audit

- **Date:** 2026-12-09 · **Branch:** `feature/trustrag-refined` · **HEAD:** `35397cb` (synced with `origin/feature/trustrag-refined`, no ahead/behind)
- **Scope of this session:** Read-only audit. No code or configuration changed. This file is the only write.
- **Sources checked:** `IMPLEMENTATION_ROADMAP.md` (I-01–I-15), `RESEARCH_PUBLICATION_CHECKLIST.md` (Gates 1–6),
  `FINAL_READINESS_REPORT.md`, `PHASE1_ENVIRONMENT.md`, `MANUAL_TEST_REPORT.md`,
  `QUALITY_PERFORMANCE_SECURITY_REPORT.md`, `MODEL_COMPATIBILITY_REPORT.md`,
  `RESEARCH_GAP_AND_EVALUATION_PLAN.md`, plus code and targeted tests (below).
  `PROGRESS.md`, `REMEDIATION_PLAN.md`, `FRONTEND_AUDIT.md` were also read — all three are **untracked** and stale (see §4).

## 1. Git state (preserved as found)

```text
## feature/trustrag-refined...origin/feature/trustrag-refined   (no ahead/behind, no staged/unstaged diff)
?? apps/api/trustrag-brave-festival-guide.txt      (194 B stray fixture; pre-existing since Phase 1 — left untouched)
?? docs/research-readiness/FRONTEND_AUDIT.md        (untracked, stale — §4)
?? docs/research-readiness/PROGRESS.md              (untracked, stale — §4)
?? docs/research-readiness/REMEDIATION_PLAN.md      (untracked, stale — §4)
```

Recent commits after the roadmap baseline (`9dee169`): `fd71548` (P0/I-01–I-03) → `5a3cd2f` (P1/I-04–I-07) →
`edcf98f` (P2/I-08–I-10) → `9824d8a` (P3/I-11–I-12) → `c3d8859` (P4/I-13–I-14) → `f7158a3` (Docker lowest-load) →
`2c6bb94` (Gate 1 + fixture alignment) → `57a999c` (cloud-probe timeout names) → `3d732e7` (Gate 4/5 statistics +
Gate 6 freeze CLI) → `35397cb` (mypy/ruff formatting only).

## 2. Roadmap items I-01–I-15: documentation vs. actual code

Verdict key: **Done** = code present and targeted tests pass this session · **Partial** = code present, acceptance
criterion not fully met · **Unverified** = claimed but no evidence this session (live run / external host / benchmark).

| Item | Roadmap claim | Code evidence found | Verdict |
|---|---|---|---|
| I-01 Baseline scorer | Fixed | `score_retrieval` (`scripts/eval/run_baseline_eval.py:208`), `--judge-profile` (`:655`, used `:670`) | **Done** — eval suite below |
| I-02 Rank provenance | Fixed | `build_rank_snapshot`-style provenance in `retrieval.py:47-81` (`reranked_kb_pre_integrity`, bounded 20), `build_segment_provenance` (`runtime.py:45-87`), persisted/fetched in `pipeline.py:646-685,949` | **Done** (unit-level; live Qdrant rank unverified here) |
| I-03 Verifier decoupling | Fixed | Contradiction reconciliation `coercion.py:184` wired `orchestrator.py:559`; actual verifier stamped `pipeline.py:381-403,497-504` (`verification_provider/model`, `self_verification_warning`) | **Done** (unit-level) |
| I-04 Error honesty | Fixed | `GENERATION_ERROR`/`VERIFICATION_ERROR` → `status:"failed"`, `reliability:{0.0,FAILED}`, distinct copy `pipeline.py:834-885` | **Done** (unit-level) |
| I-05 Dedup + temporal | Fixed | Prior-attempt claim cleanup `orchestrator.py:595-603` + `_dedupe_claims_and_map:193`; `reference_time` schema `analysis.py:50`; temporal filter **before** `fusion_top_k` slice `retriever.py:469-475` | **Done** (unit-level; live `TEMPORAL_2024` query not rerun) |
| I-06 Model gating | Fixed | `is_deep_reasoning_model` filtering in `api/v1/models.py:61-65` and create-schema `schemas/analysis.py:114-119` | **Partial** — `/models/hardware` still recommends `ibm-granite/granite-4.2-3b-GGUF:Q4_K_M` / `ggml-org/SmolLM3-3B-GGUF:Q4_K_M` (`hardware.py:358-368`, pinned by `test_hardware.py:298`); `models.yaml:45-54` still lists those unverified models (commented). Roadmap acceptance ("recommends installed/vetted weights") not met |
| I-07 Finalization CAS | Fixed | CAS updates `status:{$in:["pending","processing"]}` at `pipeline.py:872,934,1060,1122`; reaper gated on single-worker in `main.py:211-222` | **Done** (unit-level) |
| I-08 Verification latency | Fixed | `decomposition_ms`/`claim_retrieval_ms`/`nli_ms` emitted `orchestrator.py:245-526`, tested `test_verification.py:1527-1563` | **Partial** — reranker on/off + bounded-targeted-search benchmark (the acceptance criterion) has **no artifact**; `reranker.enabled: false` unchanged (`models.yaml:129-130`). Sub-stage timing done, benchmark not done |
| I-09 Token telemetry | Fixed | `token_usage()` `llm_ledger.py:57`, persisted `pipeline.py:886,950,1072`, schema `analysis.py:207`, analytics payload `analytics.py:97-98` | **Done** |
| I-10 Toolchain hygiene | Fixed | `ruff>=0.4.0` in dev extras (`pyproject.toml:91-96`); local `.venv/bin/{pytest,uvicorn}` shebangs now point at this checkout, `ruff` binary present; MongoDB 7/8/9 note `README.md:870` | **Partial** — no `[mlx]` extra (`mlx-lm` still external pipx, unpinned, `README.md:870`); clean `uv sync --locked` not rerun this session |
| I-11 Prod hardening | Fixed | Loopback binds `docker-compose.yml:22-23,63`; prod `/docs`+`/redoc`+`/openapi.json` disabled `main.py:547-549`; metrics token/JWT auth `health.py:38-51` | **Partial** — fallback `trustrag-dev-key-change-me` still in compose (`:28,:83`), no `docker-compose.prod.yml`/dev split, and live CI enforcement **negatively verified**: `gh api …/branches/feature/trustrag-refined/protection` → `404 Branch not protected` |
| I-12 Corpus conflicts | Fixed | `list_corpus_conflicts` `claims_evidence.py:296-385` (quantity+topic divergence heuristic, caps 500 docs/300 chunks) → endpoint `conflicts.py:31-37` → `ConflictsPage.jsx` | **Partial/unverified** — implemented as on-read heuristic scan, not post-ingestion async scan or pairwise NLI; live `$25/$40` fixture surfacing not rerun this session |
| I-13 A11y S1–S3, O1–O2 | Fixed | Chart keyboard focus + `sr-only` live regions `ReliabilityAreaChart.jsx:108,115,204,249`; single disclosure button + stable `claim-body-${claim.id}` + full-ID `#…xxxxxx` suffix `ClaimRow.jsx:23,42-52,130`; O1 collapsed `ClaimInspector.jsx:98`; O2 block removed | **Done** (13 Vitest below) |
| I-14 E2E + 409/UNCHECKED UX | Fixed | 409 guidance `DocumentTable.jsx:76`; UNCHECKED count/flag `ClaimInspector.jsx:42,106`; `e2e/workflow.live.spec.js` exists | **Partial/unverified** — live spec is only a route smoke (login/headings/console; **no upload, SSE, segments, JSON-LD export assertions** despite its header) and is skipped unless `E2E_LIVE_STACK=1`; not run this session |
| I-15 Cross-platform | Remaining | No Linux/Windows/Docker clean-room evidence in repo; `README.md:870` claims a CI `cross-platform` matrix — not verified here | **Incomplete/unverified** — correctly still open in roadmap |

## 3. Publication Gates 1–6 (`RESEARCH_PUBLICATION_CHECKLIST.md` — accurate as written)

| Gate | Status | Evidence |
|---|---|---|
| 1 Engineering integrity | **Complete** | I-01–I-03 done above; `baseline_v1` relabeled regression-only, `q006/q009` aligned (`2c6bb94`). Checklist claim "1/6" still correct |
| 2 Benchmark splits frozen | **Not started** | No RAGTruth/RAGBench/ALCE/WikiContradict/TimeQA/FreshQA/RGB datasets, splits, or cutoff docs anywhere in `scripts/eval/` or `tests/eval/` |
| 3 Baselines B1–B5 + T-Full | **Not started** | No B1–B5 implementation found in `scripts/eval/*.py` (only `run_baseline_eval.py`, `run_ragas_eval.py`, `freeze_manifest.py`) |
| 4 Human evaluation | **Tooling only** | `tests/eval/statistics.py` implemented (`mcnemar_test:113`, `paired_bootstrap_test:159`, `holm_bonferroni:206`, selective-abstention rates) + tests pass; **zero** annotation performed, no κ |
| 5 Metrics/ablations/stats runs | **Tooling only** | Statistics functions exist and are unit-tested; no metric runs, ablations, McNemar/bootstrap results, or AUARC reports exist |
| 6 Reproducibility freeze | **Tooling only** | `scripts/eval/freeze_manifest.py` implemented + tests pass; **no frozen manifest output committed** (only `apps/web/{dist,public}/manifest.json` found), no raw prediction/annotation release under `docs/evaluation/results/` (only pre-roadmap `20261105/06` smoke JSONs + `manual-smoke-2026-12-08.md`) |

## 4. Stale documentation (do not trust at face value — none of this was changed this session)

1. **`FINAL_READINESS_REPORT.md`** (tracked) — written at HEAD `9dee169`, pre-I-01. Its §2.2 open-debt list is superseded by I-01–I-14.
2. **`PROGRESS.md`** (untracked) — checkpoint at `cab82fb`; says "P1/P2 proposed, not implemented." Superseded.
3. **`REMEDIATION_PLAN.md`** (untracked) — says "neither batch has started." Superseded by `fd71548`/`5a3cd2f`.
4. **`FRONTEND_AUDIT.md`** (untracked) — S1–S3/O1–O2 "awaiting approval, no implementation." Superseded by `c3d8859` (I-13).
5. `IMPLEMENTATION_ROADMAP.md` header overclaims slightly: I-06, I-08, I-10, I-11, I-12, I-14 are **partial** per §2, not fully complete.

## 5. Verification performed this session (targeted only — full suites NOT rerun)

| Command scope | Result |
|---|---|
| `pytest tests/eval/test_baseline_runner.py test_baseline_dataset.py test_eval_metrics.py test_eval_statistics.py test_freeze_manifest.py` | **49 passed** |
| `pytest tests/test_production_modes.py tests/test_metrics.py` | **27 passed** |
| `pytest tests/test_analyses.py -k "token_usage or provenance or segment or rank_snapshot or generation_error or degenerate"` | **2 passed, 27 deselected** |
| `pytest tests/test_verification.py -k "i08 or decomposition or reconcile or contradict"` | **6 passed, 57 deselected** |
| `vitest run ReliabilityAreaChart.test.jsx ClaimInspector.test.jsx DocumentTable.test.jsx` | **13 passed (3 files)** |
| `gh api repos/{owner}/{repo}/branches/feature/trustrag-refined/protection` | **404 — branch not protected** |

Not rerun: full backend suite (historical 935-pass figure in `PROGRESS.md` predates `35397cb`), full frontend suite,
Playwright (any spec), live stack (Mongo/Qdrant/LLM), Docker Compose runtime, `uv sync --locked`, `npm ci`/build.
Local `.venv` is Python 3.11.15 (CI also pins 3.11) — historical interpreter-mismatch warnings in `PROGRESS.md` not reproduced in these runs.

## 6. Bottom line for review

- **Completed & verified:** I-01, I-02, I-03, I-04, I-05, I-07, I-09, I-13; Gate 1.
- **Implemented but acceptance incomplete:** I-06 (hardware recommendations), I-08 (reranker benchmark), I-10 (`[mlx]` extra / locked-sync proof), I-11 (default dev key remains, branch unprotected), I-12 (heuristic scan, live-unverified), I-14 (live E2E is a shallow smoke, unrun).
- **Incomplete/external:** I-15 cross-platform; Gates 2–6 execution (splits, B1–B5, human annotation, metric/ablation runs, frozen manifest) — only Gate 4/5 statistics and Gate 6 freeze tooling exist.
- **Unverified this session:** full test suites, all live-stack behavior, Docker runtime, CI workflow enforcement on GitHub.

No code or configuration was changed. Stopping here for review — suggested next decisions are (a) whether to downgrade
I-06/I-08/I-10/I-11/I-12/I-14 in the roadmap to Partial, and (b) which external gate (Gate 2 dataset freeze vs. branch-protection/CI enforcement) runs first.
