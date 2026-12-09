# Full Project Audit

> **Date:** 2026-12-09
> **Scope:** entire TrustRAG repository after the restructuring increment
> described in `RESTRUCTURING_REPORT.md` / `FINAL_PROJECT_STRUCTURE.md`.
> **Mode:** Phase 1 (read-only) plus the fixes the owner explicitly requested
> during the session (Gemini allowlist, react-router upgrade, landing link).
> **Branch:** `feature/trustrag-refined` (working tree had pre-existing changes;
> nothing was committed or pushed).

---

## 1. Method

- Read both restructuring documents and the repository conventions
  (`AGENTS.md`, `CONTRIBUTING.md`, `README.md`).
- Inventoried the tree (`git ls-files`: 634 tracked files) and preserved the
  pre-existing working-tree changes (`git status`).
- Audited source, tests, configs, dependencies, scripts, Docker/CI, docs and
  research artifacts.
- Ran every automated gate that does not need the Docker daemon.
- Stood up the real stack locally (MongoDB, Ollama, MLX, llama.cpp, FastAPI,
  Vite) and exercised it manually.

## 2. Environment

- macOS, Apple Silicon (`arm64`), Node 22, Python 3.12 venv.
- Docker daemon **unavailable** in this session → only `docker compose config`
  was validated; the image was not built.
- Web search tool returned HTTP 402 (provider billing); Google documentation
  was read directly with the fetch tool instead.

## 3. Automated results (all executed)

| Gate | Command | Result |
|---|---|---|
| Backend tests | `cd apps/api && .venv/bin/python -m pytest -q` | **991 passed**, 9 warnings, coverage **82.56%** (gate 78%) |
| Frontend tests | `cd apps/web && npm test -- --run` | **112 passed** (24 files) |
| Frontend lint | `npm run lint` (`--max-warnings 0`) | clean |
| Design tokens | `npm run check:tokens` | 14 chart values match the token layer |
| Frontend build | `npm run build` | built in ~2 s |
| Backend lint | `ruff check apps/api/app` | All checks passed |
| Type check | `bash scripts/checks/typecheck_ratchet.sh` | mypy errors **0** (ceiling 0) |
| Port registry | `python scripts/checks/apply_ports.py --check` | exit 0, no drift |
| Compose syntax | `docker compose config --quiet` | exit 0 |
| Python deps | `uv pip check --python .venv` | 167 packages, all compatible |
| npm prod audit | `npm audit --omit=dev` | **0 vulnerabilities** after the react-router upgrade |
| Config test file | `pytest tests/test_config.py` | 45 passed |

One caveat: after pytest finishes, a native library prints
`libc++abi: terminating due to uncaught exception ... recursive_mutex lock failed`.
It happens at interpreter teardown (ONNX/MLX native code) and does not affect the
991 passing results, but it is recorded as an open item.

## 4. Manual testing results

### Services stood up (1B models only, per owner instruction)
- MongoDB 27017, Ollama 11434, MLX 8080, llama.cpp router 9931,
  FastAPI 8000, Vite 5173.

### Local providers (inference + streaming)
| Provider | Model | Non-stream | Stream | Notes |
|---|---|---|---|---|
| Ollama | `gemma3:1b` | ✅ answered `pong` | ✅ SSE chunks | first call cold-loads |
| llama.cpp | `LFM2.5-1.2B-Instruct` | ✅ answered `pong` (7.6 s) | ✅ SSE chunks | router autoloads |
| MLX | `Llama-3.2-1B-Instruct-4bit` | ✅ answered (5.2 s) | ✅ SSE chunks | prompt caching active |

Error path: requesting a non-existent model from MLX returned HTTP **404** (correct).

### Application workflows
- Backend startup: MongoDB connect + index creation + ONNX embedding warmup all
  succeeded; `/api/v1/health` and `/health/ready` returned `ok`
  (MongoDB and Qdrant both reported ok).
- Registration, login (JWT), KB creation, document upload and background
  ingestion (`ingestion_status: completed`) all worked.
- Full analysis on MLX (`llm_provider=mlx`, 1B model) reached a terminal
  `abstained` state with diagnosis `LOW_COVERAGE` ("Only 3/4 claims supported").
  An earlier run failed with `GENERATION_ERROR` while the backend was configured
  for a 3B model the MLX server was not serving; after pinning both to 1B the
  workflow completed. This is a configuration-mismatch failure mode, not a code
  bug, but the error surface is worth keeping in mind.

### Gemini (owner-requested)
- Live model list for the configured key includes the whole Gemini 4 family
  (`argon`, `carbon`, `hydrogen`, `neon`) plus older models.
- Google's pricing documentation states only **`gemini-4-hydrogen`** is on the
  Free tier; `carbon`, `neon` and `argon` are paid-only (Argon is deprecated and
  redirects to Carbon on 2026-12-15).
- The allowlist in `apps/api/config/models.yaml` was reduced to
  `gemini-4-hydrogen`, `model_gemini` set to it, and the one allowlist-asserting
  test updated.
- Direct API calls to `gemini-4-hydrogen` succeeded intermittently (`pong`),
  but frequently returned **503 UNAVAILABLE** / ReadTimeout under free-tier load.
  Through the app the same failures surfaced as a clear `LLM_UNAVAILABLE`
  message naming the provider and the key. This is an environmental/free-tier
  reliability issue, correctly handled by the app.

### Resource rule
- Running several local inference servers at once competes for unified memory.
  The stack was reduced to **one local provider at a time** (MLX only while
  testing MLX; Ollama and llama.cpp stopped), as the owner requested.

### UI
- The Vite app loaded in a real browser (Playwright MCP) at
  `http://127.0.0.1:5173/`: landing page rendered with its full tree
  (hero, pipeline, measured-run panels, benchmarks, comparison, footer).
- Login/register routes and the workspace pages were present and linked.

## 5. Findings by severity

| # | Severity | Finding | Status |
|---|---|---|---|
| 1 | High | `react-router` advisories (1 critical, 1 high, 6 moderate in the full tree) via `react-router-dom@7.18.2` | **Fixed** — upgraded to `^7.18.7`; prod audit now 0; tests/lint/build re-passed |
| 2 | Medium | Landing-page evaluation link pointed at the non-existent `docs/backend/eval_accuracy_gemma3_1b.json` | **Fixed** in `apps/web/src/components/landing/data/hero.js` (now `docs/engineering/benchmark-results/...`) |
| 3 | Medium | Gemini 4 Hydrogen is unstable on the free tier (503 / ReadTimeout) | Environmental; app error handling verified. No code change |
| 4 | Low | Documentation still cites pre-restructuring paths (`lib/api.js`, `components/app|common/`, `styles/app/`) in 11 files | Partly addressed; see `STALE_REFERENCE_REPORT.md` |
| 5 | Low | Native teardown error after the pytest run (`recursive_mutex lock failed`) | Open; does not affect results |
| 6 | Low | Stray untracked file `apps/api/trustrag-brave-festival-guide.txt` | Left untouched (owner decision) |
| 7 | Low | macOS `.DS_Store` files scattered through the tree | Root one removed; others are gitignored |
| 8 | Info | `models.yaml` default MLX model is 3B while the owner asked for 1B-only testing | Not changed in the repo default |
| 9 | Info | No `pip-audit` in the venv → Python CVE scan not executed | `uv pip check` (compatibility) passed instead |
| 10 | Info | Docker daemon unavailable → image build/runtime untested | Compose syntax only |

## 6. What could not be verified

- Docker image build and runtime (no daemon).
- Python dependency CVEs (`pip-audit` absent).
- Gemini 4 Hydrogen under sustained load (free tier throttles).
- Visual QA of every page after the stylesheet rename (only the landing page
  was rendered in the browser session).

## 7. Unresolved issues

1. Native teardown error after pytest (item 5).
2. Whether `apps/api/trustrag-brave-festival-guide.txt` should be kept or deleted (item 6).
3. Whether the repo MLX default should move from 3B to 1B (item 8).

## 8. Post-audit remediation (dependency + native teardown)

**Python (uv.lock, all extras synced):** pyjwt 2.15.1, pymongo 4.20.2, urllib3 2.8.0,
setuptools 84.2.1, pyasn1 0.6.5, ragas 0.4.4, pillow 13.0.0, mcp 2.3.0, multidict 6.9.1,
opentelemetry-api 1.46.1, filelock 4.4.1, langgraph-sdk 0.4.14, certifi 2026.11.20,
dnspython 2.9.2, aiohttp 3.14.5, yarl 1.25.1.

**Residual Python advisories (no published fix):** `diskcache 5.6.3` (PYSEC-2026-2447),
`ecdsa 0.19.2` (PYSEC-2026-1325), `python-jose 3.5.0` (PYSEC-2026-4298). `python-jose`
is the JWT library; replacing it would be a code change, not a dependency bump.

**Web:** production audit 0; the remaining moderate advisories are in eslint 8's
`glob@7` chain (via rimraf) and require an eslint 9 flat-config migration.

**Native teardown abort:** the full pytest run intermittently exits 134 (SIGABRT)
after printing the summary, with `recursive_mutex lock failed` from a native
destructor. It was observed several times and also followed by six consecutive
exit-0 runs; the test results are always 991 passed. A per-module sweep and a
pairwise/triple sweep of the native-heavy modules (pymupdf, onnxruntime, torch,
qdrant) did not reproduce it in isolation, so it is an order-dependent native
shutdown race, not a test failure. Mitigation if it recurs in CI: pin or upgrade
`pymupdf`/`onnxruntime`, or run the suite in a subprocess whose exit code is read
from the JUnit XML rather than the interpreter status.
