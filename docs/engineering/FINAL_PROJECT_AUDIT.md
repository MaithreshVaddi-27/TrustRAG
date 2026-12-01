# TrustRAG final project audit

**2026-12-01 · `feature/trustrag-refined` · baseline `1e98f0c` plus working-tree fixes**

**Verdict: Not Ready for public or replicated production.** The earlier local run reached authenticated browser flows. The evidence does not show that accepted jobs survive a restart, that deletion stays consistent with indexing, or that the target release can serve grounded answers within its limits. The current fixes do not change deployment topology or model defaults.

Companion reports: [Security](SECURITY_REPORT.md) · [Performance](PERFORMANCE_REPORT.md) · [Production readiness](PRODUCTION_READINESS.md) · [Model/provider evaluation](MODEL_PROVIDER_EVALUATION.md) · [Optimization changelog](OPTIMIZATION_CHANGELOG.md)

## Scope and coverage

Git inventory counted 590 tracked files (582 in the November report). Review traced the integrated boundaries below and sampled CI, deployment, support scripts and historical artifacts. It did not individually audit every file or integration. CodeGraph's executable and server connection were unavailable; source inspection used native file and Git tools. No exhaustive dead-code, dependency or target-deployment review was completed; nothing was deleted on the basis of a partial search.

## System boundaries

| Flow | Implementation and contract |
|---|---|
| Browser → API | React/Vite SPA, Router, TanStack Query and Axios. FastAPI/Pydantic validates API inputs; browser JWT decoding is an expiry hint, not authorization. Reads may retry at the service layer; mutating requests generally make one attempt. |
| Upload → retrieval | KB ownership gates upload. Parser/chunker produces text and metadata, ONNX BGE-small produces 384-dimensional embeddings, and MongoDB and per-KB Qdrant collections hold different parts of the result. OCR images add a filesystem dependency. Upload accepted and document indexed are separate states. |
| Query → answer | LangGraph routes the request, retrieves dense/sparse candidates with rank fusion, can rerank, generates an answer, decomposes it into claims, verifies support and may recover or abstain. Local and cloud providers share the API but can differ in model availability, latency and failure semantics. |
| Analysis → browser | Creation persists an analysis and schedules in-process work. SSE reports live progress using a short-lived ticket; REST provides persisted status, trace and answer details. REST and SSE have separate failure modes. A terminal execution is not necessarily a completed answer. |
| Release | CI covers backend tests, web tests/build, a browser smoke and inexpensive API reads. Docker installs the backend from the `uv` lock; the CI test install path differs. Compose is a development topology, not an audited production environment. |

## December 1 changes

- **OCR status.** An empty extraction with recorded OCR failures now ends in `failed` instead of `completed`. Empty extraction without a recorded failure and partially usable OCR retain their existing behavior.
- **Ollama model selection.** A missing tag now produces a configuration error naming the requested model rather than silently retrying another tag in the same family. No configured default or higher-level fallback policy changed.
- **Workbench observation.** An observation timeout warns that the accepted run may still be processing without offering a retry shortcut. After SSE disconnect, REST fallback can display a persisted trace snapshot in place of stale progress. This neither reconnects SSE nor changes the stream status label. It does not cancel work or deduplicate submissions.

See the [file and regression ledger](OPTIMIZATION_CHANGELOG.md) for exact changes and proof. No files were added or removed, and no dependency, default-model, public API schema, or rate-limit change was made.

## Relevant earlier changes

- **Browser session boundary.** `apps/web/src/main.jsx` now uses `SessionQueryProvider.jsx` to replace the query client and remount its consumers on an explicit session change, while leaving the router mounted. The old cache cannot serve the new session even if an old request writes back. The Axios 401 interceptor (`apps/web/src/lib/api.js`) and logout completion (`apps/web/src/services/auth.js`) guard against clearing a newer active session. Tests cover cache replacement, an old-client write, and both stale and current 401 responses. This does not cancel all in-flight calls or implement cross-tab invalidation.
- **Standalone API image healthcheck.** `apps/api/Dockerfile:86` now uses runtime `curl` and `PORT` to probe `/api/v1/health/ready`, which can return 503 for storage failures. The previous probe used builder-only `wget` and the always-200 liveness path. Compose configuration parsed; the image was not built or booted in this audit.

- **Analysis observation.** `useAnalysisStream.js` reconciles one status read at a time, rejects stale run callbacks, and reports observation timeout as unknown rather than falsely terminal. The December changes above connect these behaviors to the workbench.
- **Provider status and scoring.** llama.cpp catalog probing now respects a configured `/v1` suffix. The v2 evaluator stops on persisted outages, separates service/admission failures from quality, and counts substring precision over served evidence correctly. It does not independently measure grounding or confirm fallback execution.
- **User-facing claims.** The zero-run dashboard no longer implies checks ran; the landing page describes a historical evidence-text metric instead of promising hallucination prevention.

No new dependency, routing/default change, global rate-limit change, or rewrite was needed. See the [file and regression ledger](OPTIMIZATION_CHANGELOG.md).

## Remaining findings, in release order

| Priority | Finding | Action and acceptance criterion |
|---|---|---|
| Blocker | **Accepted jobs and events are process-bound.** `apps/api/app/main.py`, `apps/api/app/services/pipeline.py`, `apps/api/app/services/sse.py` and `apps/api/app/api/v1/analyses.py`: dispatch and live subscriber queues are local; tickets are PID-bound. Startup marks `processing` analyses failed without an owner lease. Mongo-backed ticket consumption does not share events or make dispatch durable. | Keep a single active API process in development. Before replicated traffic, use durable job claims with lease expiry/idempotency, then verify multi-worker streaming or explicitly support terminal status via REST. Restart a worker during a job and verify that no unrelated live job is failed and no accepted job is silently lost. |
| Blocker | **Deletion and indexing can disagree.** `apps/api/app/rag/ingestion/pipeline.py:87` reads the parent record but can continue indexing nonempty chunks with no parent. Deletion in `apps/api/app/services/kb_service.py` can also overlap later writes. MongoDB, Qdrant and OCR storage do not commit atomically. | Use a durable tombstone or generation fence plus idempotent cleanup/reconciliation. Test delete and restart interleavings at each write boundary with synthetic fixtures; require retrieval to exclude deleted content and account for residual data. |
| Blocker | **Storage readiness is not inference readiness.** `apps/api/app/api/v1/health.py` checks configured stores. Embedded Qdrant can be healthy without a network service; ONNX artifact presence does not prove tokenizer/encoder execution. Provider enumeration does not prove generation or verification. | In target staging, verify the intended storage topology and add a low-frequency synthetic upload → retrieval → verified answer check. Keep this separate from process liveness. Do not leave traffic admission green while all answerable requests fail. |
| High | **Temporal eligibility is applied after retrieval top-K.** Ineligible versions can occupy candidates before filtering; claim-targeted retrieval does not forward the as-of value. | Evaluate a common pre-top-K eligibility filter for both query branches while preserving parent-document checks. Verify eligible evidence reaches generation and claim-targeted retrieval on a versioned synthetic corpus. |
| High | **Create ambiguity remains.** The December workbench fix covers a known accepted run that times out during observation, not a lost create response. The status label also does not distinguish SSE from fallback polling. | Verify the fixed progress and timeout behavior through real ingress, then handle ambiguous create outcomes with an explicit server/client reconciliation contract before offering automatic retries. |
| High | **Documents UI does not consistently distinguish empty, failed and incomplete.** `apps/web/src/components/kb/DocumentTable.jsx`, `apps/api/app/api/v1/knowledge_bases.py`, `apps/web/src/lib/api.js`: list failure can resemble an empty list, default pagination can hide documents, and the 10-second Axios deadline can expire before upload returns. | Expose pagination and error states. For ambiguous upload outcomes refresh status rather than blindly retrying. Validate slow upload, duplicate submission, sparse OCR and multi-page lists. |
| High | **Evaluation cannot yet gate quality or rank production models.** V2 separates service failures from quality but still scores expected substrings and served evidence. The frozen baseline scorer at `apps/api/scripts/eval/run_baseline_eval.py` derives its gold denominator from found matches and removes nonmatching ranks. | Keep all expected items and original ranks in any successor scorer. Record verifiable generation/verification provenance and pre-generation candidate IDs. Reuse gold-ID and citation scoring helpers. See [Performance](PERFORMANCE_REPORT.md#rag-evidence-and-evaluator-limitations). |
| High | **MLX inventory does not prove configured-origin reachability.** `apps/api/app/llm/providers/health.py` scans nearby loopback ports; a neighboring model can be advertised alongside a different configured origin. | Report configured-origin health separately from neighboring/cached discovery. Test matching and mismatched origin, port, and server alias without a silent routing change. |

Address durable job ownership and delete/index fencing as separate changes with restart and interleaving acceptance tests.

## Earlier reports: what still holds and what changed

- The historical `PROJECT_AUDIT.md`, `SECURITY_AUDIT.md`, `VALIDATION_REPORT.md` and second-pass reports are useful for intent and prior results. They are not evidence that today's deployment or dependencies are safe. The requested new reports keep those records distinct.
- Second-pass changes for offline token counting, context clamping, serialized recovery, evidence alignment, lockout/revocation, bounded OCR cleanup and bounded parallel claim retrieval are present in source. Some are exercised by the backend suite; their presence alone does not establish end-to-end impact. The earlier claim-retrieval timing compares mocked retrievals, not Qdrant production latency.
- Embeddings use ONNX with `AutoTokenizer` and a process-local LRU, not `fastembed` or a persistent embedding-result cache. Qdrant uses a collection per KB, not one globally shared tenant-filtered index. Protected list routes are subject to rate limiting. Compose already has CPU/memory/PID limits and log rotation for the reviewed API, web and Qdrant services.
- Temporal retrieval approximates an explicitly mentioned year with July 1 UTC; do not infer date-exact applicability from a terminal score. Verification and recovery can reduce unsupported output but do not establish entailment or citation correctness across the deployment corpus.

## Evidence ledger

- **Backend:** `.venv/bin/python -m pytest -q --cov-report=`: 892 passed, 10 warnings, 81.48% coverage (78% floor), 19.32 s on the final code patch. Project-wide Ruff lint, format checks on the four edited files, and the mypy ratchet (zero errors across 122 source files) passed. Ruff 0.17.4 reported four existing repository-wide format differences: `app/main.py`, `app/mcp/server.py`, `app/rag/agent/graph/nodes/retrieval.py` and `tests/test_wave2_cloud_resilience.py` (relative to `apps/api`). CI-pinned Ruff 0.16.9 was not verified.
- **Frontend:** lint, token drift (14 values), 103 Vitest tests across 23 files with `--maxWorkers=2`, and production build passed. The restored progress test also passed on its own. In November, Playwright passed 4/4, then 3/4 and 2/4; failed cases stopped at registration HTTP 429 before UI assertions. The cause remains unknown. No December browser smoke was run.
- **Integrated local:** in November, the native API was storage-ready against isolated MongoDB data and in-memory Qdrant; Vite and Ollama's catalog responded, and Brave reached dashboard and collection creation. In December, the inference loopback probes did not connect and no Docker server version was available. No fresh full ingestion → cited answer or abstention, ingress disconnect, image boot, capacity, target deployment, or restore result.
- **Evidence limits:** independent review of the final diff did not complete; historical advisory counts, k6 runs and per-model artifacts are not current measurements. No CI success, compliance status or production SLO is claimed.
