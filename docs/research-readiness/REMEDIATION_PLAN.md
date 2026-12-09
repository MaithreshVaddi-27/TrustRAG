# Remediation Plan

> **Date:** 2026-12-09
> **Source:** `FULL_PROJECT_AUDIT.md`, `STALE_REFERENCE_REPORT.md`,
> `DEEP_CLEAN_CANDIDATES.md`.
> **Rule:** incremental, verified, preserving research data, user changes and
> backward compatibility. No blind deletion, no unrelated refactoring.

## Already done this session

| Item | Change | Verification |
|---|---|---|
| Gemini allowlist | `apps/api/config/models.yaml`: only `gemini-4-hydrogen` (free tier), default set to it | `test_config.py` 45 passed; live provider list shows one model |
| Env hint | `.env.example` `GEMINI_MODEL` comment → `gemini-4-hydrogen` | key set unchanged |
| Allowlist test | `tests/test_config.py` asserts the current default instead of a hardcoded ID | passed |
| react-router CVEs | `react-router-dom` `^7.18.7` | `npm audit --omit=dev` → 0; 112 tests, lint, build pass |
| Broken landing link | `hero.js` → `docs/engineering/benchmark-results/eval_accuracy_gemma3_1b.json` | existence check passes |
| Root `.DS_Store` | removed | n/a |

## Phase 2 work (needs approval)

Ordered by value/risk. Each step re-runs the relevant gates.

1. **Update the live architecture guide.**
   `docs/architecture/project-guide.md` lines 410 and 514: `lib/api.js` →
   `lib/httpClient.js`. Verify: grep returns no old path in live docs.
2. **Annotate historical reports.**
   Add one "paths are as of the date written" line to the point-in-time reports
   listed in `STALE_REFERENCE_REPORT.md` §3 instead of rewriting history.
3. **Investigate the pytest teardown error.**
   Reproduce with `pytest -q`, capture the native stack, and decide whether it
   is ONNX Runtime, MLX, or a test fixture. Do not suppress it silently.
4. **Python CVE scan.**
   Install `pip-audit` (or run it via `uvx`) and record the result.
5. **Docker verification.**
   When a daemon is available: `docker compose build` and a container smoke
   test of `/api/v1/health`.
6. **Dead-export scan.**
   Run `knip` (web) and `vulture` (api); delete only what the evidence proves
   unreachable, in a dedicated change.
7. **Decide the untracked file**
   `apps/api/trustrag-brave-festival-guide.txt`: keep (track it) or delete.
8. **Optional: MLX default.**
   If 1B is the intended default, change `model_mlx` in `models.yaml` and the
   matching comment; otherwise leave the 3B default.

## Out of scope (unchanged)

- Research datasets, benchmarks and raw results (`experiments/`,
  `docs/engineering/benchmark-results/`, `docs/evaluation/results/`).
- Deferred restructuring items (test grouping, `main.py` extraction, service
  splits) recorded in `RESTRUCTURING_REPORT.md` §5.
- Committing or pushing anything.

## Stop conditions

- A gate goes red and the cause is unclear → stop and report.
- A change would delete tracked research data or a user change → stop.
- A fix requires touching a patch target that tests hold → rewrite the tests in
  the same change or defer.
