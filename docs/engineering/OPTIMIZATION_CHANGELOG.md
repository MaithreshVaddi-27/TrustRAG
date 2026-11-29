# TrustRAG optimization changelog

**2026-11-29 · `feature/trustrag-refined` · against `f04e1cc`**

## Implementation and evidence

| Slice | Before | After and verification |
|---|---|---|
| Browser analysis observation | Interval requests overlapped; status handlers from replaced runs could interfere; poll exhaustion could present unfinished work as complete. | A single-flight reconciliation loop per run accepts terminal REST state, with SSE as a prompt to read sooner. The slow-request test observed five calls before versus one outstanding after; this is synthetic request-count evidence, not a production speedup. Tests verify stale run isolation and timeout without completion. No server-side cancellation or retry idempotency is implied. |
| Browser account isolation | A shared query cache could outlive the account that populated it; an older response could clear a newer session. | Key the query client to explicit session changes and guard stale 401 and logout callbacks. Cache-isolation and interceptor regressions pass. In-flight old requests can still finish; cross-tab invalidation and delayed logout were not separately proven. |
| Empty-state and evidence copy | A fresh dashboard implied completed checks; landing copy overstated hallucination prevention and retrieval evidence. | Zero-run UI explains that there are no reviewed incidents or verified answers. Landing cites the observed evidence-text outcome, not independent grounding. Dashboard regression passes. |
| llama.cpp provider status | Configured URLs ending `/v1` or `/v1/` returned false disconnected results against a compatible fixture. | Catalog probes normalize the suffix. Regression failed before and on baseline replay (`assert False is True`), then passed for all three URL shapes. Reachability and execution remain separate; routing unchanged. |
| Evaluation v2 | A nonmatching nonempty evidence response could score precision `1.0`; service failures could enter quality counts; persisted outages could time out in the evaluator. | Count actual substring matches, preserve unscored reasons, recognize `outage`, separate unavailable evidence, retain API-recorded model provenance, and keep v1 artifacts untouched. Baseline replay reproduced `assert 1.0 == 0`, `assert [False, False, False] == [None, None, None]`, and timeout instead of outage. Focused tests passed with the fix. Service-diagnosed abstentions separately failed before (`assert True is None`) and passed after; a second replay was not recorded for those cases. No fresh live matrix or full transport-failure report test. |
| Standalone API image health | The runtime probe depended on builder-only `wget`, hard-coded port 8000 and used the always-200 endpoint. | Runtime `curl` checks `/api/v1/health/ready` at `${PORT:-8000}`. Compose config parsed; no image build or boot verified. |

The deployment guide now treats the recipes as staging references, warns against overlapping API revisions, distinguishes HTTP liveness from storage readiness, documents explicit production CORS origins, and recommends database-scoped access and restricted connectivity. These are guidance changes, not a verified deployment or a fix for process-local ownership.

## File inventory

Paths below are relative to the repository root unless a group prefix is given.

| Group | Modified | Added |
|---|---|---|
| `apps/api/` | `Dockerfile`, `app/llm/providers/health.py`, `scripts/eval/README.md`, `scripts/eval/eval_accuracy.py`, `scripts/eval/run_matrix.sh`, `tests/test_eval_package.py`, `tests/test_provider_probes.py` | None |
| `apps/web/src/` | `components/dashboard/AttentionPanel.jsx`, `components/landing/data/hero.js`, `hooks/useAnalysisStream.js`, `lib/api.js`, `lib/api.test.js`, `main.jsx`, `pages/DashboardPage.test.jsx`, `services/auth.js`, `store/authStore.js` | `components/app/SessionQueryProvider.jsx`, `components/app/SessionQueryProvider.test.jsx`, `hooks/useAnalysisStream.test.js` |
| `docs/engineering/` | `PERFORMANCE_REPORT.md` | `FINAL_PROJECT_AUDIT.md`, `SECURITY_REPORT.md`, `PRODUCTION_READINESS.md`, `MODEL_PROVIDER_EVALUATION.md`, `OPTIMIZATION_CHANGELOG.md` |
| `docs/deployment/` | `DEPLOYMENT_GUIDE.md` | None |

**Files removed: none.** Removed the unused hook member `getTraceEvents` after checking consumers. Ignored output, dependencies, caches, runtime data and historical evidence were not deleted. No dependency, default model, fallback routing or public rate-limit changes. No commit, push or deployment.

## Verification summary

- Backend: 889 passed, 10 warnings, 81.31% coverage (78% floor), 23.64 s. Targeted Ruff lint, matrix shell syntax and the mypy ratchet passed (zero errors across 122 source files). Project-wide Ruff lint and `pip check` passed on the earlier baseline. The image and pinned CI format check were not verified.
- Frontend: lint, 100 Vitest tests in 23 files with two workers, and Vite build passed (2.50 s build). Earlier browser smoke was not consistently green: subsequent Playwright runs stopped affected cases at registration HTTP 429; no cause established. Brave reached the authenticated dashboard and collection creation, not end-to-end ingestion and inference.
- No production latency improvement, accepted request capacity, or model speed/cost improvement is claimed. See [performance](PERFORMANCE_REPORT.md) and [provider evaluation](MODEL_PROVIDER_EVALUATION.md) for the observed quantities and their limits.
