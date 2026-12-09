# Prioritized Fix Plan

> **Date:** 2026-12-09 · **Branch:** `feature/trustrag-refined` · **HEAD:** `6582f22`  
> **Status:** **Awaiting owner approval** before any source or dependency changes.

---

## P1 — High Value, Low Risk (Code & CI Correctness)

| ID | Issue | Proposed Fix | Validation Criteria |
|---|---|---|---|
| **FIX-01** | `verification.py` / `verdict.py` labels zero-claim decomposition (`len(chunks) > 0 and len(claims) == 0`) as `RETRIEVAL_FAILURE` (observed on Ollama `gemma3:1b`). | Introduce or map to a distinct non-retrieval failure reason (e.g., `VERIFICATION_FAILURE` or `"Answer produced no verifiable claims"` while keeping `RETRIEVAL_FAILURE` strictly for `len(chunks) == 0`), preserving `FAIL` / `0.0` abstention. | New unit test in `test_verification.py` + full `pytest` pass. |
| **FIX-02** | Validate Docker image build & Compose runtime boot (currently unverified locally because Docker daemon is stopped). | Start Docker Desktop/daemon and run `docker compose build && docker compose up -d`, probe `/api/v1/health/ready`, then `docker compose down`. | Container reaches `healthy` (`mongodb: ok`, `qdrant: ok`). |

## P2 — Tooling & Quality Gates (Dedicated PRs)

| ID | Issue | Proposed Fix | Validation Criteria |
|---|---|---|---|
| **FIX-03** | 5 moderate dev-only npm advisories (`eslint@8` chain). | Migrate `apps/web/.eslintrc.cjs` to ESLint 9/10 flat config (`eslint.config.js`) and update `eslint` + `eslint-plugin-react*`. | `npm run lint`, `npm test -- --run`, `npm run build`, `npm audit` all exit `0`. |
| **FIX-04** | Run Playwright E2E, k6 smoke, `pip-audit`, `deptry`, `vulture`, `knip`. | Execute against running local stack / online env; only remove dead code/deps proven unreachable. | Zero E2E/k6 failures; `pip-audit` clean; `deptry`/`knip` report archived. |
| **FIX-05** | Intermittent macOS pytest teardown SIGABRT (exit `134` with `--cov`). | Run 10-iteration diagnostic comparing `--cov` vs `--no-cov` and native module import order (`onnxruntime`, `pymupdf`, `torch`) to isolate destructor race. | Root native extension identified without suppressing exit codes. |

## P3 — Research Publication Execution (Separate Track)

| ID | Issue | Proposed Fix | Validation Criteria |
|---|---|---|---|
| **RES-01** | Gates 2–6 incomplete (`1/6` complete). | Follow `RESEARCH_READINESS_GAP_REPORT.md` §2 (P0 proxy fixes → P1 dataset freeze → P2 B1–B5 + T-Full runs → P3 blind annotation → P4 ablations/stats → P5 clean-tree release). | Clean-tree `freeze-manifest.json` (`dirty:false`) + published raw traces/rubrics. |

---

**Next Step:** Reply to approve which items (`FIX-01`–`FIX-05` or `RES-01`) you want implemented next. No source files or dependencies were modified in this pass.
