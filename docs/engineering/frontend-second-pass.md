# TrustRAG — Frontend Second-Pass Engineering Report (Independent Audit)

- **Branch:** `feature/trustrag-refined` (the branch in the repo; the prompt's `TrustRAG-refined` does not exist)
- **Scope:** `apps/web/` — components, hooks, pages, lib, services, store, styles, public assets, Vite build config
- **Backend:** No modifications. Public API contracts unchanged.
- **Method:** Source review of every audited file + independent re-run of lint, type-adjacent checks, unit tests, production builds, Lighthouse and real browser interaction through Brave DevTools MCP (CDP). Prior audit claims were treated as hypotheses, not facts.

---

## 1. Executive Summary

This pass independently audited the frontend work already present on the branch (an earlier uncommitted "frontend second pass"). **All of that pass's headline metrics were reproduced**, but **four of its claims were wrong or incomplete** and **six new defects were found**, including one **production-breaking security regression** introduced by that pass.

| Outcome | Count |
|---|---|
| Prior-pass claims independently verified | 11 of 15 |
| Prior-pass claims corrected | 4 |
| New defects found and fixed | 6 (1 critical, 3 medium, 2 low) |
| New regression tests added | 3 |

Final state:

- **Vitest:** 21 files, **95 tests, all passing** (was 20/90)
- **ESLint:** 0 errors, 0 warnings (`--max-warnings 0`)
- **`check:tokens`:** 14 chart values match the token layer
- **Vite production build:** clean, **2.05 s**, 0 errors
- **CSP (built `_headers`):** now injects the deploy-time `VITE_API_URL` origin; no localhost entries
- **Lighthouse (landing, desktop):** 100 / 100 / 100 / 100
- **Lighthouse (authenticated dashboard):** 100 / 100 / SEO 63 / 100 — SEO 63 is `robots.txt Disallow`, not `noindex` (see §3.4)
- **Console errors:** 0 across `/`, `/login`, `/register`, `/dashboard`, `/knowledge-bases`, `/playground`, `/settings`, `/evidence`, `/claims`, `/conflicts`
- **Horizontal overflow:** none at 375 px or 1440 px on landing, login, or dashboard

---

## 2. Independent Verification of the Previous Pass

Commands were re-run from `apps/web/`. Results are observed, not quoted from the prior report.

| Prior claim | Verification | Result |
|---|---|---|
| 90 unit tests pass in 20 files | `npm test` reproduced `20 passed / 90 passed` | ✅ Accurate |
| ESLint 0 warnings | `npm run lint` with `--max-warnings 0` exit 0 | ✅ Accurate |
| Vite build clean, ~1.88 s | `npm run build` exit 0, 2.44 s baseline | ✅ Accurate |
| Code splitting emits lazy route chunks | Build output shows `PlaygroundPage`, `DashboardPage`, `LandingPage`, etc. as separate chunks | ✅ Accurate |
| `FormattedAnswer` is the largest JS chunk (158.86 kB raw / 48.15 kB gzip) | Confirmed in build output | ✅ Accurate |
| URL scheme guard blocks `javascript:` / `data:` | `src/lib/url.js` parses with `new URL()` and allows only `http:`/`https:`; tests pass | ✅ Accurate |
| Engine polling deduplicated between Navbar and EngineTelemetry | `usePlaygroundEngine` centralises the `['model-providers']` query; React Query dedupes by key | ✅ Accurate |
| Copy timers cleaned up in five components | All five refs present with `useEffect` cleanup | ✅ Accurate |
| `ResultsPanel` has full ARIA tab keyboard nav | `ArrowLeft/Right`, `Home`, `End` + roving `tabIndex` present | ✅ Accurate |
| CSP added to `public/_headers` | Header present in source and in built output | ✅ Accurate |
| "Unmount-safety fixed across five components and two hooks" | `useBackendHealth` and `useAnalysisStream` guarded, **but `useKnowledgeBaseSelection` was missed** | ❌ Incomplete — fixed here (§3.5) |
| "CSP localhost entries are a low production note; override in Pages dashboard" | **Not a note — it would break all production API calls.** `VITE_API_URL=https://trustrag-api.onrender.com` is cross-origin; `connect-src 'self'` blocks it | ❌ Wrong — fixed here (§3.1) |
| "SEO 63 on `/login` is intentional — Lighthouse flags `noindex`" | There is no `noindex` anywhere in the repo. The cause is `public/robots.txt` `Disallow: /login` (and `/dashboard` after auth redirect) | ❌ Wrong mechanism — corrected here (§3.4) |
| "Frontend is React 18 with TypeScript" (older `PROJECT_AUDIT.md`) | Frontend is React 18 with **JSX/JavaScript**, no `.ts/.tsx` files | ❌ Wrong — noted here (§3.4) |
| "No dead timers" / "No XSS vectors" (older audits) | Both were already corrected by the prior frontend pass | ✅ Superseded accurately |

---

## 3. New Findings and Fixes

### 3.1 CSP blocked every production API request (Security / Integration — **Critical**)

**Finding.** The prior pass added this to `public/_headers`:

```
connect-src 'self' http://localhost:* http://127.0.0.1:*;
```

`apps/web/public/_headers` is a **Cloudflare Pages** header file, not a Vite dev-server feature — so the localhost entries never helped development and **were shipped to production**. Production builds inject `VITE_API_URL=https://trustrag-api.onrender.com` (`docs/deployment/DEPLOYMENT_GUIDE.md` §Option A), which is a **different origin** from `https://trustrag.pages.dev`. Under the added CSP, the browser blocks every `/api/v1/*` call. The app would render but be permanently "API offline".

**Fix.**
- `public/_headers` now declares only `connect-src 'self'`.
- `vite.config.js` gained a build-only plugin `trustrag-csp-api-origin`. It reads `VITE_API_URL` (or `VITE_API_BASE_URL`) with Vite's `loadEnv`, parses the origin, and rewrites `connect-src` in the emitted `dist/_headers` at `closeBundle`. Invalid URLs are ignored rather than weakening the policy.

**Verified in two builds:**

```
no VITE_API_URL → connect-src 'self';
VITE_API_URL=https://trustrag-api.onrender.com
                → connect-src 'self' https://trustrag-api.onrender.com;
```

Local development is unaffected: the Vite dev proxy serves `/api` same-origin and does not emit `_headers` as response headers.

---

### 3.2 ConfirmDialog stole focus on every parent re-render (Accessibility / Correctness — Medium)

**Finding.** The prior pass keyed the focus/keyboard effect on `[open, onCancel]`, but **all four call sites pass an inline arrow** (`onCancel={() => setPendingDelete(null)}`). Any parent re-render while the dialog was open re-ran the effect: cleanup restored focus to the previously focused element, then the new effect re-focused Cancel. A keyboard user who had tabbed to the destructive "Delete" button was silently sent back to Cancel. The component also declared `aria-modal="true"` without a focus trap, so Tab could escape to the page behind it.

**Fix (`src/components/kb/ConfirmDialog.jsx`).**
- `onCancelRef` holds the latest callback; both effects now depend on `open` alone.
- Focus restore only fires on close/unmount and only if the trigger is still in the document.
- Added a Tab/Shift+Tab focus trap over the dialog's focusable controls.
- Added `aria-describedby` linking the dialog to its message.

**Verification.**
- New regression test initially failed (expected Delete, got Cancel), then passed after the fix.
- Real-browser QA on `/knowledge-bases`: opened the delete dialog, confirmed focus starts on Cancel, focused Delete, dispatched Tab → focus wrapped to Cancel; Escape closed the dialog and restored focus to the "Delete collection QA SecondPass KB" trigger. Snapshot showed the accessible description wired correctly. Zero console errors.

---

### 3.3 Duplicate `document.title` authority (Design consistency — Low)

**Finding.** `App.jsx` `TitleSync` sets the title from `PATH_TITLES`; `LandingPage.jsx` independently set it in its own effect. Browser check showed the LandingPage value winning — two sources of truth, with the central registry silently wrong for `/`.

**Fix.** Removed the `LandingPage` effect and set `PATH_TITLES['/']` to the value users actually saw. Browser re-check confirms the title is unchanged for users and now comes from one place.

---

### 3.4 Corrections to audit documentation (Process — Low)

- **SEO 63 mechanism:** No `noindex` exists in the repo. `apps/web/public/robots.txt` explicitly `Disallow`s `/login`, `/register` and all authenticated routes. Lighthouse's `is-crawlable` failure is the robots directive, not a meta tag. The decision to keep auth routes out of indexes is reasonable; the prior explanation was not.
- **Stack:** No TypeScript in `apps/web`; `PROJECT_AUDIT.md` §2.2 is wrong. Corrected in this report.
- **Prior pass coverage:** Its "unmount-safety across five components and two hooks" omitted `useKnowledgeBaseSelection` (§3.5).

---

### 3.5 `useKnowledgeBaseSelection`: missed unmount-safety + unused parameter (Correctness / Modularity — Medium)

**Finding.** This hook did manual `useState`/`useEffect` data fetching (unlike the rest of the app's React Query usage) with no mounted guard: a slow `kbService.list()` that resolved after the Playground unmounted called four state setters on a dead tree — exactly the bug class the prior pass claimed to have eliminated. It also accepted an `initialKbId` argument that no caller ever passed.

**Fix.** Added `mountedRef`, guarded all four setters, set/cleared the flag in the effect, and removed the unused parameter. Added `src/hooks/useKnowledgeBaseSelection.test.js` with three tests: successful load + auto-select, error state, and resolution after unmount.

---

### 3.6 Playground "Reset" did not cancel an in-flight run (Broken interaction — Medium)

**Finding.** `handleReset` cleared the visible analysis/query but never called the stream hook's `cleanup()`. A run still in flight kept streaming trace events and, on completion, repopulated the UI the user had just cleared.

**Fix.** `handleReset` now calls `cleanup()`, resets `finalizedRef`, and lists `cleanup` in its `useCallback` dependencies.

---

### 3.7 New bare timer introduced by the prior pass (Correctness — Low)

**Finding.** The prior pass's `handleExportDossier` changed `URL.revokeObjectURL(url)` to a bare `window.setTimeout(..., 1000)` with no cleanup — the same pattern it had just removed elsewhere.

**Fix.** `ResultsPanel` now stores the timer in `revokeTimerRef`, clears any previous timer before scheduling, and clears it on unmount.

---

## 4. Browser QA (Brave DevTools MCP — real CDP session)

Environment: stack started with `python3 scripts/serve.py serve --detach` (Mongo, Ollama, FastAPI, Vite all UP; `/api/v1/health` 200). Browser connected over CDP to a real Brave instance; no screenshots or results were fabricated.

| Route | Console errors | Auth guard | 375 px overflow | 1440 px overflow |
|---|---|---|---|---|
| `/` landing | 0 | n/a | none | none |
| `/login` | 0 | n/a | none | none |
| `/register` | 0 | n/a | — | none |
| `/dashboard` | 0 | redirects → `/login` when anonymous | none | none |
| `/knowledge-bases` | 0 | authenticated OK | — | none |
| `/playground` | 0 | authenticated OK | — | none |
| `/settings` | 0 | authenticated OK | — | none |
| `/evidence`, `/claims`, `/conflicts` | 0 | authenticated OK | — | none |

**Interaction QA performed:**
- Registered a new account through the real form; invalid `.local` email produced an inline, readable `role="alert"` (422 message normalized by the Axios interceptor). Correct `example.com` email registered and redirected to `/dashboard`.
- Verified the a11y tree of `/login`: labelled required Email/Password, "Show password", "Sign in", "Create one", correct landmarks.
- Created a collection ("QA SecondPass KB") through the UI and exercised `ConfirmDialog` open → Tab trap → Escape → focus restore as described in §3.2.
- Confirmed `document.title` on landing and on `/login` after the title fix.

**Lighthouse (navigation, desktop, Brave DevTools MCP):**

| Route | Accessibility | Best Practices | SEO | Agentic Browsing |
|---|---|---|---|---|
| `/` (landing) | 100 | 100 | 100 | 100 |
| authenticated `/dashboard` (`/login` redirect) | 100 | 100 | 63\* | 100 |

\* `is-crawlable` fails because `public/robots.txt` disallows authenticated routes. See §3.4.

Screenshots captured to the OpenCode temp dir: `trustrag-landing-mobile.png`, `trustrag-login-mobile.png`, `trustrag-dashboard-mobile.png`.

---

## 5. Performance and Build Results

```
Test Files  21 passed (21)
     Tests  95 passed (95)
  Duration  5.60s

Vite 6.4.3 — ✓ built in 2.05s
lint: exit 0   check:tokens: exit 0   build: exit 0
```

Largest JS chunks (unchanged by this pass): `FormattedAnswer` 158.86 kB raw / 48.15 kB gzip (`react-markdown` + `remark-gfm`, code-split), `react-vendor` 180.78 kB / 59.55 kB gzip. CSS 102.25 kB / 16.64 kB gzip. No new large dependencies; all declared npm dependencies are imported by at least one source file.

Network behaviour on the dev server: the app uses a single Axios client with a 10 s timeout and a shared React Query cache; the `['model-providers']` registry is observed by three shell components plus the playground but issues one deduplicated request per staleness window.

---

## 6. Unresolved Risks / Open Items

1. **`robots.txt` disallows `/login` and `/register`.** Acceptable, but it is the actual cause of the Lighthouse SEO 63 — not `noindex`. If those pages should be indexable, remove those two `Disallow` lines.
2. **`FormattedAnswer` bundle size** — 158.86 kB raw. Acceptable because the route is code-split; no action unless cold-load is user-reported.
3. **`rehype-raw` must never be added** to `FormattedAnswer`; it would re-open the model-generated markdown XSS surface. Backend HTML stripping is the second control.
4. **`style-src 'unsafe-inline'`** remains in the CSP. Tailwind and React inline styles require it; no user-controlled `style=` attributes exist.
5. **CSP `connect-src` is build-time, not runtime.** Changing the deployed API origin requires a rebuild. Documented here; acceptable for Cloudflare Pages Git integration.
6. **Three `['model-providers']` observers** (AppLayout, Navbar, EngineTelemetry) plus a faster 8 s poll in PlaygroundPage. Correct by React Query semantics, but the shell still holds a query it does not strictly need. Left unchanged to avoid altering engine telemetry behaviour.
7. **JWT stored in localStorage** (`authStore`). Standard for this MVP; combined with the now-guarded markdown/evidence URLs the XSS surface is contained, but an httpOnly-cookie session would be stronger. Requires backend change — out of scope.
8. **`useAnalysisStream` still awaits abandoned promises** in `withDeadline` (the loser is not cancelled). Bounded by `DETAIL_WAIT_MS`; no leak observed.
9. **No isolated unit test for `usePlaygroundEngine`** — carried over from the prior report; still open.

---

## 7. Summary of Changes

### This pass (11 files)

| File | Change |
|---|---|
| `apps/web/public/_headers` | `connect-src 'self'` only — removed production-invalid localhost entries |
| `apps/web/vite.config.js` | Build-time CSP API-origin injection via `loadEnv` + `closeBundle` plugin |
| `apps/web/src/components/kb/ConfirmDialog.jsx` | Stable callback ref, `open`-only effects, focus trap, `aria-describedby` |
| `apps/web/src/components/kb/ConfirmDialog.test.jsx` | Focus-stability + Tab-trap regression tests |
| `apps/web/src/App.jsx` | `PATH_TITLES['/']` is now the single landing title source |
| `apps/web/src/pages/LandingPage.jsx` | Removed duplicate `document.title` effect and unused `useEffect` import |
| `apps/web/src/hooks/useKnowledgeBaseSelection.js` | Mounted guard; removed unused `initialKbId` |
| `apps/web/src/hooks/useKnowledgeBaseSelection.test.js` | New: load, error, post-unmount tests |
| `apps/web/src/pages/PlaygroundPage.jsx` | `handleReset` cancels the in-flight stream/poll |
| `apps/web/src/components/results/ResultsPanel.jsx` | `revokeObjectURL` timer stored and cleaned up |

### Prior pass retained (unchanged, independently verified)

`src/lib/url.js`, `src/hooks/usePlaygroundEngine.js`, `src/lib/claimState.js` adoption, unmount guards in `useBackendHealth`/`useAnalysisStream`, timer cleanup in `AnswerTab`/`ClaimInspector`/`EvidenceViewer`/`DocumentPage`/`SettingsPage`, ARIA tab keyboard nav in `ResultsPanel`, delete-error alerts in `CollectionLedger`/`DocumentTable`, route-keyed `ErrorBoundary`, O(1) evidence-rank map, safe-href guards in `EvidenceChunk`/`FormattedAnswer`, `rel="noopener noreferrer"` lint promotion.

---

## 8. Continuation Pass (post-`c62643d`)

A further sweep of the query layer, settings panels, auth forms and layout shell found four more issues. All were fixed and re-verified.

### 8.1 Double retry multiplied failing requests (Network / Reliability — Medium)

`main.jsx` set React Query `retry: 2` while **every** service method already wraps its request in `withRetryAndResponse` (`lib/apiResponse.js`, `maxAttempts: 3` by default). A single transient failure therefore produced up to **9 HTTP requests**, and non-retryable 4xx responses were re-requested three times. Fixed by setting global `retry: 0` — the API layer already classifies errors and owns retries. All 21 test files pass after the change (their QueryClients already used `retry: false`).

### 8.2 Silent heap-compaction failure + false "0 MB" reading (UX / Design consistency — Low)

`SettingsPage.handleTrimMemory` swallowed failures to `console.error`, so clicking "Compact heap" on a backend error gave no feedback. It now tracks `trimError` and renders a dismissible `role="alert"` in `HardwarePanel`. The same panel also rendered `hardware?.process_rss_mb || 0` as "0 MB" before the registry answered, contradicting its own "Detecting…" convention; it now shows "Detecting…" until data arrives.

### 8.3 Shared password-visibility toggle (Broken interaction — Low)

`RegisterPage` used one `showPw` state for both the password and confirmation fields, so revealing one revealed both. Split into `showPw` / `showConfirmPw` with distinct accessible labels. Browser QA confirmed the first toggle reveals only the password (`text`/`password`) and the second reveals only the confirmation.

### 8.4 Closed mobile drawer remained keyboard-focusable (Accessibility — Low)

`MobileDrawer` is translated off-screen rather than unmounted; `aria-hidden` alone does not remove its links from the tab order. Added `inert` while closed. Browser QA at 375 px confirmed `drawer.inert === true` and that focusing a closed-drawer link leaves `document.activeElement` unchanged. No React warnings.

### 8.5 Continuation verification

- `npm test`: 21 files / **95 tests** passing; `npm run lint`: exit 0.
- Brave DevTools MCP: register-page toggle behaviour and mobile-drawer `inert` verified in a real session; 0 console errors.

---

*Report updated 2026-11-28 by the independent frontend second-pass audit on `feature/trustrag-refined`.*
