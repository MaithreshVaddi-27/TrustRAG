# Retrieval and verification reference

Use the [system map](architecture.md) to find the service that owns a request. This page follows the evidence inside a single analysis. The [deep dive](rag-deep-dive.md) explains the scoring and chunking choices in more detail.

## RAG pipeline flow

The [graph](../../apps/api/app/rag/agent/graph/build.py) has four nodes. Retrieval feeds generation, then verification. The graph can end after verification or enter recovery. Recovery can stop or return to retrieval. The [state definition](../../apps/api/app/rag/agent/graph/state.py) records what passes between them.

### Ingestion

Pipeline (`app/rag/ingestion/pipeline.py`) stages:

1. **Parse** — file type handler extracts raw text (PDF, DOCX, CSV, JSON, HTML, HTM, TXT, MD; scanned pages via RapidOCR-ONNX fallback)
2. **Chunk** — word-snapping windows; configurable `chunk_size` (default 512) and `chunk_overlap` (default 64); selectable `chunking_strategy`
3. **Embed** — per-chunk: dense vector (local BGE, ONNX Runtime, torch-free) + BM25-style sparse weights
4. **Index** — upsert points to Qdrant collection `kb_{kb_id}`
5. **Status update** — write `completed` / `failed` to MongoDB document record

A per-event-loop `Semaphore(1)` serializes ingestion jobs so concurrent uploads cannot starve the local embedding model.

---

### Query Processing

Router (`app/rag/agent/router.py`) applies deterministic regex rules before any retrieval:

| Route | Trigger | Behavior |
|---|---|---|
| SIMPLE | Default; unsplittable input falls back here | Single-pass hybrid retrieval |
| TEMPORAL | Date, year or time expression | One search using midnight UTC for `YYYY-MM-DD`, July 1 for a year alone, or the current time without a usable date |
| COMPARISON | Markers (`vs`, `versus`, `compare`, "differences between") | Fan-out to sub-queries (≤2× base), merged via RRF |
| COMPLEX | Multi-`?` input | Deterministic per-question split, capped at `max_sub_queries: 3` |

The [router](../../apps/api/app/rag/agent/router.py) keeps successful subqueries when others fail. If every subquery fails, it raises an outage. Within a single [hybrid search](../../apps/api/app/rag/retrieval/retriever.py), either retrieval branch timing out fails the search.

The request’s `reference_time` takes precedence. Otherwise the temporal route uses the first year or calendar date in the original question. A search rewrite cannot change that choice. Invalid calendar dates supply no time override. For questions about a document named after a year, set `reference_time` explicitly when the intended date differs.

The filter checks the document’s stored `effective_from` and `effective_until` values. Dates in the document text alone do not trigger filtering. The prompts ask the model to preserve dates and conditions, correct false premises with cited facts and abstain on unresolved conflicts.

### Retrieval

Retriever (`app/rag/retrieval/retriever.py`):

1. **Dense path** — embed query via local ONNX BGE (bounded query-vector LRU), Qdrant `search` with cosine similarity
2. **Sparse path** — BM25-style client TF saturation + Qdrant server-side IDF (`Modifier.IDF`); `sparse_top_k` defaults to `20`; set it to `0` to disable this leg
3. **Reciprocal Rank Fusion** — merge ranked lists: `score = Σ 1/(k + rank_i)` with `rrf_k: 60`, `fusion_top_k: 20` enforced
4. **Optional cross-encoder reranking** — ONNX int8 CrossEncoder on fused candidates (batched, early termination on confident heads, RRF fallback; no result cache); depth cap `top_k: 20`

Per-branch (45 s) + hybrid (60 s) timeouts bound hung branches; either branch failing
is a hard `RetrievalOutageError`, never silent partial evidence.

---

### Generation

The [context builder](../../apps/api/app/rag/generation/context.py) prepares evidence segments within a budget. The [generator](../../apps/api/app/rag/generation/generator.py) requests an answer grounded in those passages. An answer can omit citation markers. Inspect the served segments, saved audit form and reader-facing text separately.

### Verification

The [orchestrator](../../apps/api/app/rag/verification/pipeline/orchestrator.py) can combine decomposition and verification for eligible models. Small and reasoning models take separate steps. Claims can be supported, contradicted or neutral. The [verdict calculation](../../apps/api/app/rag/verification/verdict.py) uses configured coverage and contradiction thresholds. A high score cannot prove a source is correct or that every part of a long draft was checked.

### Adaptive Recovery

The [recovery node](../../apps/api/app/rag/agent/graph/nodes/recovery.py) allows up to `max_recovery_attempts` retries after the initial generation. A passing verdict, exhausted budget or unusable strategy ends the loop early.

| Strategy | Behavior |
|---|---|
| `query_rewrite` | LLM expands acronyms and terms targeting missing claims; sanitized before reuse |
| `re_retrieve` | Widens search parameters (more candidates); downgraded to `regenerate` if evidence already sufficient |
| `regenerate` | Retries generation on existing chunks without new retrieval |

## Configuration and operation

Use the [model policy](../../apps/api/config/models.yaml) for retrieval depth, recovery limits and verification settings. Consult the [storage guide](../deployment/README.md#indexing-and-recovery) before changing chunk boundaries or collection formats.

When investigating an unexpected abstention, check the ranked hits, served segments, draft, extracted claims and final diagnosis in that order. The [December 18 report](../engineering/backend-model-readiness-2026-12-18.md) identifies examples with high retrieval recall and extra abstentions.
