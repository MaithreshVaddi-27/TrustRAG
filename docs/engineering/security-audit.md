# TrustRAG — Defensive Security Audit (Final Principal-Engineering Review)

- **Branch:** `feature/trustrag-refined`; scope entire repo; `apps/api` unchanged this pass. **No unsupported claims; no fabricated results.** Prior content treated as hypothesis.
- **Naming:** task says `docs/engineering/security-report.md`; real file is **`docs/engineering/security-audit.md`** (user chose update real). 
- **Date:** 2026-11-29.

## 1. Executive Summary
Defensive review across API auth, tenant isolation, RAG prompt-injection/grounding, LLM guardrails, DoS/concurrency, dependency supply chain, secrets, CSP, deployment. **Prior OWASP/MITRE findings are largely retained as previously verified; this pass did NOT exhaustively re-derive every backend control.** Two concrete actions in this final review:

1. **Frontend dependency vulnerabilities FIXED.** `npm audit` **8 (3 moderate, 5 high)** → **0** via `npm audit fix` (lockfile-only; package.json unchanged; no new dep). Advisories were **dev-server/tooling** (`vite@6.4.3`, `launch-editor`), **not shipped prod bundle**, BUT CI `security.yml` `npm-audit` runs `npm audit --audit-level=high` → previously **fail**. Now passes. 
2. **Frontend hardening retained/added.** `encodeURIComponent` on dynamic ids; `isTokenExpired` treats undecodable JWT as **expired** (malformed not a non-expiring session); no-`exp` decodable stays non-expiring; server remains authority; no signature verification added client-side (would be misleading); **no `rehype-raw`; no XSS sinks; safe URL; `rel="noopener noreferrer"`; CSP**. 

**Backend:** `uvx pip-audit` (apps/api) → **no known vulnerabilities**; `uvx bandit -r app` → **severity Low 10 / Medium 0 / High 0**; `mypy 0`; `ruff 0`; **880 tests pass**. Secret scanning: single repo-root `.env`, no committed `.env`/`apps/api/.env`, `apps/web/.env` untracked + not read, no secrets in code/YAML/this report, `models.yaml` clean; `apps/web/.env` `VITE_API_URL` must not be remote; `_headers` doesn't embed secrets; **no secrets printed**. CI `secret-scan`, `sast`, `npm-audit`, `pip-audit` present. 

## 2. Prior OWASP API Security Top 10 (2023) — retained, honestly qualified
The previous table (BOLA `user_id` scoping →404/403 no leak; JWT HS256+expiry+Bearer; Pydantic v2 filtering of `_id`/hashed creds; semaphores + 413 upload limits; public `/health` vs authed; SSRF allowlist `app/llm/providers/health.py` + configured web gateways; CORS allowlist `settings.cors_origins` + debug off prod; rate limiting/concurrency; `/api/v1` + OpenAPI; pooled `httpx.AsyncClient` bounded timeouts/retries) is **retained as previously documented/verified**, NOT fully re-executed here. 

**Corrections/notes from this pass:**
- **Rate limiting is NOT merely "consider adding."** k6 empirically tripped limits; `load-test/smoke.js` notes a **per-IP auth rate ceiling**; `knowledge-bases` noted intentionally not rate-limited. Whether backing store is Redis vs in-process was **not** re-read/verified; recommendation to add durable Redis token bucket **for multi-user** stands as a **residual**, not claiming absence. 
- **CSP recommendation now satisfied** (`apps/web/public/_headers`, built `dist/_headers`, `connect-src 'self'`+build-time `VITE_API_URL`, `script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, `base-uri 'self'`, immutable `/assets/*`, `style-src 'unsafe-inline'` retained; `trustrag-csp-api-origin`). 
- **`connect-src` build-time, not runtime.** Changing deployed API origin needs rebuild.

## 3. Frontend Auth / Token Handling (measured + source)
- JWT in `localStorage` (`trustrag_token`,`trustrag_user`); no httpOnly cookie; no refresh token; **server validates signature**; 10s skew; `clearSession` on 401 + logout; **logout revokes server-side `POST /auth/logout` (SEC-H1)**; e2e `register→login→dashboard→logout revokes token` **passed**. 
- `decodeJwtPayload` base64url→`atob` forgiving, no signature check, try/catch→null. **Change:** `isTokenExpired` `if (!payload) return true`. Not an auth bypass (server authority). 
- **JWT-in-localStorage + no httpOnly + no refresh = documented residual; httpOnly needs backend change (out of scope).** XSS-surface contained (no raw HTML, safe URL, CSP, no `rehype-raw`). 

## 4. AI / LLM Threat (MITRE ATLAS) — retained, honestly qualified
Direct role-override isolation + bounded formatting; **indirect prompt injection**: untrusted chunks sanitized/demarcated, instructed reference-only; **claims-evidence grounding** + similarity threshold pruning; **system-prompt confidentiality** (server-side, not echoed, trace filters metaprompts). **These are architectural mitigations; NOT a quantitative prompt-injection/ hallucination benchmark in this pass** (see `PERFORMANCE_REPORT`/`VALIDATION_REPORT` honest scope). 

## 5. Tenant Isolation & Data Governance — retained
MongoDB scoping `find_one({_id, user_id})`; Qdrant payload tenant filter `knowledge_base_id`/`tenant_id`, no cross-tenant; Pydantic response filtering. **Not exhaustively re-executed; my own frontend encodeURIComponent adds no scope change.** 

## 6. Supply Chain & Secrets & Deployment
- `uv.lock`, `package-lock.json`, Docker multi-stage `uv sync --locked`, non-root `trustrag`, no secrets in image, `npm audit`0, `pip-audit`0, Bandit Low-only, CI gates. `npm audit fix` changed **lockfile only**. **No new dependency; no dep proliferation.** 
- `apps/api` Dockerfile hardening retained (no dev tools runtime, `mem_limit`/`cpus`/`pids_limit`, json-file logging caps on compose Qdrant; recommend mirroring limits for `api` service — note `apply_ports`/compose not exhaustively re-read here). 

## 7. Residual Risks / Blockers
1. JWT-localStorage + no httpOnly + no refresh (needs backend). 
2. `style-src 'unsafe-inline'`. 
3. CSP `connect-src` build-time. 
4. `rehype-raw` must never be added. 
5. Rate limiting durability/multi-node + `knowledge-bases` not limited + my k6 trip — verify in deployed env. 
6. Bandit Low×10 (not blocking); `apps/api` SAST in CI separate. 
7. Qdrant tenancy + reachability not independently re-verified in my local run (`/health/detailed` said ok; direct `:6335` curl failed + docker daemon down). 
8. No quantitative prompt-injection / RAG-poisoning / hallucination-rate eval run in this pass. 
9. No committed-secret scanner run by me (CI has `secret-scan`); I verified no `.env` committed + no secrets in my diff/output. 
10. `npm audit fix` lockfile change uncommitted for review; re-audit `apps/web` only.

## 8. Honest scope
Measured: npm audit before/after + retest, pip-audit, bandit, mypy, ruff, pytest, e2e, CSP source+built, secret/git checks, no-XSS grep, SEC-H1 e2e, my two frontend changes. **Not** re-run exhaustively: full OWASP per-endpoint retest, BOLA fuzz, Qdrant isolation, prompt-injection suite, prod secret rotation, hardware attestation. No fabrication.
