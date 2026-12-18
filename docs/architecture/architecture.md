# How CiteLatch handles a question

A question starts in the [Playground](../../apps/web/src/pages/PlaygroundPage.jsx). The [HTTP client](../../apps/web/src/lib/httpClient.js) sends the selected knowledge base, question and provider settings to the [analyses API](../../apps/api/app/api/v1/analyses.py). The backend stores the run and records events as the analysis progresses.

## Overview

```text
Document → parse and split → local ONNX embeddings + sparse terms → Qdrant
                  └────────→ document metadata and canonical text → MongoDB

Question → route → retrieve → generate → verify → finish
                    ↑                      │
                    └────── recovery ──────┘
```

## Component map

| Component | Responsibility |
|---|---|
| [Web app](../../apps/web/src/App.jsx) | Routes, authentication, knowledge bases, analysis and inspection views |
| [API router](../../apps/api/app/api/router.py) | Versioned HTTP endpoints, including health, model discovery and internal services |
| [Ingestion](../../apps/api/app/rag/ingestion/pipeline.py) | Extract text, create chunks and keep source references for later checks |
| [Retrieval](../../apps/api/app/rag/retrieval/retriever.py) | Combine dense and sparse results, apply time filters and optionally rerank |
| [Model registry](../../apps/api/app/llm/model_registry.py) | Resolve model clients using the [provider policy](../../README.md#supported-llm-providers) |
| [Workflow](../../apps/api/app/rag/agent/graph/build.py) | Coordinate retrieval, generation, verification and bounded recovery |
| [Services](../../apps/api/app/services/) | Enforce ownership, persist results and stream progress |

## Model Context Protocol

The [MCP server](../../apps/api/app/mcp/server.py) uses JSON-RPC over standard input and output. It advertises knowledge base search, claim verification, knowledge base listing, local chat and status tools. Tavily search requires the optional cloud dependency and credentials. Review the [security controls](../security/security-controls.md) before connecting an external agent.

## Analysis workflow

1. The [router](../../apps/api/app/rag/agent/router.py) classifies the question without a model call. For multi-part questions it can run several searches and merge successful results.
2. Each hybrid search needs both retrieval paths to return successfully. An empty result differs from an outage. The optional cross-encoder ranks passages by relevance.
3. [Generation](../../apps/api/app/rag/generation/) fits selected passages into the model context. A high-ranked passage may still be absent from the final prompt.
4. [Verification](../../apps/api/app/rag/verification/pipeline/orchestrator.py) checks claims. The generator and verifier may use the same model. The [verdict](../../apps/api/app/rag/verification/verdict.py) is a diagnostic signal.
5. The [recovery node](../../apps/api/app/rag/agent/graph/nodes/recovery.py) can rewrite the query, widen retrieval or regenerate within the available budget. Review the final status and diagnosis before treating a refusal as a successful outcome.

## What the browser shows

The [stream hook](../../apps/web/src/hooks/useAnalysisStream.js) uses a short-lived ticket for server-sent events. Compare the [dashboard](../../README.md#read-the-dashboard) with a single run’s trace, claims and evidence. The presence of an evidence record alone cannot establish that the model cited it correctly.

## Storage and source integrity

[MongoDB collections](../../apps/api/app/persistence/mongodb/collections.py) store user and session records, documents, chunks, analyses, claims, evidence and traces. [Qdrant](../../apps/api/app/persistence/qdrant/__init__.py) keeps a collection per knowledge base. Preserve both stores when planning a restore. See [re-indexing](../deployment/README.md#indexing-and-recovery) for incompatible collections.

For details, read the [retrieval reference](rag-architecture.md), [worked examples](rag-deep-dive.md) and [application evaluation](../evaluation/methodology.md).
