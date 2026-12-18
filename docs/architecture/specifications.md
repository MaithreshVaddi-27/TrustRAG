# CiteLatch product specification

This document describes product requirements and design intent. For current behavior consult the [API router](../../apps/api/app/api/router.py), [web routes](../../apps/web/src/App.jsx), [model policy](../../apps/api/config/models.yaml) and [application checks](../engineering/backend-model-readiness-2026-12-18.md). Planned comparisons and acceptance criteria remain subject to verification.

## 1. Product Definition

**CiteLatch** is an AI reliability workbench for Retrieval-Augmented Generation (RAG).

### Core problem

Standard RAG can fail because:

- relevant evidence is not retrieved;
- retrieved evidence is stale, conflicting, or weakly attributable;
- generated claims are unsupported or contradicted;
- citations exist but do not actually support claims;
- the system knows it lacks sufficient evidence but still answers.

CiteLatch must therefore implement:

```text
Query
  ↓
Retrieve
  ↓
Rerank
  ↓
Generate
  ↓
Decompose Claims
  ↓
Verify Claims
  ↓
Analyze Evidence Integrity
  ↓
Diagnose Failure
  ↓
Adaptive Recovery
  ↓
Re-verify
  ↓
Grounded Answer / Abstain
```

CiteLatch is **not** a generic chatbot, generic RAG demo, AI testing product, or multi-agent swarm.

The portfolio differentiator is the **reliability → diagnosis → recovery loop**.

---

## 2. Engineering Principles

1. Evidence over assertion.
2. Diagnosis over generic "hallucination" labels.
3. Recovery over warning-only behavior.
4. Abstention over unsupported certainty.
5. Provenance over opaque citations.
6. Measured improvement over assumed improvement.
7. LangChain/LangGraph are infrastructure, not the product's business logic.
8. Bounded autonomy over unrestricted agents.
9. Security, cost, latency, and reliability are first-class concerns.
10. Never fabricate metrics, benchmarks, model capabilities, or guarantees.
11. Prefer simple production-appropriate architecture over technology accumulation.

---

## 3. Final Technology Stack

### Frontend

- React 18
- Vite 6
- JavaScript / JSX
- Tailwind CSS 3
- React Router v6
- TanStack Query (React Query) v5
- Recharts
- Lucide React
- motion (Framer Motion)
- react-markdown + remark-gfm

### Backend

- Python
- FastAPI
- Pydantic
- PyMongo / modern MongoDB Python driver
- Structured logging

### AI

- LangChain
- LangGraph (StateGraph for adaptive recovery loop)
- Multi-provider LLMs: MLX on native Apple Silicon macOS and llama.cpp elsewhere by default; Ollama and Gemini (`cloud` extra) are opt-in. See [Local LLM Engines](#local-llm-engines) below for model IDs and ports.
- Local embeddings: `BAAI/bge-small-en-v1.5` via ONNX Runtime only (torch-free, sole embedding engine, `onnxruntime` provider, no HuggingFace/sentence-transformers at runtime)
- Reranker: `cross-encoder/ms-marco-MiniLM-L-6-v2` ONNX int8 (off by default, `reranker.enabled: false`)
- OCR fallback: RapidOCR-ONNX (per-page, <50 native chars triggers)

### Retrieval

- Qdrant (dense 384d + `sparse-text` with server-side `Modifier.IDF`, per-KB collections `kb_{kb_id}`)
- Dense retrieval: `BAAI/bge-small-en-v1.5` 384d via ONNX Runtime, bounded query-vector LRU cache
- Sparse/BM25 retrieval: client-side TF saturation + Qdrant server-side IDF (`Modifier.IDF`), `sparse_top_k: 20` (set `0` to disable)
- Hybrid fusion: Reciprocal Rank Fusion (RRF, `rrf_k: 60`), `fusion_top_k: 20` enforced post-RRF
- Deterministic query router: SIMPLE / TEMPORAL / COMPARISON / COMPLEX (regex-based, no LLM, fan-out ≤3 via `max_sub_queries`)
- Optional reranking: ONNX int8 CrossEncoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`), batched with early termination, RRF fallback (no result cache); depth cap `top_k: 20` floored at `fusion_top_k`
- Per-branch timeouts: 45s dense / 45s sparse, 60s hybrid total; hard failure on any branch timeout (`RetrievalOutageError`)

### Persistence

- MongoDB for application data, locally or hosted
- Qdrant for vector data, embedded or hosted

### Communication

- REST `/api/v1/...`
- Server-Sent Events (SSE) for live traces

### Deployment

Initial deployment must be free-tier-compatible where possible.

Provider choice must be documented and verified at deployment time because free-tier limits change.

---

## 4. Architecture

```text
                         React
                           │
                           ▼
                        FastAPI
                           │
                    CiteLatch Services
                           │
        ┌──────────────────┼──────────────────┐
        ▼                  ▼                  ▼
     LangChain          LangGraph        MongoDB Atlas
        │                  │                  │
        ▼                  ▼                  │
      Gemini          Recovery/Agentic        │
        │                  │                  │
        └──────────┐       │                  │
                   ▼       ▼                  │
                  Qdrant ◄────────────────────┘
```

### Responsibility boundaries

**LangChain**

- LLM abstraction (`ChatGoogleGenerativeAI` for Gemini)
- Cloud LLM integration only (local LLMs use direct clients)
- Prompt templates
- Document abstractions
- Structured output parsing
- Tool interfaces (for MCP/tools)

**LangGraph**

- Stateful self-healing workflow (`StateGraph` in the `app/rag/agent/graph/` package)
- Adaptive recovery loop with bounded retries (`max_recovery_attempts: 2`)
- Multi-hop Agentic-RAG (deterministic query router + bounded fan-out)
- Workflow state/checkpointing (SSE recovery from MongoDB trace events)

**Gemini / Cloud LLMs (selectable, not default, `cloud` extra)**

- LLM generation / verification when the corresponding stage uses `provider: gemini`
- Embeddings are local-only (ONNX BGE, 384d) — no cloud embedding model ever

#### Local LLM Engines

No cloud keys are required. Both stages use `provider: auto`, which selects an engine based on the API process platform. Start that engine separately; `auto` does not start a server or fail over.

- Native Apple Silicon macOS: MLX on port 8080 with `mlx-community/Llama-3.2-3B-Instruct-4bit`.
- Other platforms, including Linux containers: llama.cpp on port 9931. Discovery prefers LFM2.5 2.6B and then SmolLM3 3B. The configured fallback is LFM2.5 1.2B.
- Opt-in Ollama: port 11434. Discovery prefers Granite 4.2 3B with `gemma3:1b` as the configured fallback.
- All use LangChain-compatible interfaces via `app/llm/local_llm.py`
- Hardware auto-detection (`app/core/system/hardware.py`) generates optimal launch flags

**Qdrant**

- Vector database: dense (384d only — 768d retired) + sparse-text (`Modifier.IDF`)
- Collection per KB: `kb_{kb_id}` with dense + sparse vectors + payload
- Hybrid search, INT8 on-disk quantization
- Detected pre-IDF collections require [safe re-indexing](../deployment/README.md#indexing-and-recovery). The default preserves the existing collection.

**MongoDB**

- Collections: `users`, `knowledge_bases`, `documents`, `document_chunks`, `analyses`, `claims`, `evidence`, `recovery_runs`, `trace_events`, `failed_logins`, `revoked_tokens`, `stream_tickets`
- Source of truth: `Collections` in `app/persistence/mongodb/`
- Tracks ingestion status, analysis results, claim verification, recovery history
- Evidence integrity audit: SHA-256 hash comparison of served chunks vs `document_chunks`

**CiteLatch Core Logic (independent of LangChain/LangGraph)**

- Reliability signals & verdict computation (`app/rag/verification/verdict.py`)
- Evidence integrity & provenance audit (`app/rag/verification/integrity.py`)
- Claim decomposition & NLI verification (`app/rag/verification/verifier.py`)
- Failure diagnosis taxonomy (`DiagnosisType`: RETRIEVAL_FAILURE / OUTAGE / EVIDENCE_CONFLICT / LOW_COVERAGE / NONE)
- Recovery policy & strategy selection ([recovery node](../../apps/api/app/rag/agent/graph/nodes/recovery.py))
- Abstention policy & thresholds (`minimum_evidence_coverage`, `maximum_contradiction_rate`, `abstain_below`)
- Evaluation harness & frozen dataset (`apps/api/tests/eval/`)

Do not hide CiteLatch's core logic inside LangChain chains.

---

## 5. Repository structure

See the [repository map](../../README.md#project-structure) for top-level directories. Put application code under [apps/api/app](../../apps/api/app/) and [apps/web/src](../../apps/web/src/). Keep backend tests under [apps/api/tests](../../apps/api/tests/), frontend component tests beside their implementation and browser tests under [apps/web/e2e](../../apps/web/e2e/). The [tool guide](../../scripts/README.md) describes launchers, checks and evaluation scripts.

## 6. Centralized Configuration

No model ID, API URL, threshold, retry limit, or AI tuning parameter may be scattered through business code.

### Configuration flow

Use the private root `.env` for local configuration. Shell variables override file values. Keep credentials out of model policy and browser builds. The [environment template](../../.env.example) lists the available settings. The [port registry](../../config/ports.yaml) defines the service defaults.

### Model settings

The [model policy](../../apps/api/config/models.yaml) covers provider preferences, embeddings, retrieval, reranking, verification, recovery and cost controls. Use the [configuration guide](production-config-guide.md) when choosing overrides.

Version 1.33 prefers specific discovered local IDs when no model is pinned. The Gemini default is `gemini-3.5-flash-lite`. See the [provider table](../../README.md#supported-llm-providers) for the selection order.

Version 1.32 introduced an optional `MLX_VERIFICATION_MODEL` for local claim verification. Use a discovered model distinct from the requested generator. The API rejects identical IDs or an undiscovered verifier when verification is enabled. Unset it to keep automatic routing. The generation model remains selectable via `MLX_MODEL` or the request. Single claims on compact models use the individual verdict schema. Invalid batch schemas go directly to budgeted individual checks. Unsupported triple boundaries leave the predicate and object unset.

Since version 1.31, the pipeline allows up to two additional generation rounds at the default recovery limit. Setting `RECOVERY_MAX_ATTEMPTS=0` disables retries.

Version 1.30 introduced platform-based provider selection for generation and verification. A nonblank `AI_PROVIDER` overrides both stages and takes precedence over `LLM_PROVIDER`. Leave both unset to use the YAML stage settings.

### Model registry

Implement:

```text
get_llm()
get_embedding_model()
get_verification_model()
get_reranker()
```

Changing a model must not require changes to:

- API routes;
- retrieval business logic;
- verification logic;
- LangGraph nodes;
- React components.

Record the active model/configuration version in each analysis.

---

## 7. LLM Providers + LangChain

Local-first by default: MLX on native Apple Silicon macOS, llama.cpp elsewhere;
Ollama and Gemini (opt-in `cloud` extra) are selectable providers. See
[Local LLM Engines](#local-llm-engines) for current model IDs, ports, and the
provider contract in `apps/api/config/models.yaml` (single source of truth).

The application-facing dependency must be:

```text
CiteLatch
 ↓
LangChain
 ↓
provider implementations (app/llm/providers/)
 ↓
MLX / llama.cpp / Ollama / Gemini API
```

Do not scatter direct provider SDK usage throughout the application; route all
generation through the provider layer and LangChain interfaces.

Every provider model ID must remain configurable in `models.yaml` and must be
verified before deployment.

---

## 8. MongoDB data architecture

MongoDB stores the application records. Use a local service or a managed deployment.

### Collections

```text
users
knowledge_bases
documents
analyses
claims
evidence
recovery_runs
trace_events
document_chunks
revoked_tokens
stream_tickets
failed_logins
```

### Data rules

- Do not store document binaries in MongoDB unless a justified bounded use case exists.
- Do not store Qdrant vectors in MongoDB.
- Store metadata, state, provenance, and references in MongoDB.
- Use ObjectIds/references for independently queried entities.
- Avoid unbounded arrays.
- Paginate trace/evidence/analysis lists.
- Create indexes for ownership, foreign keys, status, and time-based queries.
- Enforce authorization in backend services.

### Document metadata

Store:

```text
document_id
knowledge_base_id
filename
source_uri
content_hash
version
created_at
updated_at
effective_from
effective_until
supersedes_document_id
provenance_metadata
integrity_status
ingestion_status
qdrant_collection_version
embedding_model
embedding_dimension
```

---

## 9. Knowledge Ingestion

Pipeline:

```text
Upload
 ↓
Parse (+ per-page RapidOCR-ONNX fallback when native text < 50 chars;
       sub-0.5-confidence text dropped, failures fail open to native text)
 ↓
Normalize (paragraph breaks preserved) + zone
 ↓
Clean
 ↓
Extract metadata
 ↓
Chunk (selectable strategy: sliding_window default, semantic, progressive,
       layout_aware; tables chunked whole with zone=table)
 ↓
Embed (local BGE/ONNX, KB-pinned)
 ↓
Index in Qdrant (dense + sparse-text with server-side IDF)
 ↓
Persist provenance/metadata in MongoDB (incl. ocr_used/ocr_confidence)
```

Supported formats (8 + OCR fallback):

- PDF, DOCX, CSV, JSON, HTML, HTM, TXT, Markdown
- Scanned/image PDF pages via local RapidOCR-ONNX

Additional formats only when they provide clear value.

Each chunk must retain document/chunk provenance.

---

## 10. Retrieval

Implement modular retrieval:

```text
Query
 ├── Route (simple / temporal / comparison / complex — deterministic, no LLM)
 ├── Dense + Sparse/BM25 (client TF + server IDF) [×N sub-queries, merged]
 └── Metadata/Temporal filtering
       ↓
     Fusion/RRF (fusion_top_k enforced)
       ↓
   Optional Reranking (off by default; depth-capped)
       ↓
   Evidence Selection
```

Persist retrieval metadata sufficient for debugging:

- document/chunk ID
- retrieval method
- retrieval score
- fusion score
- rerank score
- selected/not selected

Do not assume hybrid retrieval is automatically better. Evaluation must determine the useful configuration.

---

## 11. Evidence Integrity

Analyze:

- provenance
- version
- temporal applicability
- source conflicts
- suspicious/prompt-injection-like content

Conflict example:

```text
Spec v3 → 30 days
Spec v4 → 45 days
```

If precedence is established, use the applicable source.

If precedence is not established:

```text
CONFLICT
 ↓
Expose conflict
 ↓
Avoid arbitrary selection
 ↓
Abstain if material to answer
```

Do not claim complete protection against poisoned/adversarial knowledge.

---

## 12. Generation

Generation must be grounded in selected evidence.

The prompt architecture must explicitly distinguish:

```text
SYSTEM INSTRUCTIONS
USER QUERY
RETRIEVED EVIDENCE = UNTRUSTED DATA
```

Retrieved documents must never automatically become instructions.

Generation must support structured output where appropriate.

Capture safe metadata:

- provider
- model
- config version
- latency
- token usage when available

Never fabricate unavailable token/cost information.

---

## 13. Claim Decomposition

Example:

```text
Answer:
"Tokens are valid for 45 days and revocation takes 7 seconds."

Claim 1:
Tokens are valid for 45 days.

Claim 2:
Processing takes 7 days.
```

Each claim receives a stable ID.

Claim states:

```text
SUPPORTED
CONTRADICTED
NEUTRAL
```

Generation pins each factual sentence to a `[Segment N]` marker for verification (refs to
unserved segments are stripped post-generation); the markers are internal plumbing and are
removed from the reader-facing answer at finalize, with the marker-bearing text retained in
`answer_cited` for audit and eval. NEUTRAL claims may earn one bounded targeted-retrieval
round each (claim text as query, ≤3 per analysis); CONTRADICTED claims are never
re-searched.

---

## 14. Claim Verification

For each claim:

```text
Claim
 ↓
Retrieve relevant evidence
 ↓
Evidence comparison
 ↓
Verification
 ↓
Status + supporting/contradicting evidence
```

Verification may combine:

- deterministic checks;
- semantic/NLI verification;
- provider-based structured verification. **Codex · R02 · 2026-12-16.** The verification node falls back to the generator when no separate model is provided. See [the fallback](../../apps/api/app/rag/agent/graph/nodes/verification.py#L152) and [synthetic routing evidence](../agent-handoff/p04-routing-readiness.md). Distinct routing alone says nothing about verifier accuracy.

No single LLM judgment is ground truth.

Citation correctness means:

```text
Does the cited evidence actually support the claim?
```

not merely:

```text
Does a citation exist?
```

---

## 15. Reliability Engine

Reliability must be explainable.

Possible signals:

- retrieval relevance;
- evidence coverage;
- claim support;
- contradiction rate;
- citation correctness;
- source integrity;
- temporal applicability;
- verification signal;
- recovery history.

Do not represent a heuristic score as a calibrated probability unless calibration has actually been performed.

Reliability output should contain:

```text
score
status
supporting_signals
risk_signals
decision
```

---

## 16. Failure Diagnosis

Minimum taxonomy:

```text
RETRIEVAL_FAILURE
 ├── MISSING_EVIDENCE
 ├── IRRELEVANT_RETRIEVAL
 ├── RANKING_FAILURE
 └── QUERY_FORMULATION_FAILURE

EVIDENCE_FAILURE
 ├── SOURCE_CONFLICT
 ├── OUTDATED_SOURCE
 ├── LOW_PROVENANCE
 └── SUSPICIOUS_KNOWLEDGE

GENERATION_FAILURE
 ├── UNSUPPORTED_CLAIM
 ├── CONTRADICTED_CLAIM
 ├── EVIDENCE_MISINTERPRETATION
 ├── OVERGENERALIZATION
 └── CITATION_MISMATCH

UNKNOWN_FAILURE
```

Diagnosis must be based on observed signals.

---

## 17. Adaptive Recovery

Recovery is the primary CiteLatch differentiator.

Strategies:

```text
QueryRewrite
ReRetrieve
Rerank
EvidenceExpansion
ConflictResolution
ClaimFiltering
ControlledRegeneration
Abstention
```

Examples:

```text
Missing evidence
 → query rewrite
 → re-retrieve
 → rerank
 → verify
```

```text
Unsupported claim
 → retrieve additional evidence
 → verify
 → regenerate/remove claim
```

```text
Source conflict
 → inspect version/time/provenance
 → resolve if justified
 → otherwise expose conflict/abstain
```

Recovery must use a bounded budget.

Never allow infinite loops.

---

## 18. LangGraph Workflow

Use LangGraph for stateful recovery and Agentic-RAG.

```text
START
 ↓
RETRIEVE
 ↓
RERANK
 ↓
GENERATE
 ↓
VERIFY
 ↓
DIAGNOSE
 ├── TRUSTED → ANSWER
 ├── RETRIEVAL_FAILURE → RECOVER_RETRIEVAL
 ├── EVIDENCE_FAILURE → RESOLVE_EVIDENCE
 ├── GENERATION_FAILURE → RECOVER_GENERATION
 └── HIGH_RISK → ABSTAIN
 ↓
REVERIFY
 ↓
ANSWER / ABSTAIN
```

State should contain only workflow data:

```text
query
knowledge_base_id
retrieval_results
evidence
answer
claims
verification
integrity
diagnosis
recovery_attempts
reliability
final_decision
```

Never place secrets in graph state.

Do not use LangGraph for ordinary CRUD or deterministic helper functions.

---

## 19. Agentic-RAG

Support optional complex-query mode:

```text
Query
 ↓
Planner
 ↓
Retrieve
 ↓
Reason
 ↓
Need more evidence?
 ├── Yes → refine → retrieve
 └── No
 ↓
Verify
 ↓
Answer / Recover / Abstain
```

Intermediate evidence and reliability state must remain inspectable.

Do not build a multi-agent swarm.

---

## 20. Authentication & Authorization

Implement:

- registration;
- login;
- JWT authentication;
- protected routes;
- secure password hashing;
- current-user endpoint;
- logout/session strategy appropriate to implementation.

Every resource access must verify authorization server-side.

Prevent:

- IDOR;
- cross-user knowledge-base access;
- cross-user trace access;
- cross-user document access.

---

## 21. AI Security

Treat all external content as untrusted.

Threats:

- prompt injection;
- indirect prompt injection;
- malicious documents;
- data leakage;
- secret leakage;
- denial-of-wallet;
- excessive tool use;
- oversized inputs;
- unsafe generated tool arguments.

If tools exist:

```text
LLM
 ↓
Structured request
 ↓
Schema validation
 ↓
Authorization
 ↓
Policy check
 ↓
Executor
```

Never allow:

```text
LLM → shell
LLM → arbitrary code
LLM → unrestricted database operation
```

---

## 22. API

Use:

```text
/api/v1/auth/*
/api/v1/knowledge-bases/*
/api/v1/documents/*
/api/v1/analyses/*
/api/v1/claims/*
/api/v1/evidence/*
/api/v1/traces/*
/api/v1/conflicts/*
/api/v1/models/*
```

Representative endpoints:

```text
POST /api/v1/auth/register
POST /api/v1/auth/login
POST /api/v1/auth/logout
GET  /api/v1/auth/me

GET  /api/v1/knowledge-bases
POST /api/v1/knowledge-bases
POST /api/v1/knowledge-bases/{id}/snapshots                    # → 201
POST /api/v1/knowledge-bases/{id}/rollback/{snapshot_id}       # → 200, returns NEW live id

POST /api/v1/knowledge-bases/{id}/documents

POST /api/v1/analyses
GET  /api/v1/analyses/{id}
GET  /api/v1/analyses/{id}/claims
GET  /api/v1/analyses/{id}/evidence
GET  /api/v1/analyses/{id}/trace
GET  /api/v1/analyses/{id}/detail
GET  /api/v1/analyses/{id}/export
POST /api/v1/analyses/{id}/stream-ticket
GET  /api/v1/analyses/{id}/stream?ticket=...
GET  /api/v1/models/providers
POST /api/v1/models/gemini/check

GET  /api/v1/health                  # public, minimal (load balancers)
GET  /api/v1/health/ready            # public, 503 for degraded storage
GET  /api/v1/metrics                 # authenticated outside development
GET  /api/v1/health/detailed         # authed: services, models, hardware
```

Routes must remain thin.

---

## 23. Live Execution Trace

Use SSE.

Events:

```text
analysis.started
retrieval.started
retrieval.routed
retrieval.completed
retrieval.self_heal_batch
reranking.completed
generation.started
generation.completed
claims.extracted
verification.completed
integrity.completed
diagnosis.completed
recovery.started
recovery.completed
reverification.completed
analysis.completed
analysis.abstained
analysis.failed
```

Persist authoritative trace events in MongoDB.

If SSE disconnects, the frontend must recover state from the persisted trace API.

---

## 24. Frontend Product UX

The UI must look like an **AI reliability workbench**, not a ChatGPT clone.

Pages:

```text
/
login
register
dashboard
playground
knowledge-bases
evidence
claims
conflicts
documents/:id
settings
traces/:id
```

### Playground

Show:

```text
Query
 ↓
Retrieval
 ↓
Evidence
 ↓
Answer
 ↓
Claims
 ↓
Verification
 ↓
Reliability
 ↓
Diagnosis
 ↓
Recovery
 ↓
Final Decision
```

### Important components

```text
ReliabilityBadge
ClaimInspector
EvidenceViewer
EvidenceGraph
RetrievalTrace
RecoveryTimeline
ConflictViewer
SourceProvenance
ModelConfiguration
ExecutionTrace
```

Supported/contradicted/neutral states must be visually distinct.

---

## 25. Experiments

The following comparisons are proposed protocol arms. The shipped application uses local evaluation reports. It has no experiments page or registered experiments API.

```text
Baseline RAG
Hybrid RAG
Hybrid + Reranking
Verified RAG
CiteLatch + Adaptive Recovery
```

Possible metrics:

- retrieval hit/recall;
- evidence coverage;
- claim support;
- contradiction rate;
- citation correctness;
- recovery success;
- abstention behavior;
- latency;
- token/model cost where available.

Include ablations:

```text
Dense vs Hybrid
Hybrid vs Hybrid + Reranking
Verification off/on
Recovery off/on
Integrity logic off/on
```

Use the [frozen 27-question baseline](../../apps/api/tests/eval/datasets/baseline_v1.jsonl) with all seven fixture documents. Follow the [run procedure](../evaluation/methodology.md). Store raw output locally and document the run revision, denominators and exclusions for any shared summary.

---

## 26. Observability & Cost

Track:

- request/analysis ID;
- stage;
- latency;
- model;
- retrieval attempts;
- recovery attempts;
- token usage where available;
- errors.

Cost controls:

- bounded retries;
- bounded recovery;
- maximum context;
- rate limiting;
- timeout;
- configurable model;
- optional reranking;
- caching only where safe.

Prefer the cheapest strategy capable of addressing the diagnosed failure.

---

## 27. Testing

Testing is required for engineering quality but is not the product focus.

Prioritize:

### Unit

- reliability scoring;
- recovery policy;
- claim logic;
- temporal logic;
- conflict logic;
- configuration validation;
- authorization.

### Integration

- ingestion;
- MongoDB;
- Qdrant;
- retrieval;
- generation;
- verification;
- recovery;
- SSE.

### Security

- IDOR;
- authorization;
- prompt injection;
- malicious uploads;
- secret leakage;
- rate limiting.

---

## 28. Deployment

Target:

```text
GitHub
  ↓
React hosting
  ↓
FastAPI hosting
  ↓
MongoDB Atlas
  +
Qdrant Cloud
  +
Gemini API
```

The application must not depend on local-only infrastructure.

Create:

```text
docs/deployment/README.md
```

Document:

- environment variables;
- local development;
- MongoDB Atlas;
- Qdrant Cloud;
- Gemini;
- CORS;
- frontend deployment;
- backend deployment;
- health checks;
- indexing/re-indexing;
- troubleshooting.

Verify provider free-tier constraints at deployment time.

---

## 29. Docker & Local Development

Provide:

```text
docker-compose.yml
```

for local development where useful.

Local architecture may be:

```text
React
+
FastAPI
+
local Qdrant
+
MongoDB Atlas
+
Gemini API
```

Do not require Kubernetes.

Do not require a GPU.

Do not require an always-on worker fleet for MVP.

---

## 30. CI/CD

GitHub Actions:

```text
ci.yml
security.yml
```

CI should run:

- frontend lint;
- frontend build;
- backend lint;
- backend tests;
- configuration validation.

Security workflow should perform practical dependency/security checks.

Do not add CI tools purely for appearance.

---

## 31. Development Phases

### Phase 0 — Architecture

- inspect repository;
- validate architecture;
- record decisions.

### Phase 1 — Foundation

- monorepo;
- configuration;
- Docker;
- CI;
- documentation skeleton.

### Phase 2 — Frontend

- React shell;
- routes;
- design system;
- API client.

### Phase 3 — Backend

- FastAPI;
- MongoDB Atlas;
- health;
- configuration.

### Phase 4 — Security

- authentication;
- authorization;
- secrets;
- rate limiting.

### Phase 5 — Ingestion

- document processing;
- metadata;
- Qdrant indexing.

### Phase 6 — Baseline RAG

- LangChain;
- Gemini;
- retrieval;
- generation.

### Phase 7 — Verification

- claims;
- evidence matching;
- verification;
- citations.

### Phase 8 — Integrity

- provenance;
- temporal validity;
- conflicts;
- suspicious content.

### Phase 9 — Recovery

- diagnosis;
- LangGraph;
- adaptive recovery;
- abstention.

### Phase 10 — Observability

- traces;
- SSE;
- recovery timeline.

### Phase 11 — Evaluation

- datasets;
- baselines;
- ablations;
- experiment UI.

### Phase 12 — Production

- security hardening;
- cost controls;
- deployment;
- documentation;
- GitHub polish.

After every phase:

```text
Implement
 ↓
Run checks
 ↓
Inspect failures
 ↓
Fix
 ↓
Review architecture/security
 ↓
Update docs
 ↓
Commit-ready state
```

---

## 32. Failure Handling

Explicitly handle:

- Gemini unavailable;
- Gemini rate limits;
- Qdrant unavailable;
- MongoDB unavailable;
- SSE disconnect;
- duplicate requests;
- stale embeddings;
- ingestion failure;
- malicious documents;
- prompt injection;
- conflicting sources;
- unsupported claims;
- infinite recovery;
- oversized context;
- cost explosion;
- unauthorized resource access.

Never expose raw stack traces to users.

---

## 33. Documentation

Maintain:

```text
README.md
CONTRIBUTING.md
SECURITY.md

docs/
├── architecture/
├── security/
├── deployment/
└── evaluation/
```

Architecture decision log must explain material deviations from this specification.

Threat model:

```text
Asset
Threat
Attack Vector
Impact
Likelihood
Mitigation
Residual Risk
```

---

## 34. Scope Boundaries

Do NOT add for MVP:

- blockchain provenance;
- multi-agent swarm;
- custom foundation-model training;
- mandatory fine-tuning;
- Kubernetes;
- Kafka;
- Redis without a demonstrated requirement;
- Celery without a demonstrated background-work requirement;
- arbitrary code execution;
- generic AI testing platform.

Only add advanced infrastructure when a real requirement appears.

---

## 35. Acceptance Criteria

The MVP is complete only when a user can:

1. register/login;
2. create a knowledge base;
3. upload supported documents;
4. inspect document metadata/provenance;
5. ask a question;
6. retrieve evidence;
7. generate a provider-backed answer through LangChain (local MLX/llama.cpp by default; Gemini opt-in);
8. inspect claims;
9. inspect claim-level evidence;
10. see verification states;
11. detect material source conflicts;
12. diagnose reliability failures;
13. trigger bounded adaptive recovery;
14. re-verify the recovered answer;
15. receive a grounded answer or abstention;
16. inspect execution traces;
17. see live SSE progress;
18. inspect evidence provenance;
19. compare experiments;
20. run the system using MongoDB (Atlas or local) and Qdrant (embedded `local`, server, or cloud);
21. deploy frontend/backend without changing application architecture.

---

## 36. Final Quality Gate

Before declaring completion:

```text
ARCHITECTURE
[ ] LangChain is the AI abstraction
[ ] LangGraph is stateful orchestration
[ ] Local provider (MLX/llama.cpp) is the configured default; Gemini is opt-in
[ ] Qdrant is retrieval infrastructure
[ ] MongoDB Atlas is persistence
[ ] CiteLatch logic is independently implemented

CONFIGURATION
[ ] no scattered model IDs
[ ] centralized models.yaml
[ ] secrets only in environment
[ ] embedding configuration versioned
[ ] configuration recorded per analysis

AI
[ ] retrieval works
[ ] claim verification works
[ ] provenance works
[ ] conflict handling works
[ ] diagnosis works
[ ] recovery works
[ ] abstention works

SECURITY
[ ] authentication
[ ] authorization
[ ] IDOR protection
[ ] prompt injection defenses
[ ] rate limits
[ ] secret protection
[ ] bounded AI execution

OPERATIONS
[ ] structured logs
[ ] traces
[ ] SSE recovery
[ ] timeouts
[ ] retry limits
[ ] cost controls

DELIVERY
[ ] GitHub-ready
[ ] Docker
[ ] CI
[ ] documentation
[ ] MongoDB Atlas
[ ] Qdrant Cloud
[ ] Gemini
[ ] deployment-ready
```

---

## 37. Design Statement

The final product should communicate this engineering story:

```text
CiteLatch does not merely ask an LLM for an answer.

It asks:

1. Did we retrieve the right evidence?
2. Is that evidence applicable and trustworthy enough?
3. Does every important claim have support?
4. Did the model introduce unsupported information?
5. What failed?
6. Can the system recover intelligently?
7. If recovery fails, can it abstain safely?
8. Can an engineer inspect exactly why the system made that decision?
```

That is the core of CiteLatch.
