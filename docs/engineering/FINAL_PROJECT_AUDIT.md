# TrustRAG final project audit

**2026-11-29 · `feature/trustrag-refined` · baseline `f04e1cc` plus working-tree fixes**

**Verdict: Not Ready.** The single-process development stack supports authenticated browser flows. The evidence does not show that accepted jobs survive a restart, that deletion stays consistent with indexing, or that the target release can serve grounded answers within its limits. The fixes below do not change deployment topology or model defaults.

Companion reports: [Security](SECURITY_REPORT.md) · [Performance](PERFORMANCE_REPORT.md) · [Production readiness](PRODUCTION_READINESS.md) · [Model/provider evaluation](MODEL_PROVIDER_EVALUATION.md) · [Optimization changelog](OPTIMIZATION_CHANGELOG.md)

## Scope and coverage

Git inventory covered 582 tracked files: 431 under `apps/`, 63 under `docs/`, 59 under `brand/`, 16 under `scripts/`, and 13 across workflows, configuration and root files. Review traced the integrated boundaries below, inspected changed files, and checked selected CI, deployment, support scripts and historical artifacts. This is not a line-by-line review of all 582 files. Lower-risk assets, documentation, tests and scripts were not all individually audited; third-party dependencies and deployed services were not exhaustively reviewed.

## System boundaries

| Flow | Implementation and contract |
|---|---|
| Browser → API | React/Vite SPA, Router, TanStack Query and Axios. FastAPI/Pydantic validates API inputs; browser JWT decoding is an expiry hint, not authorization. Reads may retry at the service layer; mutating requests generally make one attempt. |
| Upload → retrieval | KB ownership gates upload. Parser/chunker produces text and metadata, ONNX BGE-small produces 384-dimensional embeddings, and MongoDB and per-KB Qdrant collections hold different parts of the result. OCR images add a filesystem dependency. Upload accepted and document indexed are separate states. |
| Query → answer | LangGraph routes the request, retrieves dense/sparse candidates with rank fusion, can rerank, generates an answer, decomposes it into claims, verifies support and may recover or abstain. Local and cloud providers share the API but can differ in model availability, latency and failure semantics. |
| Analysis → browser | Creation persists an analysis and schedules in-process work. SSE reports live progress using a short-lived ticket; REST provides persisted status, trace and answer details. REST and SSE have separate failure modes. A terminal execution is not necessarily a completed answer. |
| Release | CI covers backend tests, web tests/build, a browser smoke and inexpensive API reads. Docker installs the backend from the `uv` lock; the CI test install path differs. Compose is a development topology, not an audited production environment. |

## Changes made

- **Browser session boundary.** `apps/web/src/main.jsx` now uses `SessionQueryProvider.jsx` to replace the query client and remount its consumers on an explicit session change, while leaving the router mounted. The old cache cannot serve the new session even if an old request writes back. The Axios 401 interceptor (`apps/web/src/lib/api.js`) and logout completion (`apps/web/src/services/auth.js`) guard against clearing a newer active session. Tests cover cache replacement, an old-client write, and both stale and current 401 responses. This does not cancel all in-flight calls or implement cross-tab invalidation.
- **Standalone API image healthcheck.** `apps/api/Dockerfile:86` now uses runtime `curl` and `PORT` to probe `/api/v1/health/ready`, which can return 503 for storage failures. The previous probe used builder-only `wget` and the always-200 liveness path. Compose configuration parsed; the image was not built or booted in this audit.

- **Analysis observation.** `useAnalysisStream.js` now reconciles one status read at a time, rejects stale run callbacks, and reports observation timeout as unknown rather than falsely terminal. The page still does not replace live trace with the persisted snapshot on reconnect/reconciliation and may offer a retry shortcut after timeout.
- **Provider status and scoring.** llama.cpp catalog probing now respects a configured `/v1` suffix. The v2 evaluator stops on persisted outages, separates service/admission failures from quality, and counts substring precision over served evidence correctly. It does not independently measure grounding or confirm fallback execution.
- **User-facing claims.** The zero-run dashboard no longer implies checks ran; the landing page describes a historical evidence-text metric instead of promising hallucination prevention.

No new dependency, routing/default change, global rate-limit change, or rewrite was needed. See the [file and regression ledger](OPTIMIZATION_CHANGELOG.md).

## Remaining findings, in release order

| Priority | Finding | Action and acceptance criterion |
|---|---|---|
| Blocker | **Accepted jobs and events are process-bound.** `apps/api/app/main.py`, `apps/api/app/services/pipeline.py`, `apps/api/app/services/sse.py` and `apps/api/app/api/v1/analyses.py`: dispatch and live subscriber queues are local; tickets are PID-bound. Startup marks `processing` analyses failed without an owner lease. Mongo-backed ticket consumption does not share events or make dispatch durable. | Keep a single active API process in development. Before replicated traffic, use durable job claims with lease expiry/idempotency, then verify multi-worker streaming or explicitly support terminal status via REST. Restart a worker during a job and verify that no unrelated live job is failed and no accepted job is silently lost. |
| Blocker | **Deletion and indexing can disagree.** `apps/api/app/rag/ingestion/pipeline.py:77` checks whether the document exists before work begins; deletion in `apps/api/app/services/kb_service.py:552` can still overlap later writes. MongoDB, Qdrant and OCR storage do not commit atomically. | Use a durable tombstone or generation fence plus idempotent cleanup/reconciliation. Pause indexing at each write boundary; delete or restart; verify no deleted content appears in retrieval and residual data is accounted for. |
| Blocker | **Storage readiness is not inference readiness.** `apps/api/app/api/v1/health.py` checks configured stores. Embedded Qdrant can be healthy without a network service; ONNX artifact presence does not prove tokenizer/encoder execution. Provider enumeration does not prove generation or verification. | In target staging, verify the intended storage topology and add a low-frequency synthetic upload → retrieval → verified answer check. Keep this separate from process liveness. Do not leave traffic admission green while all answerable requests fail. |
| High | **The workbench can still suggest resubmission after losing track of accepted work.** The hook now reports `OBSERVATION_TIMEOUT`, but the page's retry shortcut can submit again. The page does not consume the persisted trace snapshot from reconciliation. | In the workbench, suppress the shortcut on unknown outcomes and replace the live trace with the persisted snapshot. Verify interrupted-stream recovery in Brave and prove the page does not silently submit a second analysis. |
| High | **Documents UI does not consistently distinguish empty, failed and incomplete.** `apps/web/src/components/kb/DocumentTable.jsx`, `apps/api/app/api/v1/knowledge_bases.py`, `apps/web/src/lib/api.js`: list failure can resemble an empty list, default pagination can hide documents, and the 10-second Axios deadline can expire before upload returns. | Expose pagination and error states. For ambiguous upload outcomes refresh status rather than blindly retrying. Validate slow upload, duplicate submission, sparse OCR and multi-page lists. |
| High | **Evaluation cannot yet gate quality or rank production models.** V2 separates service failures from quality but still scores expected substrings and served evidence, not supported claims or ranked retrieval candidates. | Record independently verifiable generation/verification provenance and pre-generation candidate IDs. Reuse the gold-ID and citation scoring helpers. See [Performance](PERFORMANCE_REPORT.md#rag-evidence-and-evaluator-limitations). |
| High | **MLX inventory does not prove configured-origin reachability.** `apps/api/app/llm/providers/health.py` scans nearby loopback ports; a neighboring model can be advertised alongside a different configured origin. | Report configured-origin health separately from neighboring/cached discovery. Test matching and mismatched origin, port, and server alias without a silent routing change. |

Address durable job ownership and delete/index fencing as separate changes with restart and interleaving acceptance tests.

## Earlier reports: what still holds and what changed

- The historical `PROJECT_AUDIT.md`, `SECURITY_AUDIT.md`, `VALIDATION_REPORT.md` and second-pass reports are useful for intent and prior results. They are not evidence that today's deployment or dependencies are safe. The requested new reports keep those records distinct.
- Second-pass changes for offline token counting, context clamping, serialized recovery, evidence alignment, lockout/revocation, bounded OCR cleanup and bounded parallel claim retrieval are present in source. Some are exercised by the backend suite; their presence alone does not establish end-to-end impact. The earlier claim-retrieval timing compares mocked retrievals, not Qdrant production latency.
- Embeddings use ONNX with `AutoTokenizer` and a process-local LRU, not `fastembed` or a persistent embedding-result cache. Qdrant uses a collection per KB, not one globally shared tenant-filtered index. Protected list routes are subject to rate limiting. Compose already has CPU/memory/PID limits and log rotation for the reviewed API, web and Qdrant services.
- Temporal retrieval approximates an explicitly mentioned year with July 1 UTC; do not infer date-exact applicability from a terminal score. Verification and recovery can reduce unsupported output but do not establish entailment or citation correctness across the deployment corpus.

## Evidence ledger

- **Backend:** 889 passing tests, 10 warnings, 81.31% coverage (floor 78%); latest targeted Ruff, matrix shell syntax and mypy ratchet passed (zero errors across 122 source files). Earlier project-wide Ruff lint and `pip check` passed before the final provider/evaluator edits. Local Ruff 0.17.4 format check flagged four pre-existing files; CI's pinned 0.16.9 result was not obtained.
- **Frontend:** latest lint, 100 tests across 23 files with `--maxWorkers=2`, and production build passed. The earlier token check verified 14 values. Intermediate Playwright passed 4/4; later runs passed 3/4 and then 2/4. Failed cases stopped at registration HTTP 429 before their UI assertions. The cause of those 429s was not established.
- **Integrated local:** native API returned storage-ready using isolated MongoDB test data and in-memory Qdrant; Vite and Ollama's catalog responded. Brave reached the authenticated dashboard and collection creation in the earlier local run. A later Brave tab loaded the landing page, but the DevTools connection failed before the edited evidence-link check. Upload through indexing, a cited answer, correct abstention and interrupted-stream recovery were not verified. Docker daemon unavailable; Compose config alone passed. No target infrastructure, new capacity result, or backup/restore verified.
- **Evidence not counted:** historical advisory counts, k6 runs and per-model artifacts are explicitly labeled in the companion reports. No newer CI success, compliance status or production SLO is claimed.
