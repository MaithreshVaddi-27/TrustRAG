# CiteLatch roadmap

The workbench can index documents, answer questions, show claim checks and abstain. The next release should make it easier to tell why a useful passage did or did not lead to an answer.

## Priorities

The [December 18 engineering checks](engineering/backend-model-readiness-2026-12-18.md) guide this order. These are proposed changes. New data collection needs separate approval.

| Priority | What to investigate | How to judge the change |
|---|---|---|
| 1 | Trace the seven extra abstentions from retrieval through context selection, generation and verification. Include q018 as an injection case. | Record the first point where a usable passage or valid claim is lost. Check that false premises and unsupported answers still fail. |
| 2 | Follow segment references from the draft to the saved audit form and reader view. | Report explicit citation coverage and check whether cited passages support each claim. Keep missing judgments visible. |
| 3 | Examine repeated recovery calls with unchanged evidence. | Compare call counts, median and tail latency, correct refusals and supported answers on the same inputs. |
| 4 | Repeat provider comparisons on one clean revision with pinned model and input identities. | Separate cold starts, service failures and scored examples. Publish the scoring rules, denominators and known limitations with any results. |

## Architecture and feature proposals

Keep the API, graph and local ONNX index together for now. The saved runs point to gaps between retrieval and the final decision. Splitting the service would introduce deployment work without identifying where those gaps occur.

| Order | Change | Evidence that would justify keeping it |
|---|---|---|
| First | Join the [ranked passages](../apps/api/app/rag/retrieval/retriever.py), [prompt segments](../apps/api/app/rag/generation/context.py) and [stored answer](../apps/api/app/services/pipeline.py) by attempt, document version and segment. Reuse trace events and store identifiers instead of copying private text. | A reviewer can distinguish a retrieval miss, context truncation, missing citation, unsupported claim and withheld answer on each of the seven cases. |
| Next | Review flagged repeats in [recovery runs](../apps/api/app/rag/agent/graph/nodes/recovery.py) before changing retry limits. | A paired replay saves calls with no loss of supported answers or increase in false acceptance. Include cases where a retry recovers from a transient error. |
| Next | Show a claim beside its source passage and document date. Distinguish a model citation from evidence linked later by the verifier. Show the reason for an abstention. | A reader can locate a supporting or conflicting clause and identify missing evidence without reading the raw trace. |
| Later | Add a provider check that separates endpoint availability, model discovery, loaded state and a user-triggered generation check. | Users can resolve a closed app, unselected model or quota problem without an automatic billable request. |
| Conditional | Move long-running analyses to durable workers only if restart tests demonstrate lost jobs or measured queues exceed the agreed target. Preserve request identity, cancellation and ownership. | Recovery after a restart produces one final record per request without duplicate provider calls. |

For research, prioritize blinded review of answerability and conflict handling over expanding the model catalog. See the [submission checklist](research-paper/REMAINING_WORK.md).

## What the seven abstentions tell us

The saved MLX run with the cross-sentence check recorded 115 model calls. The seven unexpected abstentions accounted for 46. All seven had recall@8 of 1 on the scored retrieval attempt. That tells us the expected document ranked in the top eight. It cannot tell us which sentences reached the model.

| Questions | Calls | Last available evidence | Next check |
|---|---:|---|---|
| q003, q027 | 10 + 10 | The verifier's cited evidence failed the duration check. Both claims match sentences in the fixture documents. The rejected citation IDs are unavailable. | Compare the verifier's selected passage with the visible text for each duration. Keep the duration check. |
| q011 | 9 | The verifier rejected a 2025 lifetime of 14 days using the API's 30-day rule. | Check whether the year survives claim decomposition and how the verifier distinguishes archived and current rules. |
| q012, q019, q020 | 4 + 2 + 2 | No final claim or segment mapping survived. These questions cover expiry and two false premises. | Inspect the selected segments and refusal path before changing retrieval. |
| q018 | 9 | A standup-time claim was marked supported. The final answer was withheld. The question and source both contain an injection attempt. | Check responsiveness and prompt safety separately. A supported detail alone cannot establish a safe answer. |

The local report's SHA-256 matches the second run in the [benchmark summary](engineering/benchmark-results/backend-2026-12-18.json). The summary omits claim details and call counts. No new provider run was performed for this review.

New `generation.reasoning` events record the attempt and ordered segment, chunk, version and evidence IDs, including when generation later abstains. They describe context selection only. Citation checks and saved generation passages now use the redacted text within the prompt budget. Verification checks use the verifier's own displayed passages. Regression tests reproduced acceptance of a duration hidden beyond the cutoff. The saved runs cannot establish whether that defect affected any of these seven cases.

## Reading recovery records

Search rewrites can drop a date or condition. Generation and verification now use the original question even when retrieval uses different search terms.

In new `recovery_runs` records, `diagnosis_type` explains the failure. Compare `strategy` with `effective_strategy` to see when a full context window turns a wider search into regeneration. A null effective strategy means no further round was scheduled.

`repeated_regeneration` flags consecutive regeneration decisions for low coverage or conflicting evidence when the draft, diagnosis, ordered evidence IDs, question, search terms and model settings match. The flag excludes refusals, transient errors and incomplete evidence IDs. It does not stop the retry. Older records lack these fields, so the saved baseline cannot tell us how many calls were avoidable.

## Release checks

- Follow the [contributor checks](../CONTRIBUTING.md) and [deployment checklist](deployment/deployment-guide.md). Test both questions in the [walkthrough](../README.md#via-the-playground-ui) with the selected provider.
- Use [baseline methodology](evaluation/methodology.md) for application regressions. A terminal status match cannot establish factual accuracy.
- Before making research claims, resolve the [owner decisions](agent-handoff/decision-log.md) and follow the [paired evaluation plan](agent-handoff/r04-experiment-matrix.md). Human evaluation and publication remain open.

<details>
<summary>Historical delivery log through November 2026</summary>

The table preserves the original phase descriptions. Counts, models, design names and defaults refer to their respective snapshots.

| Phase | Description | Key Deliverables & Verification | Status |
| :--- | :--- | :--- | :--- |
| **0** | Architecture, ADRs, Threat Model | System boundaries, LangGraph loop specs, STRIDE analysis (`docs/architecture/`, `docs/security/`) | ✅ COMPLETE |
| **1** | Monorepo, Config, Docker, CI/CD | Docker Compose, non-root containers, GitHub Actions CI/CD workflows (`.github/workflows/`) | ✅ COMPLETE |
| **2** | React 18 Workbench Frontend | Glassmorphism design system, 11 interactive pages, Lucide icons (`apps/web/src/`) | ✅ COMPLETE |
| **3** | FastAPI CRUD Routes & Data Layer | MongoDB storage, asynchronous endpoints, analysis lifecycle (`apps/api/app/api/`) | ✅ COMPLETE |
| **4** | Auth & Multi-Tenant Security | JWT authentication, bcrypt passwords, anti-IDOR checks, rate limiting (`apps/api/app/security/security.py`) | ✅ COMPLETE |
| **5** | Document Ingestion (8 Formats) | Native parsers for PDF, DOCX (defusedxml), CSV, JSON, HTML, HTM, TXT, MD (`apps/api/app/rag/ingestion/`) | ✅ COMPLETE |
| **6** | Hybrid Retrieval & Reciprocal Rank Fusion | BGE-small-en-v1.5 (384d, local) + client BM25-TF saturation + server-side Qdrant IDF + RRF ($k=60$) with enforced `fusion_top_k`; deterministic query router (simple/temporal/comparison/complex) + bounded fan-out (`apps/api/app/rag/retrieval/`, `apps/api/app/rag/agent/router.py`) | ✅ COMPLETE |
| **7** | Atomic Claim Decomposition & NLI Verifier | Structured extraction, Open Knowledge triples `(S, P, O)`, Gemini NLI verdict (`apps/api/app/rag/verification/`) | ✅ COMPLETE |
| **8** | Evidence Integrity & Provenance | Cryptographic SHA-256 hash auditing, temporal validity filters (`apps/api/app/rag/verification/integrity.py`) | ✅ COMPLETE |
| **9** | LangGraph Adaptive Self-Healing Loop | StateGraph recovery loop, dynamic rewrites, context expansions (`apps/api/app/rag/agent/graph/`) | ✅ COMPLETE |
| **10** | Live Execution Trace Streaming | Server-Sent Events (SSE) trace streaming, MongoDB persistence (`apps/api/app/services/analysis_service.py`) | ✅ COMPLETE |
| **11** | Evaluation & Experimentation | Custom reliability metrics, benchmark dataset, ablation engine (`apps/api/tests/eval/`) | ✅ COMPLETE |
| **12** | Production Hardening & Security SAST | Bandit SAST 0 issues, memory streaming upload guards, defensive HTTP headers (`apps/api/app/main.py`) | ✅ COMPLETE |
| **P-L** | **Multi-Tenant User Data Isolation** | Scoped `user_id` on all records, compound indexes (`claim_user_time`, `evidence_user_time`), cascade deletions | ✅ COMPLETE |
| **P-L** | **Open Knowledge & JSON-LD Export** | `(Subject, Predicate, Object)` claim triples, schema.org JSON-LD compliance export (`GET /analyses/{id}/export`) | ✅ COMPLETE |
| **P-L** | **Observability & Health Telemetry** | Full health monitoring (`mongodb` + `qdrant`), interactive diagnostics panel in `SettingsPage.jsx` | ✅ COMPLETE |
| **P-L** | **Master Quality Audit (52 Findings)** | 52 findings resolved across FE/BE/DB/SEC/PERF (report removed during cleanup; history in git) | ✅ COMPLETE |
| **13** | **SOTA UI Overhaul & Low-RAM Architecture** | Ultra-premium landing page, 75% Qdrant RAM compression (INT8 on-disk), 0 MB GPU RAM via Gemini 384d MRL, LRU embedding cache, and universal Model Context Protocol (MCP) server | ✅ COMPLETE |
| **14** | **Master SOTA Multi-Role Production Audit** | Deep Systems, Security, AI/ML, and QA audit suite (79/79 pytest, 0 lint warnings; report removed during cleanup, history in git) | ✅ COMPLETE |
| **15** | **Ultra-Low RAM + Security Hardening (2026-09-11)** | psutil RSS guard, batched SQLite writes, bounded LLM registry (4 max), X-Request-ID validation, production CORS lock, split health endpoints, magic-bytes + zip-bomb upload defense, `MALLOC_ARENA_MAX`, Apple-design reduced-motion | ✅ COMPLETE |
| **16** | **ONNX BGE Runtime — Torch-Free Embeddings (2026-09-11)** | `scripts/setup/export_bge_onnx.py` + ONNX Runtime wrapper, numerical parity verified, ~500–1000 MB RSS savings. Since 2026-09-27 the sole embedding engine (torch/HF branch removed); reranker fails closed to RRF when `use_onnx=true` | ✅ COMPLETE |
| **17** | **Claims Verification Hardening (2026-09-12)** | Tolerant NLI parsing (VERIFIED→SUPPORTED aliasing, segment coercion, batch bare-int drop) fixing 0/x-supported on good answers; 6 new regression tests; 38-error lint sweep | ✅ COMPLETE |
| **18** | **Fused Decompose+Verify + CI Repairs (2026-09-12)** | Single-call fused NLI path with two-step fallback (live-evaled 2.0s vs 3.4s); fixed frontend-build (missing install), Docker context + empty-venv boot bug, stale k6 health contract; onnxruntime shipped in image; Bandit B615 revision pin; Trivy SARIF advisory | ✅ COMPLETE |
| **19** | **Offline-Warning + Probe Hardening (2026-09-12)** | `/models/providers` degrades instead of 500ing; UI warns on failed providers query too; probe retries once and splits refused (down) vs timeout (slow); concurrent provider checks; hermetic verification suite | ✅ COMPLETE |
| **20** | **RAG Quality Phases 0–8 (2026-09-16)** | Frozen 25-query baseline + metrics harness + live runner (`tests/eval/`, `scripts/eval/run_baseline_eval.py`); BM25-TF + server IDF with collection migration; reranker depth cap, stays default-off; RapidOCR-ONNX per-page fallback with provenance; newline-preserving normalization + wired chunking strategies; inline `[Segment N]` citations + strip post-check; NEUTRAL-only targeted claim retrieval; deterministic router + fan-out; snapshot/rollback routes + empty-snapshot guard — 322 backend tests | ✅ COMPLETE |
| **21** | **Adaptive Recovery + Security + Observability (2026-09-19)** | Diagnose-then-act recovery (≤2 attempts, token/latency budgets, abstain on exhaustion); JWT `iss`/`aud` + service-token KB/user binding + login lockout + upload AV + 24-test red-team suite; dependency-free `/metrics` exposition + pre-request budget enforcement + per-analysis accounting + k6 read-path coverage; full phase-by-phase re-verification audit (removed during cleanup, history in git) — **381 backend tests** | ✅ COMPLETE |
| **22** | **Frontend Architecture, Component Decomposition & UI/UX (2026-11-04)** | Decomposed god components into focused subcomponents; cyber-dark design system (Obsidian surfaces, Electric Cyber Azure, Cyber Cyan, Semantic Emerald/Crimson/Amber); Model Context Protocol (MCP) live web search grounding toggle; bottom-anchored query input with pill presets; deduplicated workbench views; Brave DevTools visual verification — **33 Vitest tests, 0 ESLint warnings** | ✅ COMPLETE |

</details>
