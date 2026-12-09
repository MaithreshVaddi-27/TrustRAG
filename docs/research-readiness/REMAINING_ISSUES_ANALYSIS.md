# Remaining Issues Root-Cause Analysis

> **Date:** 2026-12-09 · **Branch:** `feature/trustrag-refined` · **HEAD:** `6582f22`  
> **Mode:** Read-only root-cause investigation. No source files or dependencies were modified.

---

## 1. Provider Reliability (`LOW_COVERAGE` on llama.cpp & `RETRIEVAL_FAILURE` on Ollama)

### 1.1 `llama.cpp` (`LFM2.5-1.2B-Instruct-GGUF:Q4_K_M`) → `LOW_COVERAGE` (`UNCERTAIN`, `0.5`)
- **Evidence:** In [`MANUAL_PROVIDER_TEST_REPORT.md`](MANUAL_PROVIDER_TEST_REPORT.md) §2.2, retrieval returned `4` evidence chunks, decomposition extracted `2` claims, and NLI verified `1/2` claims as `SUPPORTED` (`coverage = 0.50`).
- **Root Cause:** **Valid safety abstention, not a provider or client defect.** [`apps/api/config/models.yaml`](../../apps/api/config/models.yaml#L254-L256) sets `minimum_evidence_coverage: 0.80` and `abstain_below: 0.50`. In [`verdict.py`](../../apps/api/app/rag/verification/verdict.py#L407-L441), `0.50 < 0.80` fails `passes_coverage` and `0.50 >= abstain_below` yields `UNCERTAIN` + `DiagnosisType.LOW_COVERAGE` (`"Only 1/2 claims supported by evidence"`). Using the same 1.2B model for both generation and NLI verification limits recall on multi-clause claims.
- **Severity:** **Info / Expected Behavior** (small-model NLI capacity limit).
- **Proposed Fix:** No code bug to fix. For higher pass rates on local runs, use a `>= 3B` generator/verifier or decouple `verification_provider` from a 1B generator.
- **Validation Criteria:** Run identical query/KB with a `>= 3B` model and confirm `claims` support ratio `>= 0.80`.

### 1.2 `Ollama` (`gemma3:1b`) → `RETRIEVAL_FAILURE` (`FAILED`, `0.0`)
- **Evidence:** In [`MANUAL_PROVIDER_TEST_REPORT.md`](MANUAL_PROVIDER_TEST_REPORT.md) §2.3, `evidence` returned `2` chunks (`evidence=200(2)`) and SSE emitted `generation.completed` (`1259ms`), yet `claims` was `0` and diagnosis reported `RETRIEVAL_FAILURE: ["No claims extracted for verification"]`.
- **Root Cause:** **Two-part cause:** (1) `gemma3:1b` (`is_small_model == True`) returned empty/meta-filtered `claims: []` during [`decompose_answer_to_claims`](../../apps/api/app/rag/verification/pipeline/decomposition.py#L25-L65) (either `ClaimDecomposition(claims=[])` or all items filtered by the `("the user", "this is", "the question")` prefix check). (2) In [`verification.py`](../../apps/api/app/rag/agent/graph/nodes/verification.py#L171-L187) and [`verdict.py`](../../apps/api/app/rag/verification/verdict.py#L395-L401), `len(claims) == 0` on a non-refusal answer is hardcoded to `DiagnosisType.RETRIEVAL_FAILURE` even when retrieval actually succeeded (`len(chunks) > 0`).
- **Severity:** **Low** (misleading diagnosis label when retrieval succeeded but 1B decomposition yielded 0 claims).
- **Proposed Fix:** In `verification.py` / `verdict.py`, distinguish empty retrieval (`len(chunks) == 0` → `RETRIEVAL_FAILURE`) from zero-claim decomposition (`len(chunks) > 0 and len(claims) == 0` → e.g. `VERIFICATION_FAILURE` or `"Answer produced no verifiable claims"`), preserving `verdict_status="FAIL"` and `reliability_score=0.0`.
- **Validation Criteria:** Unit test in `test_verification.py` asserting non-empty chunks + empty claims emits the distinct diagnosis without changing `FAIL` / `0.0` abstention semantics.

---

## 2. macOS `SIGABRT` (Exit `134`) at Pytest Teardown

- **Evidence:** Full `pytest -q` (with `pytest-cov`) passed `991/991` (`82.56%` cov) and exited `134` with `libc++abi: terminating due to uncaught exception of type std::__1::system_error: recursive_mutex lock failed: Invalid argument`. Running `PYTHONFAULTHANDLER=1 .venv/bin/python -X faulthandler -m pytest -q --no-cov` passed `991/991` with exit `0`.
- **Root Cause:** Order-dependent C++ static-destructor / `atexit` teardown race on macOS `arm64` across native extensions (`onnxruntime`, `pymupdf`, `torch`) when `pytest-cov` writes coverage data at interpreter shutdown. Does not occur on Linux CI (`ci.yml`) and does not affect test assertions.
- **Severity:** **Low** (macOS local teardown race only; CI Linux unaffected).
- **Proposed Fix:** Do **not** suppress exit codes globally. Add a local diagnostic helper or document `--no-cov` for fast local runs and `pytest --junitxml=...` when inspecting native teardown on macOS; optionally test `onnxruntime` / `pymupdf` version alignment in a dedicated branch.
- **Validation Criteria:** Reproducible 10-run local loop recording exit codes with and without `--cov` to confirm whether `pytest-cov` atexit ordering is the trigger.

---

## 3. Dev-Only npm Advisories (5 Moderate)

- **Evidence:** `npm audit --omit=dev` reports **0 vulnerabilities**. Full `npm audit` reports 5 moderate advisories: `eslint` (direct, `^8.57.0`), `file-entry-cache`, `flat-cache`, `glob`, `rimraf`.
- **Root Cause:** `apps/web/package.json` pins `eslint@^8.57.0` with `.eslintrc.cjs`, `eslint-plugin-react@^7.35.0`, `eslint-plugin-react-hooks@^4.6.2`, and `eslint-plugin-react-refresh@^0.4.9`. Upgrading `eslint` to `10.x` (the `npm audit fix --force` target) requires migrating `.eslintrc.cjs` to ESLint flat config (`eslint.config.js`) and verifying plugin compatibility.
- **Severity:** **Low** (dev-only build/lint tooling; zero runtime/production exposure).
- **Proposed Fix:** Keep `eslint@^8.57.0` until a dedicated PR migrates `.eslintrc.cjs` → `eslint.config.js` and bumps `eslint` + `eslint-plugin-react*` together.
- **Validation Criteria:** `npm run lint` (`--max-warnings 0`), `npm test -- --run`, `npm run build`, and `npm audit` all exit `0` after migration.

---

## 4. Deferred Refactoring Evaluation

| Module | Lines | Should It Be Split Now? | Rationale |
|---|---:|---|---|
| `apps/api/app/services/pipeline.py` | 1,151 | **No (defer)** | Already extracted from `analysis_service.py` with `_svc_mod` lazy patch-target resolution; splitting further requires rewriting `test_analyses.py` / `test_lifecycle.py` patches for no functional gain. |
| `apps/web/src/styles/workspace/surfaces.css` | 1,168 | **No (defer)** | CSS cascade order is sensitive; splitting without a full multi-page visual Playwright/browser pass risks regressions. |
| `apps/api/app/services/kb_service.py` | 739 | **No (defer)** | Cohesive KB CRUD + ingestion orchestration; tests patch package-level `get_collection` / `get_qdrant_client`. |
| `apps/api/app/main.py` | 619 | **No (defer)** | `tests/test_lifespan.py` patches 20+ globals directly on `app.main`. |
| `apps/api/app/rag/ingestion/parser.py` | 598 | **No (defer)** | Single-responsibility document parser; clean internal helpers. |
| `apps/api/app/llm/model_registry.py` | 514 | **No (defer)** | Single source of truth for model instantiation; well-covered by `test_local_llm.py` and `test_config.py`. |

---

## 5. Unverified Gates & Infrastructure Limitations

| Gate | Status | Limitation / How to Validate |
|---|---|---|
| **Docker build & Compose boot** | Blocked locally | Docker daemon not running (`docker.sock` absent). Validate on a host with Docker Desktop/Engine via `docker compose build && docker compose up -d` and `curl -fsS http://127.0.0.1:8000/api/v1/health/ready`, or via `.github/workflows/ci.yml` (`docker-build` job). |
| **Playwright E2E (`apps/web/e2e/`)** | Not run | Requires running stack + Chromium (`cd apps/web && npx playwright test`). |
| **k6 load smoke (`load-test/smoke.js`)** | Not run | Requires `k6` binary + running stack (`k6 run load-test/smoke.js`). |
| **`pip-audit` / `deptry` / `vulture` / `knip`** | Not installed locally | `pip-audit` runs in CI (`.github/workflows/security.yml` now covers `feature/trustrag-refined`). Install/run `uvx pip-audit`, `uvx deptry`, `uvx vulture`, and `npx knip` in an online dev/CI environment before any dependency removal. |
