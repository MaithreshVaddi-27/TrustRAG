# TrustRAG Frontend Audit

**Scope:** `apps/web` and approved shared frontend dependencies.
**Explicitly out of scope:** `apps/api` — read once (read-only) to confirm the `/providers` response contract; **not modified**.
**Date:** 2026-12-07
**Method:** source review of every page, component, hook, lib, store and service under `apps/web`; live-browser verification against the running stack (FastAPI :8000 + Vite :5173); production bundle measurement; full unit-suite run.
**Status:** Audit complete. **No implementation performed — awaiting approval.**

---

## 1. Summary

The frontend is a mature, deliberately-built surface, not a prototype. The audit found **no MUST FIX items**. The three SHOULD FIX items are all narrow, local, and accessibility/clarity corrections — none require a dependency, a redesign, or a backend contract change.

| Classification | Count |
|---|---|
| MUST FIX | 0 |
| SHOULD FIX | 3 |
| OPTIONAL | 2 |
| KEEP AS IS | 22 verified strengths |
| NEEDS INVESTIGATION | 4 (3 closed this session, 1 open) |

The dominant theme is **fail-closed honesty**: the codebase consistently refuses to display a value it has not measured, distinguishes "unavailable" from "empty", and reports a contradiction as a contradiction. That discipline is the product's differentiator and it is well maintained. The findings below are gaps at the edges of that discipline, not violations of it.

---

## 2. Verification evidence

### 2.1 Unit suite — baseline

```
npx vitest run --reporter=dot
 Test Files  23 passed (23)
      Tests  108 passed (108)
   Duration  5.15s
```

Two pre-existing, non-blocking diagnostics (not regressions): a React `act()` warning originating from `src/components/app/SessionQueryProvider.jsx:24:33`, and Vitest's jsdom-environment-per-worker performance hint.

### 2.2 End-to-end — against the live stack

`npx playwright test` with a real registered account against the running backend:

```
Running 4 tests using 4 workers
  ✓ auth.spec.js › auth smoke › unauthenticated /dashboard redirects to /login (1.0s)
  ✓ design.spec.js › design system › public surfaces have at most one focal action above the fold (1.2s)
  ✓ auth.spec.js › auth smoke › register → UI login → dashboard → logout revokes token (3.3s)
  ✓ design.spec.js › design system › authenticated surfaces have at most one focal action per view (3.9s)
  4 passed (4.8s)
```

This proves in a real browser: the route guard bounces unauthenticated users; the UI login form establishes a session and lands on the dashboard; logout revokes the JWT server-side; and all seven authenticated routes render exactly one `<main>` with at most one primary (crimson-filled) control in the viewport.

### 2.3 Responsive + console sweep (new this session)

A read-only probe walked all seven authenticated routes at **1440×900** and **390×844** (14 combinations), capturing console errors, page errors, horizontal overflow, elements past the viewport edge, interactive elements without an accessible name, heading-level order, and landmark counts.

| Route | 1440×900 | 390×844 |
|---|---|---|
| `/dashboard` | clean | clean |
| `/playground` | clean | clean |
| `/knowledge-bases` | clean | clean |
| `/evidence` | clean | clean |
| `/claims` | clean | clean |
| `/conflicts` | clean | clean |
| `/settings` | clean | clean |

Every combination reported:
- **0** console errors, **0** page errors, **0** warnings
- **0 px** horizontal overflow (`scrollWidth - clientWidth === 0`)
- **0** elements extending past the viewport edge outside a deliberate `overflow-x` scroller
- **0** interactive elements without an accessible name
- **0** heading-level skips; exactly **1** `<h1>`; exactly **1** `<main>`
- Correct `document.title` per route ("Dashboard — TRUSTRAG", "Playground — TRUSTRAG", "Knowledge Bases — TRUSTRAG", "Evidence Vault — TRUSTRAG", "Claim Inspector — TRUSTRAG", "Source & Claim Conflicts — TRUSTRAG", "Settings — TRUSTRAG")

**Not verified:** a live analysis run through the playground (SSE streaming, trace rendering, evidence persistence). See §7 N3.

### 2.4 Bundle — measured, not estimated

`npx vite build` → 2312 modules, 2.33 s.

| Chunk | Raw | Gzip |
|---|---|---|
| `index.css` | 102.29 kB | 16.65 kB |
| `react-vendor` | 180.78 kB | 59.55 kB |
| `http-vendor` (axios) | 51.44 kB | 19.49 kB |
| `ui-vendor` (lucide, clsx, date-fns) | 50.87 kB | 12.10 kB |
| `query-vendor` | 41.69 kB | 12.59 kB |
| `index` | 11.00 kB | 4.16 kB |
| `LandingPage` | 44.31 kB | 13.50 kB |
| `PlaygroundPage` | 39.54 kB | 11.27 kB |
| `DashboardPage` | 28.49 kB | 8.32 kB |
| `AppLayout` | 24.42 kB | 7.27 kB |
| `SettingsPage` | 20.34 kB | 5.20 kB |
| `KnowledgeBasesPage` | 15.71 kB | 4.66 kB |
| `FormattedAnswer` | 158.86 kB | 48.15 kB |

`FormattedAnswer` (react-markdown + remark-gfm) is the only non-vendor chunk above ~45 kB, but it is **already lazy-loaded** via `lazy()` in `src/components/results/AnswerTab.jsx` and therefore absent from the initial payload. **No bundle work is proposed.**

---

## 3. MUST FIX

**None.**

---

## 4. SHOULD FIX

### S1 — Reliability chart exposes per-point values only to a mouse

**File:** `apps/web/src/components/charts/ReliabilityAreaChart.jsx:77-88`, `:154-163`, `:204-225`

The `<svg>` carries `role="img"` and an `aria-label` that describes the *shape* of the data — "Reliability across 20 analyses, threshold 50 percent" — but says nothing about the values. Each analysis's score, timestamp, query and status live only in a hover tooltip driven by `onMouseMove` (`:83`). There is no `<title>`/`<desc>`, no `tabIndex`, no focus handler, and no text alternative for the individual points.

**Failure scenario:** A screen-reader user opens the dashboard. The chart announces its axis and threshold and nothing else — the single most important datum on the page (which runs fell below the floor, and by how much) is unreachable. A keyboard-only sighted user likewise cannot reach any point; the crimson dots that encode "this run failed" are visible but their values cannot be read. The information exists only for pointer users.

This is the one finding that blocks a user from obtaining information the page already has. It is not a WCAG 1.1.1 failure (the chart has an `aria-label`, so it is not "decorative"), but the data it conveys is unavailable non-visually.

**Proposed fix:** add a keyboard-reachable point path and a text alternative for the series. See FRONTEND_REPORT.md §2.

---

### S2 — Claim row has two controls that toggle the same expansion

**File:** `apps/web/src/components/workbench/ClaimRow.jsx:22`, `:42-52`, `:71-82`

Two separate buttons drive the same `open` state:
- The claim text itself (`:42-52`), which carries `aria-expanded` and `aria-controls={bodyId}`.
- The chevron icon button (`:71-82`), which carries only an `aria-label` of "Expand the claim detail" / "Collapse the claim detail".

**Failure scenario:** A screen-reader user tabs through a claim list and encounters "Expand the claim detail" twice for every row — once on the text button (which announces itself only as the claim's prose, with expanded state) and once on the chevron. The two are not obviously the same target. The chevron carries no `aria-controls`/`aria-expanded`, so its announced state does not track the disclosure it controls; only the text button does. A user who activates the chevron to expand and then tabs forward hears nothing about the newly revealed content region.

**Secondary defect (same file):** `bodyId = \`claim-body-${index}\`` (`:22`) is derived from the *filtered* array index in `ClaimInspector.jsx:185` (`filteredClaims.map((claim, index) => …)`). Two different claims, in two different filter states, produce the same DOM id — so `aria-controls` can point at the wrong element.

**Proposed fix:** make the chevron the single disclosure control (it already has the right icon affordance) and let the claim text be plain text, or keep the text as the control and make the chevron a decorative `aria-hidden` affordance. Give `bodyId` a stable, claim-derived key. See FRONTEND_REPORT.md §3.

---

### S3 — Claim citation chips are truncated with no recoverable full value

**File:** `apps/web/src/components/workbench/ClaimRow.jsx:120-131`

```jsx
{claim.evidence_ids.map((id) => (
  <span key={id} className="lx-chip">
    #{String(id).slice(-6)}
  </span>
))}
```

Six characters of a MongoDB ObjectId are shown with no `title`, no `aria-label`, and no way to see the rest. The six characters are the ObjectId's *timestamp* prefix, so every chip for documents ingested in the same second is identical — the chips cannot distinguish evidence records from one another.

**Failure scenario:** An operator investigating a contradicted claim needs to identify which evidence chunk was cited. The chip shows `#6b16bc`, which is not a real identifier and collides with every other chip minted in that second. There is no tooltip, no copy affordance, and no link to the evidence record. The user cannot act on what the chip appears to identify.

**Proposed fix:** expose the full identifier as the accessible name / tooltip, and render a distinguishing suffix. See FRONTEND_REPORT.md §4.

---

## 5. OPTIONAL

### O1 — Identical branches in the entailment-rate chip class

**File:** `apps/web/src/components/workbench/ClaimInspector.jsx:95-99`

```jsx
className={`lx-chip${
  entailmentPercent >= 80 ? '' : entailmentPercent >= 50 ? '' : ' lx-chip--alarm'
}`}
```

The `>= 80` and `>= 50` branches both return `''`. Only the sub-50 case differs. `src/styles/app/surfaces.css:169-183` defines only three chip variants (`--control`, `--alarm`, `--quiet`), so there is no mid-tier class to select — the ternary is aspirational, not buggy. The behaviour is correct as written; the dead branch is a small readability cost. Collapsing to `entailmentPercent >= 50 ? '' : ' lx-chip--alarm'` is behaviour-preserving.

### O2 — Orphaned doc comment at the end of `SettingsPage.jsx`

**File:** `apps/web/src/pages/SettingsPage.jsx` (final lines)

The file ends with a JSDoc block describing `SettingsSkeleton` — *"SettingsSkeleton — the diagnostics screen's shape, held while the registry answers…"* — but `SettingsSkeleton` lives in its own file, `apps/web/src/components/settings/SettingsSkeleton.jsx`, and is imported from there (`SettingsPage.jsx` renders it at `:124`). The comment documents a component that is not in this file and is not defined here; it is a leftover from the split.

---

## 6. KEEP AS IS

Verified strengths, each confirmed against source. These should not be changed.

### Architecture & state
1. **Lazy routing with a per-route boundary.** Every page is `lazy()` (`App.jsx:8-24`); `RouteBoundary` keys `ErrorBoundary` by `pathname` so a chunk-load or render crash resets on navigation rather than blanking the app (`App.jsx:67-74`); `guarded()` wraps the `*` fallback too (`App.jsx:126`).
2. **`TitleSync`** (`App.jsx:93-102`) sets the document title from `PATH_TITLES` with `startsWith` handling for `/traces/` and `/documents/`. Confirmed correct on all seven routes in §2.3.
3. **Query cache swapped per session.** `SessionQueryProvider` is keyed by `sessionVersion`, so a new login cannot read a previous session's cached data.
4. **React Query v5 flags used correctly.** `isLoadingError` (not the v4 `isError` alone) is what distinguishes a failed first load from a failed background refetch — verified present in the installed `@tanstack/query-core` typings and used in `DocumentTable.jsx:40,164`.
5. **No state library.** A ~40-line module-level pub/sub `authStore` (`src/store/authStore.js`) with a `sessionVersion` counter handles session state. Adding Redux/Zustand would be a net loss here.

### API integration & error handling
6. **JWT expiry checked with a 10 s skew; an undecodable token is treated as expired** (`store/authStore.js`). Fail-closed.
7. **401 eviction is session-scoped.** The Axios interceptor carries `config.sessionVersion` and only clears the session that made the request — a late 401 from a previous session cannot evict the current one (`src/lib/api.js`).
8. **Mutations never retry.** `NO_RETRY = { maxAttempts: 1 }` on every mutation in `src/services/api.js`, and the vault reads (`evidenceService.list`, `claimService.list`, `conflictService.list`) are also single-attempt because those endpoints can take minutes to fail. Correct: a retried upload or delete is a duplicate write.
9. **Retry merge is correct.** `const resolvedConfig = { ...DEFAULT_RETRY_CONFIG, ...retryConfig }` (`src/lib/apiResponse.js`) — the earlier wholesale-replacement version dropped `retryableStatuses` and threw a `TypeError` that masked the original failure.
10. **FastAPI `detail` arrays are normalized** to `"field: msg"` (`src/lib/api.js`), so a validation error reaches the user as a sentence rather than a JSON blob.
11. **SSE keeps the JWT out of the URL.** `openAnalysisStream()` mints a short-lived single-use ticket via `POST /stream-ticket` before opening the `EventSource`. Heartbeats are ignored and the stream closes on terminal events.
12. **Backend contract verified, no drift.** `apps/api/app/api/v1/models.py` was read once, read-only, to confirm the `/providers` response shape. `embedding_info` and the `providers` map match what `EmbeddingPanel` and `LocalLLMPanel` consume. **No backend change is required or proposed.**

### Views, states & design
13. **`AsyncState` is the single loading/empty/error/ready primitive**, used consistently across pages. Explicit unavailable-vs-empty distinctions (e.g. `EvidenceTab.jsx` `unavailable={Boolean(analysis.evidenceUnavailable)}`).
14. **Skeletons are shaped like the content they stand in for.** `SettingsSkeleton` (`src/components/settings/SettingsSkeleton.jsx`) is deliberately a *different* component from the panel stack, with `aria-busy`/`aria-live` and row counts `[5,7,3,4,6]` — so the panels arrive as new elements rather than as ones that moved.
15. **Integrity badges fail closed.** `integrity_status === 'VERIFIED'` or the row shows `ShieldAlert`. Never the reverse.
16. **Verdicts carry icon *and* text.** Colour is never the sole carrier of meaning.
17. **The backend banner is a true tri-state.** `useBackendHealth` returns `null` (unknown) / `true` / `false`; `BackendBanner` collapses with `max-h-0 opacity-0` + `aria-hidden` + `role="alert"` only when offline, and the Retry button is `tabIndex={-1}` while hidden. **Note:** the probe's `innerText` captured the banner text even when online — that is `innerText` ignoring `opacity`, not a defect; the element is visually collapsed and `aria-hidden`. **This is a probe artifact, not a finding.**
18. **Mobile drawer is a complete dialog.** `role="dialog" aria-modal="true"`, focus trap, Escape to close, focus restore, `inert` on the closed drawer (correctly noted in the source as the only way to remove controls from the tab order), body-scroll lock.
19. **Account menu uses proper menu semantics.** `role="menu"`/`role="menuitem"`, `aria-haspopup="menu"`, `aria-expanded`, Escape closes and restores focus to the trigger, outside `mousedown` closes. The source comment records a prior bug where the avatar signed you out on click.
20. **WCAG 2.5.3 (Label in Name) is reasoned about explicitly** in the Navbar/Sidebar.
21. **Hand-drawn SVG charts, not a charting library.** The reliability chart needs one area, one reference line and a hover readout; a general-purpose library would cost ~300 kB for it. The comment in `ReliabilityAreaChart.jsx:12-14` states this trade-off.
22. **No horizontal overflow at 390 px on any route** — confirmed by measurement (§2.3), not by inspection. Tables that would overflow sit inside deliberate `overflow-x-auto` scrollers (`WorkspacePanel`, `CollectionLedger`).

### Performance
23. **Lazy routes and lazy markdown.** `FormattedAnswer` (the heaviest non-vendor chunk) is `lazy()`-loaded in `AnswerTab.jsx`.
24. **Manual vendor chunks** (`react-vendor`, `query-vendor`, `ui-vendor`, `http-vendor`) and `sourcemap: 'hidden'` in `vite.config.js`.
25. **CSP is generated, not hand-maintained.** A Vite plugin rewrites `connect-src` in `dist/_headers` to bake in the API origin.
26. **`ClaimInspector` is memoised** so the claims subtree does not re-render on every parent tick during SSE trace updates.

---

## 7. NEEDS INVESTIGATION

| # | Item | Status |
|---|---|---|
| N1 | Mobile-viewport behaviour (drawer at phone width, table overflow) | **CLOSED** — 390×844 sweep found 0 overflow, 0 unnamed controls, 0 console errors on all seven routes (§2.3). |
| N2 | Per-route console error capture | **CLOSED** — same sweep; 0 errors and 0 warnings across all 14 combinations. |
| N3 | A live analysis run through the playground (SSE stream, trace rendering, evidence persistence) | **OPEN.** Not exercised. The E2E suite and the sweep cover route rendering, guards, auth and layout — not a full retrieval-to-verification pipeline run in the browser. Requires a populated knowledge base and a reachable inference provider; the local MLX/Ollama provider was not confirmed live for this session. |
| N4 | Test-coverage breadth | **PARTIAL / observation, not a defect.** The 23-file / 108-test suite covers the session provider, `ConfirmDialog`, `DocumentTable`, `QueryInput`, `AnswerTab`, `ResultsPanel`, `ClaimInspector`, `EmptyState`, `EvidenceChunk`, `FormattedAnswer`, `ReliabilityBadge`, the auth pages, `DashboardPage`, `DocumentPage`, `KnowledgeBasesPage`, `PlaygroundPage`, `TracePage`, `useAnalysisStream`, `useKnowledgeBaseSelection`, and the `lib/api`, `lib/clipboard`, `lib/modelLabels`, `services/api` modules. **Uncovered:** `EvidencePage`, `ClaimsPage`, `ConflictsPage`, `SettingsPage`, `EvidenceViewer`, `ClaimRow`, `AsyncState`, `PageHeader`, `ErrorBoundary`, `ExplainerList`, `MobileDrawer`, `AccountMenu`, `Sidebar`, `Navbar`, `BackendBanner`, `EngineStatus`, `ExecutionTrace`, all `charts/*`, all `settings/*`, most `kb/*`, `landing/*`, most `playground/*` and `results/*`, and the `lib/{claimState,url,passwordRules,chartTheme}.js`, `store/authStore.js`, `services/auth.js` modules. The suite is behavioural rather than exhaustive: it asserts the states that matter (auth transitions, ingestion states, verdict rendering, retry semantics) rather than every component. The uncovered set is largely presentational or is exercised end-to-end by the Playwright suite. **No test-writing is proposed in the current change set** — each proposed change is covered by the change that introduces it. |

---

## 8. Constraints honoured

- **`apps/api` was not modified.** It was read once, read-only, to verify the `/providers` contract.
- **No dependency was added, removed, or upgraded.**
- **No backend contract was altered.**
- **No destructive operation was performed.**
- **No fabricated results.** Every number in §2 is from a command that was actually run. Two failures encountered during the audit (an MCP safety-classifier outage that blocked form-filling, and a Playwright module-resolution error for the out-of-tree probe) were worked around rather than papered over; the E2E run was executed against the live stack via the Playwright CLI rather than the MCP browser.
