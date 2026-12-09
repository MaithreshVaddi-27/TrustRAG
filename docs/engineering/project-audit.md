# TrustRAG — Comprehensive Project Audit (Final Principal-Engineering Review)

- **Branch:** `feature/trustrag-refined` (the task says `TrustRAG-refined`, which **does not exist**).
- **Scope:** entire repository; previously committed engineering reports treated as **hypotheses, re-verified**, not trusted.
- **Date:** 2026-11-29. No fabricated results; everything below is marked **measured** (run in this pass) vs **prior/unverified**.
- **Naming discrepancy (task vs repo):** task asks to update `docs/engineering/final-project-audit.md`. Real file is **`docs/engineering/project-audit.md`**. Also `SECURITY_REPORT.md`→**`SECURITY_AUDIT.md`**, `PRODUCTION_READINESS.md`→**`VALIDATION_REPORT.md`**, `PERFORMANCE_REPORT.md`→`PERFORMANCE_REPORT.md`; context `backend-second-pass.md`,`frontend-second-pass.md` exist. (User chose to update real files.)

## 1. Executive Summary

TrustRAG is a Retrieval-Augmented Generation platform: multi-tenant knowledge bases, local/cloud LLM execution, claims-evidence verification, and a React dashboard. Independent re-validation in this final pass **reproduced** the prior "green" baselines but found **several stale claims in prior reports** (stack, test counts, bundle metrics, package manager) and **two real issues**, one fixed:

1. **Frontend `npm audit`: 8 vulnerabilities (3 moderate, 5 high)** in dev-tooling `vite@6.4.3` + `launch-editor`. CI `security.yml` runs `npm audit --audit-level=high` → would **fail**. **Applied `npm audit fix`** (lockfile-only; **package.json unchanged**; **no new dependency**) → **0 vulnerabilities**; full lint/test/build/tokens/e2e re-run green. (Dev-server scope; not shipped-prod runtime, but blocks the CI gate.) — **fixed**.
2. **k6 load smoke is NOT green in my local single-node run** (see `PERFORMANCE_REPORT.md`). Not a code change; environment/rate-limit; recommend clean full-stack re-run. — **not fixed / reported honestly**.

Everything else re-verified green. **No backend code changed; no rewrites; no dependency proliferation; no unsupported claims.**

### Corrections to prior reports (verified)
- **Stack:** `apps/web` is **React 18 + JSX/JavaScript, no TypeScript** (prior said "React 18 TypeScript"); **npm** not **pnpm**; tokens at **`apps/web/src/styles/tokens/`** not **`packages/tokens`**; no `.ts/.tsx`.
- **Backend Python:** **`apps/api` uses Python 3.11** (venv 3.11.15; Docker `python:3.11-slim`; CI 3.11; prior said 3.12). System python3 is 3.12.16 but apps/api runs its own 3.11 venv.
- **Counts (measured this pass):** backend **880 passed**, coverage **81.30%** (req 78%), **10 warnings**, **24.52s** (prior 870/80.68%/51.52s); frontend **95 passed / 21 files** (prior 85/18); **mypy 0 / 122 files / ceiling 0**; **ruff clean**; e2e **4/4**; `check:tokens` **14/14**.
- **`feature/trustrag-refined`** was already correct in prior docs (task renamed it).

## 2. Architecture & Codebase Map

**Backend (`apps/api`, FastAPI ASGI, Python 3.11, Pydantic v2):**
- Async **MongoDB (motor)** for documents/analyses/traces/users; **Qdrant** vector store for embeddings + semantic search (tenant payload filtering); `apps/api/config/models.yaml` is the only place for model IDs; single repo-root `.env`; `config/ports.yaml` single source of truth for ports; `scripts/checks/apply_ports.py --check`.
- RAG/LLM: ONNX-first embeddings (`fastembed`, LRU cache `app/rag/embedding/cache.py`); providers `app/llm/providers/` (Ollama, llama.cpp, MLX, Gemini) with shared pooled `httpx.AsyncClient`; **LangGraph** retrieve→generate→verify→fallback (`app/rag/agent/graph/`); claims-evidence `app/services/claims_evidence.py`; async `BackgroundTasks` pipeline `app/services/pipeline.py`; concurrency semaphores.
- Local inference reality in my run: `ollama`, model `gemma3:1b`, embedding `onnx BAAI/bge-small-en-v1.5` dim 384, verification `ollama gemma3:1b`, hardware `mps`. `serve.py serve` starts Mongo+Ollama+API+Vite; **Qdrant** is separate (`docker-compose.yml`); **docker daemon was not running** here.

**Frontend (`apps/web`, React 18 JSX, Vite 6.4.3, Tailwind, TanStack Query v5, axios, react-router-dom v7, react-markdown+remark-gfm, lucide-react, clsx, date-fns):**
- `apps/web/src/styles/tokens/`; Vitest+RTL; Playwright e2e; ESLint `--max-warnings 0`; `check:tokens`; code-split lazy routes + vendor; `apps/web/public/_headers` CSP + hardening + `_redirects`; single axios `lib/api.js`; service `services/api.js`; `authStore` JWT-in-localStorage; SSE `openAnalysisStream` + single-use `stream-ticket`; **no XSS sinks; no `rehype-raw`**.

**Contracts (frontend↔backend) verified (measured):** `/api/v1/health`, `/health/detailed`, `/models/providers`, `/auth/register|login|me|logout`, `/knowledge-bases[/{id}]`, `/documents[/{id}]`, `/knowledge-bases/{id}/documents`, `/analyses[/{id}/claims|evidence|trace|detail|export|stream-ticket|stream]`, `/analyses` trim/list; Bearer; `UNAUTHORIZED` 401 envelope; FastAPI `detail`/`loc` normalized; SSE; single-use ticket; JWT never in URL. My frontend `encodeURIComponent` hardening preserves contracts. **e2e real register→login→dashboard→logout revokes (SEC-H1) passed.** No backend change required.

## 3. Independently Re-Validated Baselines (measured this pass)
```
Backend:  ruff check app → All checks passed!
          pytest -q → 880 passed, 10 warnings; coverage 81.30% (>=78); 24.52s
          mypy (scripts/checks/typecheck_ratchet.sh) → 0 errors, 122 files, ceiling 0 PASS
          uvx pip-audit (apps/api) → No known vulnerabilities found
          uvx bandit -r app → severity Low 10 / Medium 0 / High 0 (note Low)
          apply_ports.py --check → OK
Frontend: npm run lint → 0 (--max-warnings 0)
          npm test → 21 files / 95 passed
          npm run build → clean ~2.26s; chunks unchanged
          npm run check:tokens → 14 match
          npm run test:e2e → 4 passed (live stack)
          npm audit → 0 (after `npm audit fix`); `npm audit --audit-level=high` → 0
          GET /api/v1/health → 200 ~0.062s; GET / → 200 ~0.040s
```
(Apps/web had no TS typecheck; checks = ESLint + Vite. `mypy`/`ruff`/`pytest` are backend.)

## 4. Changes Made in This Final Pass
1. **`apps/web/package-lock.json`** — `npm audit fix` transitive bumps (+70/−102); **package.json unchanged**; 0 vulns; no new package. (Uncommitted working-tree change for review.)
2. **Prior committed `e7dc166`** retained: `encodeURIComponent` on dynamic ids; `isTokenExpired` malformed→expired; `EvidenceChunk` cleanup; rewritten `frontend-second-pass.md`. 
3. **`docs/engineering/{PROJECT_AUDIT,SECURITY_AUDIT,PERFORMANCE_REPORT,VALIDATION_REPORT}.md`** updated honestly (real names; corrected stale claims; measured evidence; residual risks; blockers).
4. **No** backend source change; **no** new dependency; **no** rewrite; **no** API contract change; **no** commit/push in this pass.

## 5. Architectural Health & Residual Risks
- **Maintainability:** high; modular `app/llm/providers`, `app/rag`, `app/services`; `apps/web` split components/hooks/lib/services/store/styles; `check:tokens`; conventional commits; ruff+mypy ratchet 0; 81.30%/95 coverage.
- **Not fully verified in this bounded pass (honest):** exhaustive line-by-line review of *every* file; full RAG *quality* evaluation (recall@k/nDCG/hallucination-rate on a labeled set); `apps/api/bench`/eval harnesses re-run; production load at scale; Qdrant independently reachable + docker-compose full-stack re-run; `apps/api` Bandit in CI (ran `uvx` locally; Low only); multi-tenant adversarial testing beyond unit/e2e; `npm audit fix` re-audited in `apps/web` only. See `VALIDATION_REPORT.md` §blockers.

## 6. Known stale prior claims corrected (not retained)
"React TypeScript", "pnpm", "`packages/tokens`", "Python 3.12", 870/80.68%, 85 frontend, ~245 kB single bundle, `FINAL_PROJECT_AUDIT/SECURITY_REPORT/PRODUCTION_READINESS` names, `PRODUCTION_READINESS→VALIDATION_REPORT`, "All gates green" without my k6/npm-audit findings, "CSP recommend" (now satisfied), "add rate limiting" (empirically rate-limited; verify implementation, don't claim Redis).
