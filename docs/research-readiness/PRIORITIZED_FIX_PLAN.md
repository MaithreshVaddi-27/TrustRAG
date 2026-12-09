# Prioritized Fix Plan

> **Date:** 2026-12-09 · **Branch:** `feature/trustrag-refined` · **HEAD:** `6155e22`  
> **Status:** `FIX-01`, `FIX-02`, `FIX-03`, and `FIX-04` (Docker, k6, Playwright) executed & verified; `FIX-05` diagnosed (`--no-cov` clean, `--cov` single-file `fail_under=78` exit 1).

---

## P1 — High Value, Low Risk (Code & CI Correctness)

| ID | Issue | Proposed Fix | Status |
|---|---|---|---|
| **FIX-01** | `verification.py` / `verdict.py` labels zero-claim decomposition (`len(chunks) > 0 and len(claims) == 0`) as `RETRIEVAL_FAILURE`. | Distinguished message in `verification.py` when `chunks` is non-empty + added unit test in `tests/test_agent.py`. | **Done** (`992 passed`) |
| **FIX-02** | Validate Docker image build & Compose runtime boot. | Built `trustrag-api`, ran `docker compose up -d --wait`, verified `api` + `web` healthy and `/api/v1/health/ready` (`mongodb: ok, qdrant: ok`), tore down with `docker compose down`. | **Done** |

## P2 — Tooling & Quality Gates (Dedicated PRs)

| ID | Issue | Proposed Fix | Status |
|---|---|---|---|
| **FIX-03** | 5 moderate dev-only npm advisories (`eslint@8` chain). | Migrated `apps/web/.eslintrc.cjs` to ESLint 9 flat config (`apps/web/eslint.config.js`) + updated `eslint` & React ESLint plugins. | **Done** (`npm audit`: `0` vulnerabilities) |
| **FIX-04** | Run Playwright E2E, k6 smoke, `pip-audit`, `deptry`, `vulture`, `knip`. | Executed `k6 run load-test/smoke.js` (`p95=12.78ms`, 240/min rate limit enforced as expected) and `npm run test:e2e` (`4 passed, 1 skipped` in 5.4s). `pip-audit`/`deptry`/`vulture`/`knip` remain optional (not installed locally). | **Partial** (E2E + k6 verified) |
| **FIX-05** | Intermittent macOS pytest teardown SIGABRT (exit `134` with `--cov`). | Diagnostic confirmed `--no-cov` exits `0` consistently across repeated runs; single-file `--cov` exits `1` due to `fail_under=78` in `pyproject.toml`, and full-suite `--cov` remains subject to macOS native destructor order (`pymupdf`/`onnxruntime`/`torch`). | **Diagnosed** |

## P3 — Research Publication Execution (Separate Track)

| ID | Issue | Proposed Fix | Validation Criteria |
|---|---|---|---|
| **RES-01** | Gates 2–6 incomplete (`1/6` complete). | Follow `RESEARCH_READINESS_GAP_REPORT.md` §2 (P0 proxy fixes → P1 dataset freeze → P2 B1–B5 + T-Full runs → P3 blind annotation → P4 ablations/stats → P5 clean-tree release). | Clean-tree `freeze-manifest.json` (`dirty:false`) + published raw traces/rubrics. |

---

**Next Step:** Reply to approve which items (`FIX-01`–`FIX-05` or `RES-01`) you want implemented next. No source files or dependencies were modified in this pass.
