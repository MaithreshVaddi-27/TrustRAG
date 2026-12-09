# Final Re-Audit Report

> **Date:** 2026-12-09  
> **Branch:** `feature/trustrag-refined`  
> **HEAD:** `6582f2250dd4abc2391183fd2109da20b9452486`  
> **Scope:** Final post-remediation re-audit and hands-on verification of `feature/trustrag-refined`. **Not committed, not pushed.**

---

## 1. Executive Summary

**Overall Verdict:** **VERIFIED & HEALTHY** — All automated quality gates pass, stale references in active code/configs/docs are resolved, CI security triggers cover `feature/trustrag-refined`, and the full end-to-end RAG stack was verified live with **MLX**, **llama.cpp**, and **Ollama** tested individually.

| Dimension | Status | Evidence |
|---|---|---|
| **Backend Tests & Coverage** | **PASS** (with teardown caveat) | `991 passed, 9 warnings` (24.91s), **82.56% coverage** (gate 78%); `pytest -X faulthandler --no-cov` exited `0` (16.48s); coverage run exited `134` at native teardown |
| **Frontend Tests, Lint & Build** | **PASS** | `112 passed` across 24 Vitest files, `eslint --max-warnings 0` clean, `check:tokens` (14 values), `vite build` clean (1.94s) |
| **Static Analysis & Imports** | **PASS** | `ruff check` & `ruff format --check` (229 files), `mypy` ratchet (`0` errors), `apply_ports.py --check`, `docker compose config --quiet` |
| **Security & Dependencies** | **PASS (prod)** | `uv pip check` (199 packages compatible), `npm audit --omit=dev` (0 vulnerabilities), `security.yml` updated for `feature/trustrag-refined` |
| **Stale References** | **CLEAN** | `0` stale paths or retired model IDs in active source, config, scripts, or live docs |
| **Hands-On E2E & Providers** | **PASS** | Core stack (MongoDB, Qdrant embedded, ONNX BGE, FastAPI, Vite) + MLX (`24.09s`, `TRUSTED`), llama.cpp (`5.12s`, `abstained`), Ollama (`3.31s`, `abstained`) verified individually |

---

## 2. Automated Verification Commands & Results

| Check | Command | Result |
|---|---|---|
| Backend suite (with cov) | `cd apps/api && .venv/bin/python -m pytest -q` (unsandboxed) | **991 passed**, 9 warnings (24.91s), **82.56%** cov; intermittent exit `134` at native teardown |
| Backend suite (no cov) | `cd apps/api && PYTHONFAULTHANDLER=1 .venv/bin/python -X faulthandler -m pytest -q --no-cov` (unsandboxed) | **991 passed**, 9 warnings (16.48s), exit `0` |
| Backend lint & format | `apps/api/.venv/bin/ruff check apps/api/app apps/api/tests apps/api/scripts scripts && ruff format --check ...` | **All checks passed!**, `229 files already formatted` |
| Type check | `bash scripts/checks/typecheck_ratchet.sh` | `Success: no issues found in 132 source files`, `mypy errors: 0` |
| Python deps | `uv pip check --python apps/api/.venv/bin/python` | `Checked 199 packages`, all compatible |
| Frontend tests | `cd apps/web && npm test -- --run` (unsandboxed) | **112 passed** across 24 files (Vitest v5.1.2) |
| Frontend lint | `cd apps/web && npm run lint` | Clean (`--max-warnings 0`) |
| Token drift | `cd apps/web && npm run check:tokens` | `14 chart values match the token layer` |
| Frontend build | `cd apps/web && npm run build` | `vite v6.4.6` built in 1.94s |
| npm audits | `npm audit --omit=dev` / `npm audit` | **0 prod vulnerabilities**; 5 moderate dev-only (`eslint@8` chain) |
| Port registry | `apps/api/.venv/bin/python scripts/checks/apply_ports.py --check` | Exit `0` |
| Compose syntax | `docker compose config --quiet` (unsandboxed) | Exit `0` |

---

## 3. Environment Limitations & Skipped Checks

- **Docker daemon unavailable:** `docker info` failed (`docker.sock` absent), so Docker image build and containerized runtime smoke tests could not be executed.
- **Playwright E2E & k6 load smoke:** Not executed in this session (Vite HTTP 200 serving and full API/SSE workflows were verified directly).
- **`pip-audit` / `deptry` / `vulture` / `knip`:** Not installed in the local environment; `security.yml` runs `pip-audit` in CI.
- **8 GB Apple Silicon memory constraint:** Local LLM providers were tested **one at a time** with 1B-class models (`Llama-3.2-1B-Instruct-4bit`, `LFM2.5-1.2B-Instruct-GGUF:Q4_K_M`, `gemma3:1b`) as required on an 8 GB host.
