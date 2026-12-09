# TrustRAG Consolidated Implementation Roadmap

- **Baseline Commit:** `9dee169` on `feature/trustrag-refined` (following fixes in `2cb3b9e` and `d5b8862`)
- **Execution Status:** `I-01` – `I-14` and lowest-load host-DB Docker verification completed on `feature/trustrag-refined`:
  - `fd71548`: P0 (`I-01` – `I-03`)
  - `5a3cd2f`: P1 (`I-04` – `I-07`)
  - `edcf98f`: P2 (`I-08` – `I-10`)
  - `9824d8a`: P3 (`I-11` – `I-12`)
  - `c3d8859`: P4 (`I-13` – `I-14`)
  - `f7158a3`: Lowest-load host-DB Docker setup & runtime verification
  - **Remaining Externally-Gated Items:** `I-15` cross-platform Linux/Windows validation and Gates 2–6 external research benchmarks / blind human annotation require external hosts, datasets, and human annotators.
- **Prioritization Order:**
  1. **P0:** Evaluation Validity, Provenance & Verifier Correctness (`I-01` – `I-03`)
  2. **P1:** Grounding Fidelity, Error Honesty & Lifecycle Safety (`I-04` – `I-07`)
  3. **P2:** Verification Latency, Observability & Environment Hygiene (`I-08` – `I-10`)
  4. **P3:** Production Security, Deployment & Corpus Contradiction Coverage (`I-11` – `I-12`)
  5. **P4:** UI Accessibility, UX Polish & Cross-Platform Validation (`I-13` – `I-15`)

> [!IMPORTANT]
> Implementation of `I-01` – `I-14` is complete on `feature/trustrag-refined`. Preserve pre-existing tests and run targeted regression tests before full suites on any future batches (`I-15` and external publication gates).

---

## P0 — Evaluation Validity, Provenance & Verifier Correctness

### `I-01`: Complete Batch-A Baseline Evaluation Scorer & Fix `test_baseline_runner.py` (`17/17` Failing)
- **Severity & Root Cause:** **Critical (Evaluation Blocker).** Pre-existing uncommitted edits to `scripts/eval/run_baseline_eval.py` added `if args.judge_profile` without defining `--judge-profile` in `argparse` (`AttributeError`), omitted the deterministic `score_retrieval(...)` function expected by `apps/api/tests/eval/test_baseline_runner.py`, constructed recall denominators from returned evidence instead of a pinned corpus manifest, matched snippets without document/version identity checks, compressed away irrelevant ranks, used `[Segment N]` count bounds as a citation proxy, substituted client wall time when trace spans were missing, and did not isolate `q006` / `q009` fixture defects.
- **Affected Files / Modules:**
  - `scripts/eval/run_baseline_eval.py`
  - `apps/api/tests/eval/test_baseline_runner.py`
  - `apps/api/tests/eval/metrics.py`
  - `apps/api/tests/eval/datasets/baseline_v1.jsonl` (record defects without silent edits, or version to `v2`)
- **Recommended Change:** Implement the full Batch-A contract from [remediation-plan.md](remediation-plan.md): define `--judge-profile` CLI option, implement `score_retrieval(snapshot, gold, corpus_id, k)` scoring un-compressed pre-integrity ranked candidates with `(document_id, version_id, snippet)` identity, return `null` with explicit exclusion reasons when rank/identity provenance is absent, emit one record per attempted query separating accept/client/server latency, report verifier agreement separately from accuracy, and document `q006`/`q009` Q/A mismatches.
- **Expected Benefit & Risks:** Restores green CI across all eval unit tests (`17/17`) and guarantees historical benchmark scores are non-inflated and rank-honest. *Risk:* Re-baselining invalidates comparisons against old polluted numbers (mitigated by explicit version tagging).
- **Acceptance Criteria & Verification Tests:** Running `apps/api/.venv/bin/python -m pytest -v apps/api/tests/eval/test_baseline_runner.py` passes **17/17**; irrelevant rank-1 + hit rank-2 yields `RR = 0.5`; wrong-doc/wrong-version snippet match earns `0`; empty ranking with known positives scores `0` miss while unavailable snapshot yields `null`.
- **Dependencies & Priority:** **P0 (#1)** — No dependencies; blocks all quantitative research experiments (`I-02`, Publication Gates).

---

### `I-02`: Separate Initial Retrieval Rank Provenance & Segment-to-Chunk Mapping from Targeted Evidence
- **Severity & Root Cause:** **High (Grounding & Evaluation Validity).** `retrieval.py` emits only summary segment metadata (`filename`, `page`, `score`) without stable `(chunk_id, document_id, version_id)` ranked pre-integrity ordering, while targeted claim retrieval inserts secondary chunks into `Collections.EVIDENCE` alongside initial chunks (`q011` pushed `limits-2025.txt` behind newly fetched `limits-2026.txt` chunks). `runtime.py` strips/reorders segments without persisting exact `[Segment N] -> chunk_id` mapping on the final/withheld answer.
- **Affected Files / Modules:**
  - `apps/api/app/rag/agent/graph/nodes/retrieval.py`
  - `apps/api/app/rag/generation/runtime.py`, `apps/api/app/rag/generation/context.py`
  - `apps/api/app/rag/agent/graph/nodes/generation.py`, `apps/api/app/rag/agent/graph/verification_snapshot.py`
  - `apps/api/app/services/pipeline.py` & detail schema under `apps/api/app/api/v1/schemas/analysis.py`
- **Recommended Change:** Capture a bounded ordered list of `(chunk_id, document_id, version_id, score, attempt)` at the reranked pre-integrity stage in `retrieval.py` (with explicit empty-result marker). Capture exact `1..M` `[Segment N] -> (chunk_id, document_id, version_id)` provenance at prompt assembly in `runtime.py`, preserve across verification snapshot restoration, and attach via an owner-scoped detail field without persisting raw prompts.
- **Expected Benefit & Risks:** Enables exact ALCE citation precision/recall auditing and prevents claim-retrieval side-effects from corrupting initial retrieval MRR/Recall metrics. *Risk:* Slight schema expansion on `/analyses/{id}/detail`; mitigate by keeping arrays bounded to served `M <= 8` segments and gated behind schema tests.
- **Acceptance Criteria & Verification Tests:** Unit & API tests verify exact `[Segment N]` -> `chunk_id` stability after dedup/pruning and recovery rollback, initial ranked candidates remain strictly separate from claim-targeted evidence, and unauthorized users receive `403`.
- **Dependencies & Priority:** **P0 (#2)** — Pairs with `I-01`; blocks `ALCE` & `TimeQA` evaluation runs.

---

### `I-03`: Decouple Verification from Weak Generators (`<= 2B`) & Fix Contradicted-Claim Classification + `config_snapshot` Integrity
- **Severity & Root Cause:** **Critical (Correctness, Grounding & Security).** Small generators (`Llama-3.2-1B-Instruct-4bit`, `SmolLM2-1.7B-Instruct`, `gemma3:1b`) share verification duties on the same model and mark fabricated credentials (`"1234567890"`, `"Tomasz Kowalski ... $5"`) or leaked context as `SUPPORTED (1.0 TRUSTED)`. On `q011`, the 3B NLI verifier generated an explanation stating the evidence *"contradicts the hypothesis"* yet still output `verdict="SUPPORTED"`. Additionally, `pipeline.py` persists default `config_snapshot.verification_provider`/`verification_model` (e.g., `mlx`) even when execution ran on Ollama or llama.cpp.
- **Affected Files / Modules:**
  - `apps/api/app/services/pipeline.py` (`config_snapshot` construction)
  - `apps/api/app/rag/verification/coercion.py` & `apps/api/app/rag/verification/pipeline/nli.py`
  - `apps/api/app/api/v1/schemas/analysis.py` / `apps/api/app/llm/local_llm.py`
- **Recommended Change:**
  1. Stamp actual runtime `verification_provider` and `verification_model` into `config_snapshot` (including when auto-bound to the active engine).
  2. Enforce a minimum verifier safety floor (reject/warn or route verification away from unvetted `<= 2B` models whenever a `>= 3B` / cross-encoder / cloud verifier is configured) and block unvetted tiny models in production profiles.
  3. Add explanation-verdict consistency validation in `nli.py` / `coercion.py` (when explanation explicitly states *"contradicts"* / *"does not support"* while verdict says `SUPPORTED`, force downgrade to `CONTRADICTED`/`NEUTRAL` and trigger individual fallback or contradiction check).
- **Expected Benefit & Risks:** Eliminates self-verified hallucination laundering (`0%` false `1.0 TRUSTED` on `<= 2B` tests) and removes provenance lies in `config_snapshot`. *Risk:* Enforcing a minimum verifier tier may reject tiny standalone `1B` setups unless paired with a verifier; mitigate via explicit configuration warning vs strict mode toggle.
- **Acceptance Criteria & Verification Tests:** Regression tests assert contradictory NLI explanations cannot return `SUPPORTED`, `config_snapshot` always matches executed verifier provider/model across MLX/Ollama/llama.cpp, and tiny models cannot self-verify without explicit unsafe opt-in.
- **Dependencies & Priority:** **P0 (#3)** — Prerequisite for Publication Gate 4.

---

## P1 — Grounding Fidelity, Error Honesty & Lifecycle Safety

### `I-04`: Separate Hard `GENERATION_ERROR` & Degenerate Failure States from `status: "abstained"` Copy
- **Severity & Root Cause:** **High (Grounding & UX Honesty).** When an inference server crashes mid-run (`ollama` killed, `Qwen3.5-2B` failure) or `SmolLM2` triggers degenerate echo (`U1` persisted `status: "abstained"` with `reliability: 1.0 TRUSTED`), `pipeline.py` maps errors onto ambiguous abstention phrasing (*"the retrieved evidence did not support a grounded response"*), masking infrastructure failures as evidence absence.
- **Affected Files / Modules:**
  - `apps/api/app/services/pipeline.py` (finalization status & user-facing message mapping)
  - `apps/api/app/rag/agent/graph/nodes/verification.py` & `verdict.py`
  - `apps/web/src/components/results/AnswerTab.jsx` & `ActivityFeed.jsx`
- **Recommended Change:** Ensure `GENERATION_ERROR` and `VERIFICATION_ERROR` persist `status: "failed"`, `reliability: {"score": 0.0, "status": "FAILED"}`, and a distinct infrastructure error message (`"Model inference failed during generation..."`) — mirroring the honest `RETRIEVAL_OUTAGE` pattern. Ensure `GENERATION_DEGENERATE` never persists `reliability.score == 1.0`.
- **Expected Benefit & Risks:** Aligns API/UI strictly with fail-closed honesty so engine failures are never mistaken for missing documents. *Risk:* Minimal — requires updating test assertions if any legacy tests expect `"abstained"` on `GENERATION_ERROR`.
- **Acceptance Criteria & Verification Tests:** Simulated mid-generation `httpx.ConnectError` persists `status="failed"`, `reliability.status="FAILED"`, `diagnosis.type="GENERATION_ERROR"`, and distinct outage copy; degenerate output persists `FAILED` with score `0.0`.
- **Dependencies & Priority:** **P1 (#4)** — Independent; builds on `2cb3b9e` `RETRIEVAL_OUTAGE` pattern.

---

### `I-05`: Deduplicate Claims Across Recovery Rounds & Fix Historical Temporal Context Truncation
- **Severity & Root Cause:** **High (Correctness & Temporal Accuracy).** Under multi-attempt recovery (`S4` `SIMUL_CONFLICT`), previously persisted claims remain or get duplicated alongside Attempt-1 claims (`4` rows = `2` unique claims × 2). Separately, historical queries (`TEMPORAL_2024` against `aurora_policy_v1.txt`) fail when host clock is `2026-12-08`: `lean_tier.max_context_chunks = 3` truncates historical chunks behind rank-1 current docs (`v2`), and users lack explicit historical `reference_time` controls.
- **Affected Files / Modules:**
  - `apps/api/app/services/pipeline.py` & `apps/api/app/rag/verification/pipeline/orchestrator.py`
  - `apps/api/app/rag/retrieval/router.py`, `apps/api/app/rag/retrieval/retriever.py`
  - `apps/api/config/models.yaml` (`tier_caps.lean.max_context_chunks`) & `apps/api/app/api/v1/schemas/analysis.py`
- **Recommended Change:** In `orchestrator.py`/`pipeline.py`, replace or scope claim persistence strictly by `(analysis_id, attempt)` / latest kept attempt so `/analyses/{id}/claims` reflects final evaluated claims without cross-round duplicates (matching the snapshot claim reconciliation added in `2cb3b9e`). Add explicit optional `reference_time` on `AnalysisCreate` (or improved year extraction in `route_query`) and ensure `apply_temporal_filtering` executes *before* the final `max_context_chunks = 3` slice so expired docs do not consume top-3 slots needed by current or explicitly dated historical docs.
- **Expected Benefit & Risks:** Eliminates inflated/duplicate claim counts and restores historical QA accuracy on memory-constrained `lean_tier` hosts without raising token budget. *Risk:* Raising pre-filter top-k from `20` already runs at low cost, so slicing after temporal filtering preserves context budget.
- **Acceptance Criteria & Verification Tests:** Recovery test verifies zero duplicate claim texts across 2 attempts; `TEMPORAL_2024` unit/integration test ranks `aurora_policy_v1.txt` inside served `k=3` chunks when `2024` is queried or passed via `reference_time`.
- **Dependencies & Priority:** **P1 (#5)** — Pairs cleanly with `I-02`.

---

### `I-06`: Gate Unstable Reasoning/Small Models Consistently Across Ollama, llama.cpp & MLX
- **Severity & Root Cause:** **Medium-High (Model Compatibility & Determinism).** Ollama `qwen3:1.7b` is gated behind `DEEP_REASONING_MODE`, whereas GGUF `bartowski/Qwen_Qwen3-1.7B-GGUF` runs ungated with slow think traces; `SmolLM3-3B` (GGUF & MLX) emits `<think>...</think>ABSTAIN` causing 100% false abstention; `Llama-3.2-1B-Instruct-4bit` and `SmolLM2-1.7B` suffer catastrophic hallucination; `/models/hardware` recommends models absent from disk while `models.yaml` lists unverified comments.
- **Affected Files / Modules:**
  - `apps/api/app/api/v1/models.py`, `apps/api/app/services/pipeline.py`, `apps/api/app/llm/local_llm.py`
  - `apps/api/config/models.yaml`, `apps/api/app/core/system/hardware.py`
  - `apps/api/app/rag/generation/context.py` (`strip_think_blocks` behavior)
- **Recommended Change:** Apply unified `deep_reasoning_mode` gating by model-family capability across all local providers (Ollama, llama.cpp, MLX); check what follows `</think>` in `SmolLM3-3B` prompts cleanly or mark `SmolLM3` unsupported; synchronize `models.yaml` documented/recommended models with verified working defaults (`Llama-3.2-3B-Instruct-4bit`, `gemma-3-4b-it-4bit`, `LFM2.5-1.2B-Instruct-GGUF:Q4_K_M`, `LFM2.5-VL-1.6B`) and surface compatibility warnings in `/models/providers`.
- **Expected Benefit & Risks:** Prevents users from selecting broken or catastrophically hallucinating cached models while keeping interactive latency predictable. *Risk:* Tightening allowlists may hide experimental HF models unless an explicit `allow_experimental` toggle exists.
- **Acceptance Criteria & Verification Tests:** Unit tests verify `Qwen3` thinking models respect `DEEP_REASONING_MODE` uniformly on Ollama/llama.cpp/MLX, `/models/hardware` recommends installed/vetted weights, and `POST /analyses` validates disallowed/incompatible models consistently.
- **Dependencies & Priority:** **P1 (#6)** — Depends on `I-03`.

---

### `I-07`: Guard Finalization State Transitions Against Trace Errors & Multi-Worker Reaper Races (Batch-B Remaining Items)
- **Severity & Root Cause:** **High (Lifecycle Reliability).** While `d5b8862` moved `background_tasks.add_task` before `analysis.started` and widened the single-worker reaper to `pending`/`processing`, [remediation-plan.md](remediation-plan.md) Batch B also identified that: (1) normal finalization can still enter the exception handler if pre-finalization tracing throws before status persistence, overwriting terminal states via unconditional `update_one`; and (2) the startup reaper in `main.py` assumes single-worker deployment and would reap active analyses if multiple Uvicorn workers or overlapping rollout pods share MongoDB.
- **Affected Files / Modules:**
  - `apps/api/app/services/pipeline.py` (state transitions `pending -> processing -> terminal`)
  - `apps/api/app/main.py` (lifespan reaper)
  - `apps/api/tests/test_analyses.py`, `apps/api/tests/test_lifespan.py`
- **Recommended Change:** Use Compare-And-Set (`find_one_and_update` / `update_one` conditioned on `status: {"$in": ["pending", "processing"]}`) so terminal writes (`completed`/`abstained`/`failed`) are atomic and idempotent, wrap all pre-finalization `add_trace_event` calls or persist status *before* terminal trace emission, and guard the startup reaper behind a single-worker / instance-ID ownership check (`worker_id` or `MAX_CONCURRENT_WORKERS == 1` check) before reaping non-owned `processing` records.
- **Expected Benefit & Risks:** Eliminates trace-triggered terminal downgrades and multi-worker rollout races. *Risk:* Adding `worker_id` changes require testing backwards compatibility with existing records missing `worker_id`.
- **Acceptance Criteria & Verification Tests:** Simulated exception in every `add_trace_event` call leaves terminal analysis state intact; conditional CAS rejects double-finalization; lifespan test verifies multi-worker guard skips reaping foreign active instances.
- **Dependencies & Priority:** **P1 (#7)** — No external dependencies; completes Batch B cleanly.

---

## P2 — Latency, Observability & Environment Hygiene

### `I-08`: Profile Verification Sub-Stages, Bound Latency & Benchmark Optional ONNX Reranker
- **Severity & Root Cause:** **High Latency Bottleneck.** Phase 3 profiled verification at **`~70–85%` of server runtime** (`p50: 5.65 s`, `p95: 12.10 s`, `max: 34.36 s` on `q019` 8 claims; live fresh run took `15.15 s` in `claims.verified`). Meanwhile, sub-stages (`decomposition_ms`, `claim_retrieval_ms`, `batch_nli_ms`) are not separated in trace telemetry, and `reranker.enabled: false` leaves `rerank_score: null` even though direct ONNX `ms-marco-MiniLM-L-6-v2` scored pairs in `0.1 s`.
- **Affected Files / Modules:**
  - `apps/api/app/rag/verification/pipeline/orchestrator.py`
  - `apps/api/app/rag/agent/graph/nodes/verification.py`
  - `apps/api/config/models.yaml` (`reranker`, `verification`)
  - `scripts/eval/` benchmark harnesses
- **Recommended Change:** Emit `decomposition_ms`, `claim_retrieval_ms`, and `nli_ms` inside `claims.verified`; measure enabling `reranker.enabled: true` (`0.1 s` CPU ONNX cost) vs `max_context_chunks` on retrieval precision (`Recall@3`, `MRR`) and total pipeline runtime; evaluate capping redundant secondary claim retrieval when all claims already match initial high-score (`RRF >= 0.02`) chunks — **only** after proving zero regression in grounding/citation metrics.
- **Expected Benefit & Risks:** Identifies exact milliseconds spent per verification stage and determines whether enabling the already-shipped ONNX reranker improves top-3 evidence density enough to shrink downstream NLI claim noise. *Risk:* Never skip verification or weaken coverage gates purely for speed.
- **Acceptance Criteria & Verification Tests:** Benchmark compares `Baseline (reranker off)` vs `reranker on` vs `bounded targeted search` on identical query sets, reporting `p50/p95` stage latencies and strict non-regression in faithfulness/citation scores.
- **Dependencies & Priority:** **P2 (#8)** — Blocked on `I-01` & `I-02` so benchmarks measure true rank & citation impact.

---

### `I-09`: Expose Persisted Token & Caching Telemetry on Public Analysis Contracts
- **Severity & Root Cause:** **Medium (Observability).** `2cb3b9e` fixed log scrubbing (`input_tokens=[REDACTED]`), yet `AnalysisResponse` / `GET /analyses/{id}/detail` / `export` still omit aggregated `prompt_tokens`, `completion_tokens`, and `total_tokens` recorded in `llm_ledger`, making per-query cost & efficiency impossible to compute via API/eval scripts without scraping logs.
- **Affected Files / Modules:**
  - `apps/api/app/llm/llm_ledger.py`
  - `apps/api/app/services/pipeline.py`
  - `apps/api/app/api/v1/schemas/analysis.py`
- **Recommended Change:** Persist ledger summary (`tokens: {prompt, completion, total, calls}`) on the analysis document and expose an optional `token_usage` summary object on `/detail` and `/export` (and optionally `AnalysisResponse`).
- **Expected Benefit & Risks:** Unlocks automated cost-accuracy Pareto curves in `run_baseline_eval.py` without parsing text logs. *Risk:* Negligible schema footprint; keep existing fields backward-compatible with `default=None`.
- **Acceptance Criteria & Verification Tests:** Live and mocked pipeline tests verify `detail["analysis"]` / `/export` report exact integer prompt/completion token totals matching `llm_ledger`.
- **Dependencies & Priority:** **P2 (#9)** — Standalone; accelerates `I-08` and publication reporting.

---

### `I-10`: Rebuild Broken `apps/api/.venv` Shebangs, Align Dev Extras & Document Runtime Compatibility
- **Severity & Root Cause:** **Medium (Developer Experience & Toolchain Reproducibility).** Console scripts under `apps/api/.venv/bin/` (`pip`, `uvicorn`, `pytest`) point to a stale moved path (`/Users/maithresh/Downloads/TrustRAG/.../python3.12`), forcing `python -m ...` workarounds; `ruff` is missing from `.venv`; `mlx-lm` lives in an unpinned external pipx Python `3.15.2` environment; and docs cite MongoDB `7.0` while host runs `9.0.8`.
- **Affected Files / Modules:**
  - `apps/api/pyproject.toml`, `apps/api/uv.lock`
  - `docs/deployment/onboarding-troubleshooting.md`, `README.md`
- **Recommended Change:** Document/script `uv sync --reinstall` cleanly for local devs when checkouts move; add `ruff` explicitly to `[project.optional-dependencies].dev` (if not already present) and an optional `[mlx]` macOS-arm64 marker extra (`mlx-lm; sys_platform == "darwin" and platform_machine == "arm64"`), and verify MongoDB `7.0` + `8.0`/`9.x` wire compatibility notes.
- **Expected Benefit & Risks:** Eliminates silent broken CLI commands (`uvicorn`, `pip`, `pytest`) and pins MLX versions in `uv.lock`. *Risk:* Adding environment-marker dependencies touches `uv.lock` and requires explicit dependency-change approval + CI matrix test.
- **Acceptance Criteria & Verification Tests:** Fresh `uv sync --locked` yields working `.venv/bin/pytest`, `.venv/bin/uvicorn`, `.venv/bin/ruff`, and `pip check` exits `0`.
- **Dependencies & Priority:** **P2 (#10)** — Low dependency; requires lockfile review.

---

## P3 — Production Security, Deployment & Corpus Contradiction Coverage

### `I-11`: Harden `docker-compose.yml`, Gate Public Schema/Metrics in Production & Audit CI Security Gates
- **Severity & Root Cause:** **High (Security / Deployment).** `docker-compose.yml` maps Qdrant (`6335:6333`, `6336:6334`) and service ports broadly (`0.0.0.0`) with a hardcoded fallback `${QDRANT_API_KEY:-trustrag-dev-key-change-me}`; `/openapi.json`, `/docs`, and `/api/v1/metrics` return `200` unauthenticated even outside `development`; GitHub Actions branch protections and security scanner exception handling were not verified live.
- **Affected Files / Modules:**
  - `docker-compose.yml`, `docker-compose.prod.yml` (separate override vs dev)
  - `apps/api/app/main.py` (conditional docs/OpenAPI & metrics auth in `production`)
  - `.github/workflows/`
- **Recommended Change:** Bind local dev Compose ports to `127.0.0.1:` (unless prod override sets reverse proxy), separate dev fallback credentials into an explicit `docker-compose.dev.yml` or require non-empty `QDRANT_API_KEY`, disable `/docs`/`/redoc`/`/openapi.json` (or gate behind auth) and restrict `/api/v1/metrics` (internal token or loopback/network ACL) when `APP_ENV=production`, and audit CI workflows for Bandit/pip-audit/Trivy failure enforcement.
- **Expected Benefit & Risks:** Closes unauthenticated attack-surface reconnaissance and exposed dev container defaults before staging/cloud rollout. *Risk:* Gating `/api/v1/metrics` in prod requires updating Prometheus scrape configs to supply internal bearer token or private network routing.
- **Acceptance Criteria & Verification Tests:** FastAPI test with `APP_ENV=production` confirms `/docs`, `/openapi.json` disabled (`404`) and `/api/v1/metrics` rejects anonymous public requests (`401`); Compose config check validates loopback bindings and no default prod secret fallback.
- **Dependencies & Priority:** **P3 (#11)** — Standalone infrastructure batch.

---

### `I-12`: Implement Corpus-Level Cross-Document Contradiction Discovery for `/conflicts`
- **Severity & Root Cause:** **Medium-High (Product Promise & Research Coverage).** `/conflicts` UI describes *"Cross-document divergence"*, yet `list_all_user_conflicts` (`claims_evidence.py:222-255`) only queries past `CONTRADICTED` claims and non-`VERIFIED` evidence. Silent conflicting documents in a KB (e.g., two active 2026 memos stating `$25` vs `$40` badge fee) appear completely conflict-free until a specific query forces both chunks into the same context and NLI trips `CONTRADICTED`.
- **Affected Files / Modules:**
  - `apps/api/app/services/claims_evidence.py`
  - `apps/api/app/rag/ingestion/pipeline.py` (or async background KB-scan task)
  - `apps/web/src/pages/ConflictsPage.jsx`
- **Recommended Change:** Either add an opt-in / async KB-level cross-document claim/fact conflict scan triggered post-ingestion (or update UI copy honestly if asynchronous scan is deferred), separating runtime query contradictions from indexed corpus contradictions in `ConflictsPage.jsx`.
- **Expected Benefit & Risks:** Closes the gap between UI marketing copy and true cross-document contradiction auditing. *Risk:* Pairwise NLI across large KBs scales quadratically unless pre-filtered by dense/BM25 similarity (`top_k` neighbors per ingested chunk).
- **Acceptance Criteria & Verification Tests:** Ingesting `aurora_conflicting_memo.txt` (`$40`) alongside `aurora_security_charter_2026.txt` (`$25`) surfaces a conflict record in `/api/v1/conflicts` (or explicitly distinguishes runtime vs corpus-scan states in UI/API).
- **Dependencies & Priority:** **P3 (#12)** — Builds cleanly after `I-03` verifier hardening.

---

## P4 — UI Accessibility, UX Polish & Cross-Platform Validation

### `I-13`: Fix Frontend Accessibility (`S1`–`S3`) & Minor Code Cleanups (`O1`–`O2`)
- **Severity & Root Cause:** **Medium (WCAG / Operability).** From [frontend-audit.md](../reports/frontend-audit.md):
  - `S1`: `ReliabilityAreaChart.jsx` renders per-point scores only via mouse hover (`onMouseMove`), unreachable via keyboard/screen reader.
  - `S2`: `ClaimRow.jsx` binds two separate toggle buttons (prose + chevron) to one disclosure state and constructs `bodyId` from filtered array index (`ClaimInspector.jsx`), breaking `aria-controls` on filter change.
  - `S3`: `ClaimRow.jsx` renders truncated 6-char `#xxxxxx` ObjectId prefix (timestamps collide within same second) with no full-ID title/copy/link.
  - `O1`/`O2`: Duplicate ternary branch in `ClaimInspector.jsx:95-99`; orphaned `SettingsSkeleton` JSDoc in `SettingsPage.jsx`.
- **Affected Files / Modules:**
  - `apps/web/src/components/charts/ReliabilityAreaChart.jsx`
  - `apps/web/src/components/workbench/ClaimRow.jsx`, `apps/web/src/components/workbench/ClaimInspector.jsx`
  - `apps/web/src/pages/SettingsPage.jsx`
- **Recommended Change:** Add keyboard-focusable point navigation + SR summary/table alternative in `ReliabilityAreaChart.jsx`; consolidate disclosure button & stable claim-ID `bodyId` + full evidence ID tooltip/suffix in `ClaimRow.jsx`; clean `O1`/`O2`.
- **Expected Benefit & Risks:** Restores full keyboard/screen-reader accessibility to dashboard charts and claim inspector. *Risk:* Minimal — localized to 4 React files with zero dependency changes.
- **Acceptance Criteria & Verification Tests:** Vitest RTL tests verify keyboard navigation updates announced point data in `ReliabilityAreaChart`, single `aria-expanded` toggle + unique `aria-controls` IDs in `ClaimRow`, and full evidence ID accessibility; ESLint passes at `--max-warnings 0`.
- **Dependencies & Priority:** **P4 (#13)** — No dependencies.

---

### `I-14`: Expand Live Playwright E2E Coverage & UX Handling for Duplicate Upload / Low-Trust Provenance
- **Severity & Root Cause:** **Medium (UX & End-to-End Regression Coverage).** Duplicate file uploads currently fail with raw `409 Conflict` rather than offering versioned replace/effective-window guidance; `ClaimInspector` shows `100%` reliability without surfacing citation-linkage mismatch warnings when fallback evidence was used; Playwright CLI `npm run test:e2e` tests only 4 auth/design checks (missing live KB upload -> `/documents/:id` segments -> Playground SSE -> JSON-LD export -> `/claims` / `/conflicts`).
- **Affected Files / Modules:**
  - `apps/web/src/components/kb/CollectionLedger.jsx`, `apps/web/src/components/workbench/ClaimInspector.jsx`
  - `apps/web/e2e/` (new Playwright specs alongside `auth.spec.js` & `design.spec.js`)
- **Recommended Change:** Render helpful `409 Conflict` duplicate-document guidance (linking existing doc/versioning workflow), flag `UNCHECKED` or citation-fallback claims clearly in `ClaimInspector`, and add an opt-in live-stack Playwright spec covering upload, `/documents/:id` chunks, Playground SSE, Trace, and Export.
- **Expected Benefit & Risks:** Prevents silent UX regressions across the core analysis workflow (`frontend-audit.md` open item `N3`). *Risk:* Live RAG Playwright tests require a running LLM server (`mlx`/`llama.cpp`) so they should stay cleanly separated from fast auth smoke specs in CI.
- **Acceptance Criteria & Verification Tests:** New Playwright spec passes cleanly end-to-end against local native stack with `0` console/page/HTTP errors.
- **Dependencies & Priority:** **P4 (#14)** — Benefits from `I-04` and `I-13`.

---

### `I-15`: Execute Cross-Platform Clean-Room Verification (macOS Apple Silicon, Linux Ubuntu, Windows PowerShell & Docker)
- **Severity & Root Cause:** **Medium (Portability).** Live end-to-end verification in Phases 1–3 covered native Apple M2 macOS only; Docker Compose, Ubuntu `x86_64` (CPU/CUDA), and Windows 10/11 PowerShell (`scripts\serve.ps1`) have not been verified end-to-end with real locked installs (`uv sync --locked`, `npm ci`, `vite build`) and live inference (`llama.cpp` / `Ollama`).
- **Affected Files / Modules:**
  - `scripts/serve.py`, `scripts/serve.ps1`, `docker-compose.yml`, `apps/web/vite.config.js`
- **Recommended Change:** Execute a structured clean-checkout verification pass per target platform: `uv sync --locked` -> `npm ci` -> `npm run build` (checking `dist/_headers`) -> `serve.py serve` -> E2E analysis ingest+query+abstention -> report cold/warm latency and RSS separately per OS.
- **Expected Benefit & Risks:** Converts "unit/CI-assumed" platform claims into measured cross-platform readiness proof. *Risk:* Requires access to Linux/Windows test hosts or clean Docker containers.
- **Acceptance Criteria & Verification Tests:** Signed platform matrix recording exact OS, build command, Vite production preview verification, and full E2E analysis output on macOS, Linux, Docker Compose, and Windows.
- **Dependencies & Priority:** **P4 (#15)** — Execute after `I-10` and `I-11`.
