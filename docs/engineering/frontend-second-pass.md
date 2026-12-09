# TrustRAG — Frontend Second-Pass Engineering Report (Independent Audit)

- **Branch:** `feature/trustrag-refined` (the branch in the repo; the prompt's `TrustRAG-refined` does **not** exist)
- **Scope:** `apps/web/` only (the prompt says `app/web`; the repo uses `apps/web`). No changes to `apps/api/`; no backend changes.
- **Public API contracts:** unchanged. The only additions are `encodeURIComponent` on already-string path parameters, which is a no-op for the `ObjectId`/UUID-style ids this API emits (verified: `encodeURIComponent("507f1f77bcf86cd799439011") === "507f1f77bcf86cd799439011"`) and only prevents `/`, `?`, `#`, whitespace, etc. in a malformed id from breaking the request path.
- **Method:** Source review of every audited file + independent re-run of lint, unit tests, production build, token-drift check, Playwright e2e, and real browser interaction through **Brave DevTools MCP (CDP)** against a live stack. Prior audit claims were treated as **hypotheses, not facts**.
- **Stack reality (corrects older docs / task wording):** `apps/web` is **React 18 + JSX/JavaScript, no TypeScript** (no `.ts/.tsx`); **npm**, not pnpm; **`apps/web/src/styles/tokens/`**, not `packages/tokens`; **Vite 6.4.3**; TanStack Query v5; axios; react-router-dom v7; react-markdown + remark-gfm. `PROJECT_AUDIT.md` §2.2 and `VALIDATION_REPORT.md` numbers (`pnpm`, React TS, old bundle sizes, other test counts) do **not** match measurements. Task doc names → repo names: `FINAL_PROJECT_AUDIT.md`→`PROJECT_AUDIT.md`, `SECURITY_REPORT.md`→`SECURITY_AUDIT.md`, `PRODUCTION_READINESS.md`→`VALIDATION_REPORT.md`, `PERFORMANCE_REPORT.md`→`PERFORMANCE_REPORT.md`, `apps/web` not `app/web`.
- **No TypeScript typecheck exists** in `apps/web` (no `typescript`/`tsc`); "type checks" = ESLint (`--max-warnings 0`) + Vite build.

---

## 1. Executive Summary

This independent audit re-verified the frontend work already on the branch. An earlier committed version of this same report plus commits `c62643d`, `1cf35d1`, `d881f0a`, `7119883`, `49c0731` are the baseline; **its claims were re-checked, not trusted**. Two further minimal, verified fixes were applied in the final continuation pass described in §3.4, and one self-introduced experiment was **reverted** (§3.5).

**Final state (all re-run from `apps/web/`, this session):**

- **Vitest:** 21 files, **95 tests, all passing** (Vitest 5.0.0)
- **ESLint:** exit 0, `--max-warnings 0`, no disables
- **`npm run check:tokens`:** 14 chart values match the token layer
- **Vite production build:** clean, **~2.05–2.08 s**, 0 errors; chunk sizes unchanged
- **Playwright e2e (`npm run test:e2e`):** **4/4 passed** against the live stack
- **Console errors / warnings:** 0 in real Brave QA on `/playground`, `/knowledge-bases`, `/evidence`, `/claims`, `/conflicts`, `/dashboard`, `/settings` (and previously `/`, `/login`, `/register`, `/traces`, 404)
- **Failed XHR/fetch:** 0 on the re-tested routes
- **CSP:** `connect-src 'self'` + build-time `VITE_API_URL` origin injection; `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, `object-src 'none'`, `frame-ancestors 'none'`, `base-uri 'self'`, `style-src 'unsafe-inline'`, immutable `/assets/*`; SPA `_redirects` fallback intact
- **No XSS sinks:** no `dangerouslySetInnerHTML` / `innerHTML` / `document.write` / `eval(`; `react-markdown` **without** `rehype-raw`; `lib/url.js isSafeHttpUrl` blocks `javascript:`/`data:`/`vbscript:`/protocol-relative; `rel="noopener noreferrer"`; model-generated headings demoted
- **Bundle:** code-split per route + vendor chunks; largest `FormattedAnswer` 158.86 kB raw / 48.15 kB gzip; `react-vendor` 180.78/59.55; no new large deps; every declared dep is imported
- **a11y:** ARIA tab keyboard nav, ConfirmDialog focus trap + restore, `inert` closed MobileDrawer, MobileDrawer keyboard, landmarks/labels, `aria-live`, `role="alert"`, correct titles; SEO 63 on auth routes is `robots.txt Disallow`, **not** `noindex`

---

## 2. Independent Verification of Prior Claims

Commands re-run from `apps/web/`. Results observed, not quoted from prior reports.

| Prior claim | Re-verification | Result |
|---|---|---|
| 95 tests / 21 files pass | `npm test` → `21 passed (21)`, `95 passed (95)` | ✅ |
| ESLint 0 warnings | `npm run lint` `--max-warnings 0` exit 0 | ✅ |
| Vite build clean ~2s | `npm run build` exit 0, ~2.05–2.08 s, chunks unchanged | ✅ |
| `check:tokens` 14 match | `npm run check:tokens` → `14 chart values match` | ✅ |
| Code splitting emits lazy route chunks | Build output shows `PlaygroundPage`, `DashboardPage`, `LandingPage`, … separate | ✅ |
| `FormattedAnswer` largest chunk 158.86/48.15 | Confirmed | ✅ |
| `lib/url.js` blocks `javascript:`/`data:`, http(s)-only, no protocol-relative | Source + tests; no XSS sinks in repo | ✅ |
| No `rehype-raw`; no `dangerouslySetInnerHTML`/`innerHTML`/`eval` | grep clean; `rehype-raw` must never be added | ✅ |
| CSP in `public/_headers`, built `dist/_headers`, `connect-src 'self'`, no localhost in prod, `VITE_API_URL` origin injected at build | Source + built output; `trustrag-csp-api-origin` `closeBundle` plugin | ✅ |
| Unmount-safety guards (`mounted`, `AbortController`, `cancelledRef`/`finalizedRef` + `cleanup` in `finally`) | `useBackendHealth`, `useAnalysisStream`, `useKnowledgeBaseSelection`, `cleanup()` on unmount/reset; add/remove listener counts balanced; observers disconnected | ✅ |
| Copy/`revokeObjectURL` timers cleaned up | refs + `useEffect` cleanup (`AnswerTab`, `ClaimInspector`, `EvidenceViewer`, `DocumentPage`, `SettingsPage`, `ResultsPanel.revokeTimerRef`, `EvidenceChunk`, `ConfirmDialog`) | ✅ |
| `ResultsPanel` full ARIA tab keyboard nav | `ArrowLeft/Right`, `Home`, `End`, roving `tabIndex`, `aria-controls`/`aria-labelledby`, panels `tabIndex=0` | ✅ |
| ConfirmDialog a11y (focus trap, restore, `aria-describedby`, stable `onCancelRef`, `open`-only effects) | Source + regression test + real-browser QA | ✅ |
| MobileDrawer `inert` when closed, keyboard, focus restore | Source + real-browser QA (375 px) | ✅ |
| `useKnowledgeBaseSelection` mounted guard, no unused `initialKbId`, 3 tests | Source + `useKnowledgeBaseSelection.test.js` | ✅ |
| `handleReset` cancels in-flight stream; `finalizedRef` reset in `startAnalysis` | Source (`cleanup()` + `finalizedRef=false` + `cancelledRef=false`) | ✅ |
| No double retry: React Query `retry:0` + `withRetryAndResponse` owns retries; mutations `maxAttempts:1`; retryable 408/429/5xx; backoff+jitter; `evidenceUnavailable` distinguishes empty vs failed | Source `main.jsx`, `lib/apiResponse.js`, `services/api.js`; tests | ✅ |
| `['model-providers']` shared key dedup; 30s stale; known extra observers; Playground 8s poll | `usePlaygroundEngine`, AppLayout/Navbar/EngineTelemetry/PlaygroundPage | ✅ (noted open, not changed) |
| `withDeadline` abandons loser (not cancelled); bounded `DETAIL_WAIT_MS`; no leak observed | Source | ✅ (noted open) |
| `useAnalysisStream` passes `onEvent` as `onTraceUpdate`, appending `traceList` while `loading`; `analysis.trace` authoritative when not loading | Source `fetchFinalAnalysis` + `PlaygroundPage.currentTraceEvents` + `compactTraceEvents`; no `useAnalysisStream` test | ⚠️ Noted, **not concluded a bug** |
| Single Axios client, 10s timeout, `withCredentials` not needed, Bearer injection, FormData strip, 401→`clearSession`, error normalization, single-use `stream-ticket`, JWT never in URL | `lib/api.js`, `services/*`, `openAnalysisStream`, `lib/apiResponse.js` | ✅ |
| `PATH_TITLES` single title source; `PATH_TITLES['/']`; `React.StrictMode`; route-keyed `ErrorBoundary`+`RouteBoundary`; `RequireAuth`/`RedirectIfAuth`; lazy routes | `main.jsx`, `App.jsx`, `ErrorBoundary`, `lib/url.js`; browser titles verified | ✅ |
| JWT in `localStorage` (`trustrag_token`,`trustrag_user`), no httpOnly cookie, no refresh token, server validates signature, 10s skew, `clearSession` on 401/logout, logout revokes server-side (SEC-H1) | `authStore`, `services/auth`, e2e `register→login→dashboard→logout revokes token`, `_headers` | ✅; **malformed-token hardening added** §3.4 |
| `key={index}` only on static/skeleton or append-only ordered lists; `key={i}` not used for reorderable lists; no `key={index}` regressions found | grep + source; append-only `ExecutionTrace`, `RecoveryTimeline`, skeletons, `SimulationSandbox` keyed by `id` | ✅ |
| `React.memo` on hot pure leaf components; `useMemo`/`useCallback` used; no speculative memoization of trivial renders | `Verdict`, `EvidenceRecord`, `FormattedAnswer`-consumers, `ExecutionTrace` `useMemo(compactTraceEvents)`, `ReliabilityChart`, `ResultsPanel` maps, `NAV_ITEMS` hoisted, `EVENT_META`/`TERMINAL_EVENTS`/`PATH_TITLES` module-level | ✅ (not changed) |
| `clsx` used; no `classnames` dup; `react-markdown`+`remark-gfm` split `FormattedAnswer`; `lucide-react`; `@tanstack/react-query`; `axios`; `react-router-dom`; `date-fns` | `package.json`, imports; `clsx` still needed in `EvidenceChunk` | ✅ |
| No verified dead tracked assets; `trustrag-icon.svg`, `icons/*`, `manifest`, `robots.txt`, `_redirects`, `_headers`, `llms.txt`, `.well-known/ard.json`; `dist` gitignored; no tracked `.DS_Store`; `assets/brand/` source-of-truth; no `packages/tokens` | `git ls-files apps/web/public`, `git check-ignore`, grep references | ✅; **untracked** `apps/web/.env`, `apps/web/.DS_Store`, `apps/web/.mypy_cache`, caches present, **not** deleted; `apps/web/.env` **not** read; `VITE_API_URL` must not be a remote origin; repo root `.env` only; **no secrets in this report** |

**Earlier inaccuracies already corrected by the committed baseline (kept):** CSP localhost-in-prod would break prod API calls (Critical); SEO-63 = `robots.txt` `Disallow`, not `noindex`; "React TypeScript" wrong; `PROJECT_AUDIT`/`SECURITY_AUDIT`/`PERFORMANCE_REPORT`/`VALIDATION_REPORT` partly stale; `useKnowledgeBaseSelection` missed unmount-safety; reset-cancel; revoke timer; shared password toggle; double retry; silent trim + `0 MB`; unused `initialKbId`; bare timer. None of these required re-discovery; all remain fixed.

---

## 3. Findings & Fixes

### 3.1 Baseline (committed on branch; independently re-verified, unchanged)
`ConfirmDialog`, `ResultsPanel`, `FormattedAnswer`, `EvidenceChunk`, `MobileDrawer`, `AppLayout`, `PlaygroundPage`, `RegisterPage`, `LoginPage`, `HardwarePanel`, `useAnalysisStream`, `useBackendHealth`, `usePlaygroundEngine`, `useModelSelection`, `useKnowledgeBaseSelection`, `lib/api`, `services/*`, `lib/apiResponse`, `authStore`, `lib/url`, `lib/claimState`, `lib/clipboard`, `lib/passwordRules`, `AsyncState`, `ErrorBoundary`, `EmptyState`, `PageHeader`, `chartTheme`, `modelLabels`, CSP `_headers`, `vite.config`. Specifics in the prior committed report §3–§8 and §2 above. **Not restated here to avoid fabricating re-verification.**

### 3.2 `onTraceUpdate` threading in `useAnalysisStream` — flagged, NOT concluded a bug
The `onTraceUpdate` arg receives `onEvent`, which appends; `fetchFinalAnalysis` calls `onTraceUpdate?.(traceList)` only in the **pending** branch (appending a `traceList` array; `compactTraceEvents` doesn't flatten nested arrays) while `loading`, but `PlaygroundPage.currentTraceEvents = loading ? traceEvents : (analysis?.trace || traceEvents)` and `analysis.trace` (backend trace, falling back to `traceEventsRef`) is authoritative once finished. There is **no `useAnalysisStream` test**. Per "minimal verified fixes," **no change retained**.

### 3.3 `onTraceUpdate` removal attempted then **REVERTED**
A self-introduced change removed `onTraceUpdate` param/calls. Without a test and full trace verification, and because it could suppress live trace updates in SSE-fallback mode, it was **reverted** (`git checkout -- src/hooks/useAnalysisStream.js`). Working tree restored.

### 3.4 Final continuation pass — two minimal verified fixes + one safe cleanup (uncommitted working-tree changes)

**(a) Security/robustness: `encodeURIComponent` on dynamic URL path segments.** Previously raw interpolation of `id`/`kbId`/`docId`/`analysisId`. Impact was low (own-token; ids are server-generated `ObjectId`/UUID) but it hardens against `/`, `?`, `#`, whitespace, `..`, or any id containing reserved chars breaking the path or being mis-routed. **No backend change; no API contract change; no-op for real ids.**
- `apps/web/src/services/api.js` — `knowledge-bases/${id}` get/delete; `documents/${docId}` get/delete; `knowledge-bases/${kbId}/documents` upload/list; `analyses/${id}` get/`claims`/`evidence`/`trace`/`detail`.
- `apps/web/src/lib/api.js` — `analyses/${analysisId}/stream-ticket` POST and `analyses/${analysisId}/stream` URL (ticket already `encodeURIComponent`'d; JWT never in URL).
- `apps/web/src/components/results/ResultsPanel.jsx` — `analyses/${analysis.id}/export?format=jsonld`.
- Static `trim-memory`, `/api/v1/health`, `/api/v1/models/providers`, `/api/v1/auth/*` unchanged. `kbService`/`analysisService` mutation no-retry policy unchanged. **95/95 tests pass; lint clean; build clean; real-browser 0 console errors / 0 failed requests.**

**(b) Correctness/security hardening: `authStore.isTokenExpired`.** Previously `decodeJwtPayload(token)` returns `null` on any malformed/non-JWT/missing-segment/`JSON.parse` failure, and `if (!payload?.exp) return false` then treated such garbage as a **non-expiring valid session**, letting `isAuthenticated` render an authenticated shell. **Not an auth bypass** (server validates signature → 401 → `clearSession`; comment acknowledged), but it contradicts "auto-clear expired token." Change: `if (!payload) return true`; a **decodable** token with no `exp` claim remains non-expiring; `exp - 10s` skew retained; `atob` base64url-forgiving decoding retained; no signature verification added (would be misleading; server is authority); JWT-in-localStorage/no-httpOnly-cookie/no-refresh remains a documented open item requiring backend change. **95/95 tests; lint clean; real browser authenticated flow still works.**

**(c) Safe cleanup: `EvidenceChunk`.** Collapsed `isWeb ? X : X` (identical branches) → `X`. No behavior change; `isWeb` still used for badges; `clsx` still required. **95/95; lint clean.**

### 3.5 Explicitly NOT done (no verified defect / out of scope)
- `useAnalysisStream` `withDeadline` loser not cancelled (bounded, no leak) — left.
- `['model-providers']` extra observers + 8s/30s polling — left (documented).
- JWT-in-localStorage + no httpOnly cookie + no refresh — left (needs backend).
- `style-src 'unsafe-inline'` — left (Tailwind/React inline; no user `style=`).
- `robots.txt` `Disallow /login`,`/register` — left (intentional; documented).
- `FormattedAnswer` 158.86 kB route-split chunk — left; `rehype-raw` **not** added.
- No `usePlaygroundEngine` test — left (noted).
- No speculative dep removal; no tracked dead-asset deletion; untracked `.env`/`.DS_Store`/`.mypy_cache`/caches left intact; no committed artifacts added.
- `apps/api` untouched; no backend change (no verified integration issue requiring it).
- No `app/web`, no `TrustRAG-refined`, no TypeScript, no pnpm, no `packages/tokens` created.

---

## 4. Browser QA (Brave DevTools MCP — real CDP session)

Environment: `python3 scripts/serve.py doctor` PASS (ports, root `.env`, backend venv, npm, frontend deps, dev proxy, ONNX, mongod, ollama; ollama/backend/frontend DOWN before start); `python3 scripts/serve.py serve --detach` → Mongo, Ollama, FastAPI, Vite UP; `/api/v1/health` **200** `{"status":"ok","app":"TRUSTRAG","version":"0.1.0"}`; `http://127.0.0.1:5173/` **200**. Real Brave instance over CDP, isolated context; **no screenshots/results fabricated**. (`apps/web/.env` not read; no `VITE_API_URL` remote; repo root `.env` untouched; no secrets printed.) Real authenticated flows used a throwaway account; **no secrets recorded**.

**Route sweep (this continuation, re-verified after edits):**

| Route | Console errors/warnings | Notes |
|---|---|---|
| `/playground` | 0 | title `Playground — TRUSTRAG`, authed |
| `/knowledge-bases` | 0 | title `Knowledge Bases — TRUSTRAG`, authed; **0 failed XHR/fetch** |
| `/evidence` | 0 | `Evidence Vault — TRUSTRAG`, authed |
| `/claims` | 0 | `Claim Inspector — TRUSTRAG`, authed |
| `/conflicts` | 0 | `Source & Claim Conflicts — TRUSTRAG`, authed |
| `/dashboard` | 0 | `Dashboard — TRUSTRAG`, `API online`, authed; lazy `Loading module…` then content |
| `/settings` | 0 | `Settings — TRUSTRAG`, authed |

**Prior verified in this session's committed baseline (not re-run exhaustively here):** `/`, `/login`, `/register`, `/traces/:id`, 404, `/documents/:id`; anonymous `/dashboard`→`/login`; register→UI login→dashboard→logout; ConfirmDialog focus-trap+restore; MobileDrawer `inert` at 375 px; a11y tree; **no horizontal overflow at 375 px / 1440 px**; **Lighthouse** landing 100/100/100/100; authed dashboard 100/100/**SEO 63 (`robots.txt` Disallow, not `noindex`)**/100. Screenshots previously saved to OpenCode temp dir.

**e2e (this continuation):** `npm run test:e2e` → **4 passed** (auth redirect; design single-focal public; `register → UI login → dashboard → logout revokes token (SEC-H1)`; single-focal authed).

---

## 5. Performance & Build (measured, this session)

```
Test Files  21 passed (21)
     Tests  95 passed (95)                 Vitest 5.0.0
lint exit 0 (--max-warnings 0)             check:tokens exit 0 (14 match)
build exit 0 ~2.05-2.08s                   e2e 4 passed
```

Vite 6.4.3; lazy routes; vendor split (`react-vendor`, `http-vendor`, `ui-vendor`, `query-vendor`, `FormattedAnswer`); largest JS `FormattedAnswer` 158.86 kB / 48.15 kB gzip; `react-vendor` 180.78/59.55; `http-vendor` 51.44/19.49; `ui-vendor` 50.87/12.10; `query-vendor` 41.69/12.59. No new large dependencies; no new `React.memo`; no speculative restructure. Single Axios client 10 s timeout; shared React Query cache `staleTime` 2 min, `retry:0`, `refetchOnWindowFocus:false`, mutations `retry:0`; `['model-providers']` one deduped request/window. `addEventListener`=`removeEventListener`; `ResizeObserver`/`IntersectionObserver` disconnected; timers cleared; `EventSource` closed; AbortControllers aborted; object URLs revoked; no leaks observed. `__dirname` works in ESM `vite.config.js`; `_headers` emitted; SPA `_redirects` `/* /index.html 200`. `dist` gitignored.

---

## 6. Unresolved Risks / Open Items (honest)

1. **`robots.txt` `Disallow /login`,`/register`,`/dashboard`,…** → Lighthouse SEO 63. Reasonable; documented. Not `noindex`.
2. **`FormattedAnswer` 158.86 kB route-split** chunk. Fine unless cold-load reported.
3. **`rehype-raw` must never be added**; no raw-HTML; backend HTML stripping is second control. XSS surface contained.
4. **`style-src 'unsafe-inline'`** retained. No user-controlled `style=`.
5. **CSP `connect-src` is build-time, not runtime.** Changing deployed API origin requires rebuild. `VITE_API_URL` injected at `closeBundle`. (apps/web/.env untracked; root `.env` only.)
6. **`['model-providers']`** 3 shell observers + Playground 8 s + 30 s stale. Correct by React Query; left.
7. **JWT in `localStorage`**, no httpOnly cookie, no refresh token. Now `isTokenExpired` treats malformed as expired; still server is authority; **httpOnly needs backend change — out of scope**. `rehype-raw`-class risk mitigated. Logout revokes server-side (SEC-H1).
8. **`useAnalysisStream` `withDeadline` loser not cancelled**; bounded `DETAIL_WAIT_MS`; no leak. `onTraceUpdate` semantics noted §3.2, not concluded bug; no `useAnalysisStream` test.
9. **No `usePlaygroundEngine` test.** Not added (not a verified defect).
10. **No `apps/web` TypeScript / `tsc`;** checks = ESLint + Vite. No TS added.
11. **Prior audit docs partly stale** (`PROJECT_AUDIT` backend + React-TS + pnpm + `packages/tokens` + wrong numbers; `SECURITY_AUDIT` CSP recs now satisfied; `PERFORMANCE_REPORT`/`VALIDATION_REPORT` old numbers/size/pnpm; `CLEANUP_REPORT` backend). This report supersedes for `apps/web`.
12. **Untracked `apps/web/.env`, `apps/web/.DS_Store`, `apps/web/.mypy_cache`, `.ruff_cache`, `.mypy_cache`, `apps/api/.mypy_cache`** present; **not** verified dead; **not** deleted; `apps/web/.env` **not** read; no secrets in report. No backend edits.
13. **No commit/push made** by this audit; changes are uncommitted working-tree edits for review. (Earlier commits on branch remain.)

---

## 7. Summary of Changes

### This audit's working-tree changes (5 files; uncommitted)
| File | Change |
|---|---|
| `apps/web/src/services/api.js` | `encodeURIComponent` on `id`/`kbId`/`docId` (kb/doc get/delete/upload/list) + `id` (analyses get/claims/evidence/trace/detail) |
| `apps/web/src/lib/api.js` | `encodeURIComponent(analysisId)` on `stream-ticket` + `stream`; ticket already encoded; JWT never in URL |
| `apps/web/src/components/results/ResultsPanel.jsx` | `encodeURIComponent(analysis.id)` on `export?format=jsonld` |
| `apps/web/src/store/authStore.js` | `isTokenExpired`: malformed/undecodable payload → `true`; decodable no-`exp` → non-expiring; `exp-10s` kept |
| `apps/web/src/components/workbench/EvidenceChunk.jsx` | collapsed identical `isWeb` ternary; no behavior change |

**Reverted:** `apps/web/src/hooks/useAnalysisStream.js` experiment (§3.3). **Unchanged:** everything else; no `apps/api`; no contracts; no deps added/removed; no `rehype-raw`; no tracked artifacts; no commits.

### Baseline already committed on branch (independently re-verified, retained)
CSP `connect-src 'self'` + `trustrag-csp-api-origin`; `_headers` hardening; `_redirects`; `PATH_TITLES` single source; ConfirmDialog a11y; `useKnowledgeBaseSelection` guard; `handleReset` cancel; `revokeObjectURL` timer; `ResultsPanel` ARIA tabs; `useAnalysisStream` cleanup/finalize + `withDeadline` + `evidenceUnavailable`; `useBackendHealth` abort; React Query `retry:0` + `withRetryAndResponse` + mutation no-retry; `usePlaygroundEngine` `['model-providers']`; `isSafeHttpUrl`; safe markdown; `rel="noopener noreferrer"`; `clsx`; `key` usage; `React.memo`; unmount-safety; timer cleanup; e2e + 95 tests; no-XSS; no dead tracked assets. Full detail in prior committed §2–§8.

---

## 8. Discrepancies Noted (task wording vs. reality)
- `TrustRAG-refined` → **`feature/trustrag-refined`**; `app/web` → **`apps/web`**; `apps/web` is **JSX not TypeScript**; **npm not pnpm**; **`apps/web/src/styles/tokens/`** not `packages/tokens`.
- `FINAL_PROJECT_AUDIT.md`→`PROJECT_AUDIT.md`; `SECURITY_REPORT.md`→`SECURITY_AUDIT.md`; `PRODUCTION_READINESS.md`→`VALIDATION_REPORT.md`; `PERFORMANCE_REPORT.md`→`PERFORMANCE_REPORT.md`; `backend-second-pass.md` exists; output `docs/engineering/frontend-second-pass.md`.
- Baseline reproduced: **95/95** (21 files, was 20/90 in older prior text); lint 0; build ~2s; `check:tokens` 14; largest chunk `FormattedAnswer` 158.86/48.15. Older `PROJECT_AUDIT`/`VALIDATION_REPORT`/`SECURITY_AUDIT` numbers/framework/package-manager claims do **not** match.
- **Backend `apps/api` read-only; no backend change** (no verified frontend-driven integration defect requiring it).

## 9. Honest Scope of Verification
- **Ran (this session/continuation):** `npm run lint`, `npm test` (95/95, 21), `npm run build`, `npm run check:tokens`, `npm run test:e2e` (4/4), `python3 scripts/serve.py doctor`, `serve --detach`, `/api/v1/health` 200, real **Brave DevTools MCP** CDP sweep + console + network + auth + e2e, `encodeURIComponent` no-op proof, source re-grep, `git diff`/`git status`, `git checkout` revert. Prior committed Lighthouse/screenshots/browser results recorded in §4 baseline.
- **Not run / not verified (honest):** full **Lighthouse re-run** in this continuation (cited from committed verified baseline); **`performance_start_trace`**/heap profiling; **a real LLM analysis run** through `useAnalysisStream` end-to-end (Ollama `gemma3:1b` connected; `useAnalysisStream` has no test; `onTraceUpdate` not concluded a bug); production `VITE_API_URL` CSP build re-run in this window (verified in baseline); `apps/api` tests (untouched); no committed bundle-size diff tooling; no axe-core automated full a11y (manual + Lighthouse baseline only); `apps/web/.env` not read; no secrets surfaced; no commit/push.
- **Nothing fabricated.** Every count/result above was actually executed and observed. Unverified items are labeled as such.

---

*Report rewritten 2026-11-29 (independent frontend second-pass + final continuation audit) on `feature/trustrag-refined`. Prior verified content preserved; corrections and new verified fixes marked; honest scope in §9.*
