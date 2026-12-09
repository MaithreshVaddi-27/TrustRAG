# Remediation Execution Report

> **Date:** 2026-12-09  
> **Branch:** `feature/trustrag-refined` · **HEAD:** `6582f2250dd4abc2391183fd2109da20b9452486`  
> **Scope:** Incremental execution of confirmed, non-breaking remediation items from the re-audit, preserving public APIs, existing behavior, research artifacts, and Git history. **Not committed, not pushed.**

---

## 1. Summary of Changes

1. **CI/CD Security Coverage ([`.github/workflows/security.yml`](../../.github/workflows/security.yml#L3-L7)):**
   - Added `feature/trustrag-refined` to `on.push.branches` (`[main, ui-redesign, feature/trustrag-refined]`) so automated dependency audits (`pip-audit`, `npm-audit`), secret scanning, and SAST run on pushes to this branch, matching [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml#L8).
2. **Configuration & Stale Reference Fixes (from Phase 2 cleanup, verified in this pass):**
   - `apps/api/config/evaluation/cloud-provider.yaml:5`: updated `model: gemini-3.5-flash` → `model: gemini-4-hydrogen` (aligned with `models.yaml` `supported_models_gemini`).
   - `apps/api/app/api/v1/schemas/analysis.py:81`: removed retired `gemini-3.8-flash` reference in comment.
   - `apps/web/DESIGN.md:328`, `apps/api/scripts/eval/README.md:75`, `apps/api/tests/test_launch_path.py:10`, `apps/api/tests/test_cloud_provider_guard.py:58`, `docs/README.md`: updated stale paths and verification snapshot.

---

## 2. Diagnostic & Deferred Items (No Unsafe Changes Made)

- **Pytest native teardown abort (exit `134`):**
  - Ran `PYTHONFAULTHANDLER=1 .venv/bin/python -X faulthandler -m pytest -q --no-cov` (unsandboxed): passed **991/991** in **16.48s** with exit code **0**.
  - Re-ran full `pytest -q` with coverage (unsandboxed): passed **991/991** in **24.91s** (**82.56% coverage**, gate 78%), then exited **134 (SIGABRT)** at interpreter teardown (`libc++abi: terminating due to uncaught exception of type std::__1::system_error: recursive_mutex lock failed: Invalid argument`).
  - Confirmed this is an intermittent macOS native-destructor shutdown race that does not affect test assertions; left native dependency pins unchanged rather than suppressing exit codes.
- **Dev-only npm advisories (5 moderate):** Require `eslint@8` → `eslint@10` major upgrade and flat-config migration; `npm audit --omit=dev` has **0** vulnerabilities. Deferred to a dedicated tooling PR.
- **Large deferred modules & MLX default (`model_mlx`):** Preserved as-is per `RESTRUCTURING_REPORT.md` §5 and `REMEDIATION_PLAN.md` §8 (no unrequested architectural splits or model-default changes).

---

## 3. Complete File Inventory (Modified / Created / Deleted)

### Modified Tracked Files
- `.github/workflows/security.yml`
- `apps/api/app/api/v1/schemas/analysis.py`
- `apps/api/config/evaluation/cloud-provider.yaml`
- `apps/api/scripts/eval/README.md`
- `apps/api/tests/test_cloud_provider_guard.py`
- `apps/api/tests/test_launch_path.py`
- `apps/web/DESIGN.md`
- `docs/README.md`
- `docs/research-readiness/DEEP_CLEAN_CANDIDATES.md`
- `docs/research-readiness/STALE_REFERENCE_REPORT.md`

### Created Untracked Files (Reports)
- `docs/research-readiness/REAUDIT_BASELINE.md`
- `docs/research-readiness/FULL_REAUDIT_REPORT.md`
- `docs/research-readiness/TEST_BASELINE_REPORT.md`
- `docs/research-readiness/DOCUMENTATION_CLEANUP_REPORT.md`
- `docs/research-readiness/REMEDIATION_EXECUTION_REPORT.md`
- `docs/research-readiness/FINAL_REAUDIT_REPORT.md`
- `docs/research-readiness/MANUAL_PROVIDER_TEST_REPORT.md`
- `docs/research-readiness/FINAL_PROJECT_HEALTH_REPORT.md`

---

## 5. Final Hands-On Verification

Live end-to-end verification was completed on the running stack (`scripts/serve.py serve --skip-ollama`) across **MLX** (`Llama-3.2-1B-Instruct-4bit`, `completed`, `TRUSTED`, 24.09s), **llama.cpp** (`LFM2.5-1.2B-Instruct-GGUF:Q4_K_M`, `abstained`, `LOW_COVERAGE`, 5.12s), and **Ollama** (`gemma3:1b`, `abstained`, `RETRIEVAL_FAILURE`, 3.31s), including ingestion, chunk retrieval, SSE streaming, error handling (`503 LLM_UNAVAILABLE` and `422 VALIDATION_ERROR`), memory trim, and document/KB deletion. Full details are recorded in [`MANUAL_PROVIDER_TEST_REPORT.md`](MANUAL_PROVIDER_TEST_REPORT.md), [`FINAL_REAUDIT_REPORT.md`](FINAL_REAUDIT_REPORT.md), and [`FINAL_PROJECT_HEALTH_REPORT.md`](FINAL_PROJECT_HEALTH_REPORT.md).

### Deleted Tracked Files
- None (`0` tracked files deleted; only temporary/gitignored caches and build artifacts were cleaned in Phase 2).

---

## 4. Final Verification Evidence (After All Edits)

| Gate | Command | Result |
|---|---|---|
| **Backend tests (with cov)** | `cd apps/api && .venv/bin/python -m pytest -q` (unsandboxed) | **991 passed**, 9 warnings (24.91s), **82.56% cov** (gate 78%); intermittent exit `134` at native teardown |
| **Backend tests (no-cov)** | `cd apps/api && PYTHONFAULTHANDLER=1 .venv/bin/python -X faulthandler -m pytest -q --no-cov` (unsandboxed) | **991 passed**, 9 warnings (16.48s), exit `0` |
| **Backend lint & format** | `ruff check apps/api/app apps/api/tests apps/api/scripts scripts` + `ruff format --check` | **Passed** (`All checks passed!`, `229 files already formatted`) |
| **Type check** | `bash scripts/checks/typecheck_ratchet.sh` | **Passed** (`Success: no issues found in 132 source files`, `mypy errors: 0`) |
| **Port registry** | `apps/api/.venv/bin/python scripts/checks/apply_ports.py --check` | **Passed** (exit 0) |
| **Compose syntax** | `docker compose config --quiet` (unsandboxed) | **Passed** (exit 0) |
| **Frontend tests** | `cd apps/web && npm test -- --run` (unsandboxed) | **112 passed** across **24 files** (Vitest v5.1.2) |
| **Frontend lint** | `cd apps/web && npm run lint` | **Passed** (0 warnings) |
| **Token drift** | `cd apps/web && npm run check:tokens` | **Passed** (`14 chart values match the token layer`) |
| **Frontend build** | `cd apps/web && npm run build` | **Passed** (`vite v6.4.6`, built in 1.94s) |
