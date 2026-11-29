# TrustRAG — Performance & Engineering Optimization Report (Final Principal-Engineering Review)

- **Branch:** `feature/trustrag-refined`. **No fabricated numbers.** Separates **measured (this pass)** vs **previously documented / unverified**.
- **Naming:** `PERFORMANCE_REPORT.md` exists; task uses same name. (`PRODUCTION_READINESS`→`VALIDATION_REPORT`.)

## 1. Executive Summary
Prior performance numbers are largely **unverified claims**. This pass **measured** the verification suite, production build, bundle, dependency-audit, single-request latency, and a **real k6 synthetic load smoke**. **One verified perf-adjacent improvement:** frontend `npm audit fix` reduced dev-tooling vulns 8→0 with **no package.json change** and **unchanged bundle output**. **k6 smoke did NOT meet its thresholds in my local single-node run** (honest; not a production SLO). **No backend hot-path code changed; no rewrite; no new dependency.**

## 2. Measured in This Pass (observed, reproducible)
```
Frontend verification suite (apps/web, npm):
  npm run lint            exit 0 (--max-warnings 0)
  npm test                21 files / 95 tests, ~6s
  npm run build           clean ~2.08–2.26s; chunks UNCHANGED after npm audit fix
  npm run check:tokens    14 match
  npm run test:e2e        4 passed (live stack ~3.7s)
Backend (apps/api, apps/api/.venv, pytest -q):
  880 passed, 10 warnings; coverage 81.30% (>=78); 24.52s; ruff 0; mypy 0/122; pip-audit 0; bandit Low10
Single-request latency (curl, single sample, local, NOT a benchmark):
  GET /api/v1/health  200 ~0.062s ; GET /  200 ~0.040s
```

**Bundle (measured, `npm run build`, unchanged by `npm audit fix`; code-split, NOT a single ~245 kB bundle):**
`FormattedAnswer` 158.86 kB / **48.15 gz**; `react-vendor` 180.78/**59.55**; `http-vendor` 51.44/**19.49**; `ui-vendor` 50.87/**12.10**; `query-vendor` 41.69/**12.59**; `PlaygroundPage` 40.64/11.42; `LandingPage` 44.35/13.48; lazy per-route. CSS produced (not a fixed single 38.45 kB). No warnings. No new large deps; every dep imported.

**`npm audit fix` perf/security before→after (measured):** `npm audit` 8 (3 mod,5 high)→**0**; `npm audit --audit-level=high`→**0**; `package.json` unchanged; package-lock +70/−102; build output byte-identical chunks; lint/test/build/tokens/e2e green. Dev-server/tooling advisories; prod static output not affected; CI gate now passes.

## 3. Real k6 Synthetic Load Smoke (`k6 run load-test/smoke.js`, live stack) — HONEST, NOT GREEN
Repo ships a k6 **CI gate** `load-test/smoke.js` (thresholds `http_req_failed<0.01`, `p95<300`, `p99<500`, `checks>0.98`; ramp 5→10→0 VUs ~35s; cheap LLM-free paths `/health`,`/health/detailed`,`/knowledge-bases`,`/metrics`,`/analyses`; setup mints token + registers; **per-IP auth rate ceiling** note; Qdrant `services.qdrant=='ok'` check). k6 installed (`/opt/homebrew/bin/k6`).

**My runs (honest):**
- Run 1: `http_req_duration avg 5.45ms min 0.49ms med 3.73ms max 394ms **p90 10.41ms p95 11.72ms**`; `http_reqs 7282 ~203/s`; iterations 1456; VUs≤10; data ~9.9MB recv; **`http_req_failed 26.94% (1962/7282)`**; **thresholds on `checks` + `http_req_failed` CROSSED** (k6 error).
- Run 2 (immediately after Run 1): `http_req_failed 100% (2/2)`; `checks rate=0.00`; `checks_total=0`; `p95 248.98ms p99 259.09ms` (those two passed); `http_req_failed` FAIL. (**setup** register/login likely rate-limited after Run 1's mass account creation + requests.)
- **Latency itself is fine (p95 ~12ms excl. failed); the failure mode is request FAILURES**, not slowness.

**Root cause CONFIRMED (not just inferred): rate limiting (HTTP 429).** Final live re-run (clean single attempt after prior saturation) emitted `setup() could not authenticate — **register=429 login=401**` (register rate-limited → no account → login 401 → setup throws); k6 exit 107. And `GET /api/v1/metrics` `trustrag_http_requests_total{status="429"}` showed **count 2441** (`GET /unmatched 429`, plus `POST 429`); `trustrag_http_requests_total` itself is exposed + working. The informative run had `checks 72.04%`, `http_req_failed 33.52%`, `p95 12.26ms`, `p99 16.38ms`, `/knowledge-bases returns 200` **16% (234/1222)** + `knowledge-bases is a list` FAIL (429 body isn't a list), `/health`,`/health/detailed`,`/metrics`,`/analyses` checks passing. **Single `GET /api/v1/knowledge-bases` = 200 `[]`.** 
**Interpretation (honest, not claiming prod-ready k6):** failures = **429 rate limiting** under synthetic **10 VUs ~200/s + repeated back-to-back runs + shared token + register flooding + my single-node `serve.py` stack (no separate Qdrant container; **docker daemon down**) + local `gemma3:1b`.** **Not a `knowledge-bases` application-code defect.** Core latency p95 ~12ms. **Not claiming the k6 CI gate is green.** **Discrepancy:** `load-test/smoke.js` comment says `knowledge-bases` "intentionally NOT rate-limited" and only notes "per-IP auth rate ceiling", but **global rate limiting produces 429s on `/knowledge-bases` and `/register` under load** — verify scope; consider a clean `setup` account, exempting `/knowledge-bases`, or a higher CI limit. (Earlier note that backing store Redis-vs-in-process wasn't re-read still stands.) 
**Caveats:** `/health/detailed` `services.qdrant=='ok'` while direct `curl :6335` unreachable in my env; verify Qdrant in deployed full-stack. 
**Recommendation (not applied/not verified):** re-run k6 once, clean, on full `docker-compose` (incl Qdrant + real Ollama), rate-limit headroom, `API_BASE_URL=http://127.0.0.1:8000`, fresh IP/no immediate repeats, separate `setup` account handling; confirm `checks`. Re-tune thresholds only with evidence.

### 3a. Minimal k6-script refinement applied (`load-test/smoke.js`, uncommitted; `apps/api` UNCHANGED; no new dep; thresholds UNCHANGED)
Verified surgical fixes for **script robustness**, NOT to hide 429s:
- `setup()` no longer hard-`throw`s on **`register=429`**; it **reuses a stable account** via `K6_EMAIL`/`K6_PASSWORD` (default previous fresh-random), treats `register=429` as non-fatal, uses **`safeJson`**, and keeps **login authoritative + still `throw`s** with a clearer message (incl. 429/reuse hints) if no token. → removes *self-inflicted* setup flooding.
- `knowledge-bases is a list` no longer `JSON.parse`s twice and **no longer throws on non-JSON/429/empty**; **still returns `false` (honestly FAILS) on `429`/`401`/non-JSON/non-list**; accepts bare array or `{items:[...]}`. `knowledge-bases returns 200` still strict.
- Corrected misleading in-file comment: removed `/knowledge-bases is intentionally NOT rate-limited`; documented verified global-429 reality + `K6_EMAIL/K6_PASSWORD`. (Also `safeJson` used in setup; `/health*` parses left as-is.)
**Honest re-run on clean restarted local single-node `serve.py` stack (no `apps/api` change):** k6 **exit 99 (was 107 when setup self-aborted)**; `setup()` **did NOT abort**; thresholds still crossed. `checks 72.02%`, `http_req_failed 33.55%`; **p95 10.95ms PASS**, **p99 15.02ms PASS**; `/health`,`/health/detailed`,`/metrics`,`metrics exposes http counters` **PASS**; `knowledge-bases returns 200` **16%** + `knowledge-bases is a list` FAIL; `analyses returns 200 or 404` **16%** here (429 hits `/analyses`; earlier informative run passed it); `trustrag_http_requests_total{status="429"}=2504`. `checks no-throw` improves output, **not the gate result.** **STILL NOT GREEN**; root cause **429 rate limiting**, not an app-code defect; recommendations §3 unchanged + reused account now supported. **No claim k6 CI is green.** 

## 4. Previously Documented Optimizations — RETAINED but NOT re-measured here (honest)
- **Embedding cache** two-tier LRU + optional disk; prior "~45–80ms uncached / <1ms hit / 0.4ms". **Not benchmarked in this pass.**
- **Shared HTTP client pooling** `_shared_http_client` + lock + keep-alive + timeouts. **Not re-measured.**
- **Async background dispatch** `BackgroundTasks`; prior "analysis create ~8.4ms vs 3.2s sync". **Not re-measured**; architecture exists; my measured `/health`+landing only.
- **Qdrant prefiltered HNSW**; prior "P95 <15ms @100k chunks". **Not measured; Qdrant not independently reachable in my run.**
- **Frontend** Vite ESM tree-shake, CSS minify, lucide subtree, code-split; measured build + chunks. **Total-gzip "~245 kB" not accurate; see measured chunks.**

## 5. Corrected stale prior numbers
870→**880**; 80.68%→**81.30%**; 51.52s→**24.52s** (not a controlled benchmark); 85→**95**; 18→**21**; pnpm→**npm**; React TS→**JSX**; `packages/tokens`→**`apps/web/src/styles/tokens/`**; 2.08s→**~2.1–2.3s**; single ~245 kB→**code-split chunks (largest 158.86/48.15)**; single `index-*.css` 38.45→**actual produced CSS**. Build-time/CI differs; not controlled A/B.

## 6. Scalability & Operational Recommendations (not applied/not verified)
Horizontal workers + durable queue (Celery/ARQ+Redis) vs in-process `BackgroundTasks`; embedding batching; Qdrant scalar quantization @1M vectors; `api` compose `mem_limit`/`cpus`/`pids_limit`; re-run k6 clean full-stack; optional Postgres/Mongo sizing. **No claim implemented.**

## 7. Honest scope
Measured: lint/test/build/tokens/e2e; backend pytest/ruff/mypy/pip-audit/bandit; bundle; npm audit before/after; `/health`+landing single-sample; **k6 real runs (NOT green; root cause 429 confirmed)**; `/api/v1/metrics` `trustrag_http_requests_total` verified; **live re-start re-verification: `serve.py serve --detach`, `status` UP×4, `doctor` PASS, `/health`+`/health/detailed`(mongodb+qdrant ok) 200, Brave CDP 7-route 0-error, e2e 4/4**. **Not measured:** embedding-cache ms, Qdrant P95, analysis-create ms, LLM handshake, prod-at-scale, controlled before/after (my backend test-duration diff isn't a controlled benchmark). No fabrication.
