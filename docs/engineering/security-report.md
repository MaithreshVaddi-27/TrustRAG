# TrustRAG security report

**2026-12-01 · `feature/trustrag-refined` · defensive engineering review**

The December pass rechecked analysis and ingestion boundaries in source and ran local suites. Browser revocation and registration observations below are from November 29. Neither establishes production security, current advisory status, or compliance. This was defensive source review and control testing, not exploit development or live assessment of a deployed target.

See the [integrated audit](final-project-audit.md) and [release gates](production-readiness.md). `SECURITY_AUDIT.md` is historical evidence, not a current scan report.

## Trust boundaries and verified controls

| Boundary | Evidence and limitation |
|---|---|
| Browser session → API | Server validates bearer JWTs and enforces ownership on reviewed KB and analysis routes. Client-side decoding only gates UI and checks expiry. Local Playwright verified UI login/logout and rejection of the revoked token; revocation when the logout request fails was not demonstrated. |
| Analysis → SSE | `apps/api/app/api/v1/analyses.py` and `app/services/sse.py` use short-lived, single-use stream tickets with analysis binding and Mongo-backed atomic redemption. The browser does not put the JWT in the stream URL. The ticket is still a credential while valid; process binding also constrains availability. |
| Tenant data → persistence | KB-specific Qdrant collections sit behind API ownership checks; collection boundaries are not standalone authorization. Mongo records, vector payloads, OCR images and persisted traces all require private access, backup protection and retention controls. No production cross-tenant test or private-network policy was validated. |
| Upload → parsers | `apps/api/app/api/v1/knowledge_bases.py` and `app/rag/ingestion/parser.py` apply file validation and bounded parsing, including DOCX and OCR constraints. The backend suite passed; resource usage under concurrent uploads and residual data after concurrent delete/index were not verified. |
| Model inputs/outputs → user and provider | Queries, uploads and retrieved evidence are untrusted inputs. Claim verification and abstention are quality controls, not authorization or prompt-injection boundaries. Optional cloud inference and web search expand the permitted data flow and need an explicit egress/data policy. Review browser formatting and link handling under the actual deployed CSP. |

## Findings and priorities

**Fixed: account-owned query data could persist across explicit browser session changes.** The prior module-global query client held unscoped keys with a two-minute freshness window. The session-keyed client in `apps/web/src/components/app/SessionQueryProvider.jsx` isolates the new account from the old cache, including a late write to the old client. Session-version guards in `apps/web/src/lib/api.js` and `apps/web/src/services/auth.js` protect a newer active session from older 401s or logout completion. Unit tests cover cache isolation and the interceptor's current-vs-stale responses. Cross-tab invalidation, storage-driven session changes and delayed logout were not separately proven. This was a same-browser data isolation issue, not a demonstrated server authorization bypass.

**Release gate: access-token and ticket handling at the edge.** The browser keeps its bearer token in `localStorage`; script execution in that origin can read it. Logout clears local state even if revocation cannot reach the server, so local sign-out is not proof of remote revocation. Keep strict CSP and short-lived tokens, prove production CORS allows only intended origins, and redact bearer headers, ticket query parameters, document contents and provider secrets in ingress, app logs, traces and telemetry. Verify `apps/web/public/_headers` rules actually apply on the selected host. Evaluate a cookie-based redesign separately; it would require explicit CSRF controls and is not part of this patch.

**Release gate: deletion and data retention.** `apps/api/app/services/kb_service.py` and `app/rag/ingestion/pipeline.py` don't establish a durable fence between document deletion and later indexing writes. Treat residual vectors/OCR as a data lifecycle risk even when metadata is absent. Prove that deleted content cannot be served, reconcile residual copies, and define how deletion/retention apply to traces and backups.

**Release gate: abuse and resource limits must hold in the target topology.** Protected list routes are rate-limited. Both final-patch browser runs hit HTTP 429 during registration despite the elevated general rate used by the audit API. This is evidence of local setup failures, not a measurement of a particular limiter's threshold or proof of a production issue. The reviewed rate-limit middleware and auth routes do not consistently derive client identity from the same source. Validate that application and ingress derive it from a trusted proxy chain, then confirm distinct limits for authentication and expensive work and the intended coordination across workers. Validate controlled admission and predictable rejection with approved synthetic accounts. Keep the public limits separate from CI smoke settings.

**Release gate: dependencies, artifacts and secrets need fresh evidence.** `.github/workflows/security.yml` has a narrow secret check, advisory Trivy findings, and a Python audit exception for `PYSEC-2026-1325`; document the exception's affected runtime surface, owner and expiry before release. npm audit uses `npm install`; the deployment image and backend CI also do not use identical Python dependency resolution. Scan the shipped lockfiles and built image digest, separate build-only findings from runtime findings, and review git history without printing matches. Use the target secret manager for signing and provider keys and test rotation under release conditions.

## Checks and gaps

- December suites: 892 backend and 103 web tests passed. Workbench tests stub the transport; showing an existing trace after disconnect does not prove stream-ticket redemption or tenant isolation through real ingress. The Ollama adapter no longer substitutes tags on 404; this improves model-selection integrity at that boundary, not overall provider security.
- November browser login/logout/revocation passed in an earlier run; the full browser smoke did not consistently pass. Earlier `pip check` reported no broken requirements; that is not an advisory lookup.
- Historical only: npm advisory count 8 → 0 after a lockfile fix, zero pip-audit findings, and 10 Bandit Low findings. No fresh npm/Python advisory, Bandit, image vulnerability, or git-history secret scan result was obtained.
- Unverified: target TLS, CSP, CORS, credential/log redaction, secret rotation, backup access controls, live tenant isolation across every route and provider egress. Use defensive acceptance assertions against synthetic identities and data, not against users or production records.
