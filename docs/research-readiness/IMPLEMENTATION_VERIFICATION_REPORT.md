# TrustRAG Implementation Verification Report — Roadmap I-01–I-15

- **Date:** 2026-12-09 · **Branch/HEAD:** `feature/trustrag-refined` @ `35397cb` (synced with origin; no tracked diff)
- **Method:** (1) full test suites, (2) targeted `-v` runs naming the acceptance tests, (3) manual module-level probes
  executed in the project venv against real functions with synthetic inputs, (4) live-stack probes.
  **No application code or configuration was changed.** Untracked files pre-existing this session were preserved,
  including the newly appeared `docs/research-readiness/experiments/` (see Gate 2 note).
- **Live stack:** NOT running — `127.0.0.1:{8000,5173,11434,8080,6333}` all unreachable (curl `000`), no
  uvicorn/mlx/ollama/llama-server/vite/mongod processes. Every "live" verdict below is therefore **NOT TESTED**,
  regardless of unit/mocked results. This session did not start services (would require Mongo/Qdrant/LLM hosts).

## 1. Test-suite evidence (regressions: none detected)

| Suite | Command | Result |
|---|---|---|
| Backend (full) | `apps/api/.venv/bin/python -m pytest -q -p no:cacheprovider --no-cov apps/api/tests` | **991 passed**, 9 warnings, 15.99 s |
| Frontend (full) | `npm test` (Vitest, `apps/web`) | **112 passed (24 files)**, 5.20 s |
| Frontend lint | `npm run lint` (`--max-warnings 0`) | **clean** (no diagnostics) |
| Targeted acceptance subset (`-v`) | production-gates, corpus-conflicts, reconcile-q011, historical-temporal, all of `test_production_modes.py` | **20 passed** (named in §3) |

Caveat: backend suite is mocked-store/unit-level (pre-existing design). It proves contracts, not live behavior.
Warnings are Qdrant-client/compatibility notices only; no failures.

## 2. Manual probe evidence (real functions, synthetic inputs, this session)

| Probe | Input → Observed output | Proves |
|---|---|---|
| `score_retrieval` hit at rank 2, k=5 | `rr_at_k=0.5, recall=1.0` | I-01 rank honesty (no compression) |
| `score_retrieval` wrong-document snippet | `recall=0, rr=0` | I-01 identity check |
| `score_retrieval` snapshot=`None` | all metrics `null`, exclusion `rank_snapshot_unavailable` | I-01 null-not-miss |
| `score_retrieval` empty candidates, gold known | `recall=0.0, rr=0.0`, no exclusion | I-01 empty-ranking = scored miss |
| `reconcile_verdict_with_explanation("SUPPORTED", "…contradicts…")` | → `CONTRADICTED` (+warning log) | I-03 q011 pattern |
| `reconcile…("SUPPORTED", "…does not support…")` | → `NEUTRAL` | I-03 lack-of-support downgrade |
| `reconcile…("SUPPORTED", "Evidence states 14 days, matching…")` | → `SUPPORTED` (unchanged) | I-03 no false downgrade |
| `apply_temporal_filtering` (fake doc collection) ref=2024-06 | keeps only `aurora_policy_v1.txt` (2026 doc dropped on `effective_from`) | I-05 wrong-version/history |
| `apply_temporal_filtering` ref=None (now) | keeps only 2026 `v2` (v1 dropped on `effective_until`) | I-05 current-version default |
| `build_segment_provenance([c2,v9],[c1,v1])` | segments 1,2 map in order to `c2/v9`, `c1/v1` with `chunk_index` | I-02 citation identity |
| `is_refusal_answer` / `is_responsive_answer` on `ABSTAIN`, `ABSTAIN [Segment 1]`, grounded fee answer | refusal,responsive / refusal,responsive / not-refusal,responsive | I-04 abstention taxonomy (unit) |
| `is_deep_reasoning_model` | `qwen3:1.7b=True`, `bartowski/Qwen_Qwen3-1.7B-GGUF=True`, `llama3.2:3b=False`, **`ggml-org/SmolLM3-3B-GGUF=False`** | I-06 Qwen3 gated cross-provider; SmolLM3 ungated |
| `_extract_quantities` | `"$25"` vs `"$40"` extracted distinctly | I-12 divergence signal (probe) |
| Gate 4/5 `statistics` (loaded by path) | McNemar exact-binomial p=0.0215 (n=10); Holm adjusts `[0.04,0.005,0.03]→[0.06,0.015↓reject,0.06]`; abstention TPR/FPR/coverage all 0.5 on 2×2 probe | Gate 4/5 tooling math correct |
| ONNX weights on disk | reranker 90,964,641 B sha256:`8b0fe5bc3c5d…`; bge 134,507,602 B sha256:`a28850e98bb6…` | Gate 6 freeze inputs exist (hashes not yet frozen into a committed manifest) |
| `freeze_manifest.py --help` | CLI runs, `--out` supported | Gate 6 tooling present |

First temporal probe attempt without a DB failed with `DatabaseError: Database not initialized` — expected:
`apply_temporal_filtering` batch-fetches parent docs from Mongo. Rerun with the test-suite fake-collection pattern
passed as above. This is also direct evidence that temporal filtering is persistence-coupled, not pure.

## 3. Per-item classification (I-01–I-15)

PASS = acceptance met at unit/mocked level **and** (where a live path exists) live-verified; PARTIAL = core code
works but ≥1 acceptance sub-criterion unmet/unverified; NOT TESTED = no executable evidence this session.

| Item | Verdict | Evidence (this session) | Missing / failed acceptance sub-criteria |
|---|---|---|---|
| I-01 Baseline scorer | **PASS** | 4 probes exact (§2); eval tests inside 991-pass run; `--judge-profile` present (`run_baseline_eval.py:655`) | Live benchmark run against a real stack: NOT TESTED (no quantitative claim made) |
| I-02 Rank provenance | **PASS** (unit) | Segment-provenance probe preserves order/identity; rank snapshot `stage=stage reranked_kb_pre_integrity` bounded 20 (`retrieval.py:47-81`); tests in full run | Live Qdrant→snapshot→detail round-trip: NOT TESTED |
| I-03 Verifier decoupling | **PASS** (unit) | Reconcile probes (§2); `test_reconcile…q011` PASSED; `config_snapshot` stamps executed verifier (`pipeline.py:381-403,497-504`); tiny-verifier warning/upgrade path present | Live NLI with a real ≥3B/cloud verifier: NOT TESTED |
| I-04 Error honesty | **PASS** (unit) | `GENERATION_ERROR`/`VERIFICATION_ERROR`→`failed`+`{0.0,FAILED}`+distinct copy (`pipeline.py:834-885`); `test_verdict_preserves_generation_error_diagnosis`, degenerate tests in full run | Live mid-generation crash (kill inference server): NOT TESTED |
| I-05 Dedup + temporal | **PASS** (unit) | Temporal probes both directions (§2); `test_temporal_filtering_handles_naive_historical_reference_time` PASSED; prior-attempt claim cleanup `orchestrator.py:595-603`; `reference_time` in schema | Live `TEMPORAL_2024` end-to-end query (lean tier k=3): NOT TESTED |
| I-06 Model gating | **PARTIAL** | Qwen3 gating PASS cross-provider: probe `deep=True` for Ollama+GGUF ids; `test_qwen3_variants_gated_across_all_local_providers[ollama/llama_cpp/mlx]` + providers-filter test PASSED; lean-tier hardware rec = verified LFM2.5 (`test_hardware_lean_tier…` PASSED) | **FAIL sub-criteria:** standard/high tiers still recommend `ibm-granite/granite-4.2-3b-GGUF:Q4_K_M` + `ggml-org/SmolLM3-3B-GGUF:Q4_K_M` (`hardware.py:358-368`); SmolLM3 `deep=False` passes ungated (roadmap: mark unsupported or handle post-`</think>`); `models.yaml:45-54` still lists unverified models (commented) |
| I-07 Finalization CAS | **PASS** (unit) | CAS `status:{$in:[pending,processing]}` ×4 (`pipeline.py:872,934,1060,1122`); reaper single-worker gate (`main.py:211-222`); lifespan/analyses tests in full run | Live multi-worker/rollout race, live restart recovery: NOT TESTED |
| I-08 Verification latency | **PARTIAL** | Sub-stage timings emitted+tested (`decomposition_ms/claim_retrieval_ms/nli_ms`, `orchestrator.py:245-526`) | **Acceptance benchmark not done:** no reranker off-vs-on or bounded-targeted comparison artifact anywhere; `reranker.enabled: false` unchanged (`models.yaml:130`); no p50/p95 stage report. Performance live: NOT TESTED |
| I-09 Token telemetry | **PASS** (unit) | `test_token_usage_persists_and_exports_on_analysis_and_jsonld` in full run; `llm_ledger.token_usage()`→pipeline→schema path inspected | Live ledger totals vs provider usage: NOT TESTED |
| I-10 Toolchain | **PARTIAL** | `ruff>=0.4.0` dev extra (`pyproject.toml:96`); local `.venv` shebangs/reranker binary verified prior session; Mongo 7/8/9 note (`README.md:870`) | **FAIL sub-criterion:** no `[mlx]` extra — `grep mlx pyproject.toml uv.lock` empty; `mlx-lm` remains external unpinned pipx. Clean `uv sync --locked` NOT TESTED this session |
| I-11 Prod hardening | **PARTIAL** | Loopback binds (`docker-compose.yml:22,63,116`); prod docs/openapi/redoc disabled (`main.py:547-549`); metrics auth (`health.py:38-51`); `test_production_gates_docs_openapi_and_anonymous_metrics` PASSED | **FAIL sub-criteria:** fallback `${QDRANT_API_KEY:-trustrag-dev-key-change-me}` still at compose `:28,:83`; no `docker-compose.prod.yml`/`.dev.yml` split; branch protection 404 (verified prior session, unchanged HEAD) — CI enforcement on GitHub gates nothing live |
| I-12 Corpus conflicts | **PARTIAL** | `test_corpus_conflicts_detects_cross_document_divergence_and_skips_expired` PASSED (mocked); quantity-extraction probe distinguishes $25/$40; endpoint+UI wired (`conflicts.py:31`, `ConflictsPage.jsx`) | Live ingestion→`/api/v1/conflicts` surfacing: NOT TESTED. Scope limits: quantity-bearing sentences only (≥20 chars, ≥3 shared topics, ≤500 docs/≤300 chunks read) — non-numeric contradictions invisible; on-read heuristic, not post-ingestion scan |
| I-13 A11y/UI fixes | **PASS** | Full Vitest 112 passed incl. chart/claim tests; lint clean; code: keyboard focus + sr-only live regions (`ReliabilityAreaChart.jsx:108,204`), single toggle + stable ID (`ClaimRow.jsx:23,42`) | Screen-reader manual pass: NOT TESTED (automated tests only) |
| I-14 E2E/UX | **PARTIAL** | 409 guidance (`DocumentTable.jsx:76`) + UNCHECKED flag in full Vitest run | **Acceptance not met:** `workflow.live.spec.js` asserts only login/headings/console (no upload→segments→SSE→JSON-LD export) and is skipped unless `E2E_LIVE_STACK=1`; not run this session. Live Playwright: NOT TESTED |
| I-15 Cross-platform | **NOT TESTED** | — | No Linux/Windows/Docker clean-room evidence produced this session; README `cross-platform` CI-matrix claim unverified here. (Roadmap itself lists I-15 as remaining — classification agrees.) |

## 4. Cross-cutting area verdicts

| Area | Code/unit verdict | Manual probe | Live verdict |
|---|---|---|---|
| Retrieval (hybrid, rank honesty) | PASS (991-run incl. `test_retrieval`) | temporal probes PASS | NOT TESTED (no Qdrant/Mongo) |
| Grounding (segment→chunk) | PASS (unit) | provenance probe PASS | NOT TESTED |
| Claim verification (decouple/reconcile) | PASS (unit) | reconcile probes PASS | NOT TESTED (no LLM server) |
| Wrong-version detection | PASS (unit) | 2024↔2026 both directions PASS | NOT TESTED |
| Citations | PASS (unit: provenance + generation tests) | order/identity PASS | NOT TESTED (no ALCE run, no live answer) |
| Abstention | PASS (unit) | refusal/responsive probes PASS | NOT TESTED |
| Providers | PARTIAL (I-06: gating PASS, recommendations/SmolLM3 FAIL) | deep-reasoning probe PASS/PARTIAL | NOT TESTED (all providers unreachable) |
| Persistence (CAS, reaper, token_usage) | PASS (unit) | DB-coupling of temporal filter confirmed | NOT TESTED (no restart/recovery run) |
| Security (prod gating, metrics auth, tenancy) | PARTIAL (I-11: code PASS, defaults/protection FAIL) | — | NOT TESTED live; branch protection 404 |
| Performance (stage timings) | PARTIAL (emitted, benchmark absent) | — | NOT TESTED (no p50/p95 run; reranker disabled) |

## 5. Regressions and missing acceptance criteria (summary)

- **Regressions detected: none.** Full backend (991), full frontend (112), and lint all green at `35397cb`.
  Note the suites were also green in this form pre-`35397cb` at smaller counts (935-era) — count growth is added coverage, not churn.
- **Missing acceptance criteria (roadmap text vs. evidence):**
  1. I-06: vetted-only hardware recommendations for standard/high tiers; SmolLM3 unsupported/post-think handling.
  2. I-08: reranker on/off + bounded-targeted benchmark with p50/p95 and non-regression proof.
  3. I-10: pinned `[mlx]` extra; fresh locked-sync proof.
  4. I-11: no default secret fallback in prod path; prod/dev compose split; enforced branch protection/CI gates.
  5. I-12: live ingestion surfacing proof; non-quantity contradiction coverage.
  6. I-14: live Playwright spec actually exercising upload/SSE/export, run green against a native stack.
  7. I-15: signed macOS/Linux/Windows/Docker matrix.
  8. Every item's live-stack acceptance path (all ports down this session).

## 6. Publication Gates (for completeness — roadmap companion checklist)

| Gate | Verdict | Evidence |
|---|---|---|
| G1 Engineering integrity | **PASS** | I-01–I-03 PASS above |
| G2 Splits/benchmarks | **NOT TESTED** | New: untracked `experiments/data/rgb_en.json` (10.8 MB JSONL, RGB English) staged locally — uncommitted, no freeze manifest, `experiments/{scripts,results}` empty. No other benchmark datasets/splits |
| G3 Baselines B1–B5/T-Full | **NOT TESTED** | No baseline implementations in `scripts/eval/` |
| G4 Human evaluation | **PARTIAL** | Statistics math probe PASS; zero annotation/κ performed |
| G5 Metrics/ablations/stats runs | **PARTIAL** | Tooling PASS; no runs/ablations exist |
| G6 Freeze package | **PARTIAL** | `freeze_manifest.py` CLI works; weight hashes computable (§2); no manifest output produced or committed, no raw-prediction release |

## 7. Bottom line

Implementation matches the roadmap for I-01–I-05, I-07, I-09, I-13 at unit/mocked level with manual-probe
confirmation. I-06, I-08, I-10, I-11, I-12, I-14 are PARTIAL against their own acceptance text (details §3/§5);
I-15 and all live/external validation (Gates 2–6 execution) remain NOT TESTED. No regressions found.
Stopping for review — no application code was changed.
