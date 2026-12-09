# Local LLM Provider Comparison Report

> **Date:** 2026-12-09 · **Host:** Apple M2, 8.0 GB unified memory (`mps`, `lean_accelerated`)  
> **Branch:** `feature/trustrag-refined` · **HEAD:** `6582f22`

---

## 1. Test Protocol & Identical Corpus/Config

All three local providers were tested **one at a time** against the same running backend (`127.0.0.1:8000`), MongoDB (`27017`), embedded Qdrant, ONNX BGE-small (`BAAI/bge-small-en-v1.5`, 384-d), and identical KB/document (`trustrag_verify_policy.txt`, 521 bytes, `2` chunks) and query:
> *"What database and embedding model does TrustRAG use according to the policy document?"*

Thresholds in [`apps/api/config/models.yaml`](../../apps/api/config/models.yaml#L254-L256): `minimum_evidence_coverage = 0.80`, `maximum_contradiction_rate = 0.20`, `abstain_below = 0.50`, `temperature = 0.0`, `num_ctx = 4096`.

---

## 2. Side-by-Side Comparison

| Metric / Check | MLX (`mlx_lm.server`) | llama.cpp (`llama-server`) | Ollama (`ollama serve`) |
|---|---|---|---|
| **Port & Client Class** | `:8080` · `ChatLlamaCppClient` (via `mlx.py` shim) | `:9931` (router mode) · `ChatLlamaCppClient` | `:11434` · `ChatOllamaClient` |
| **Model Tested** | `mlx-community/Llama-3.2-1B-Instruct-4bit` | `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` | `gemma3:1b` |
| **Provider Discovery (`/providers`)** | `200`, `connected: True` | `200`, `connected: True` | `200`, `connected: True` |
| **Direct Inference** | `200` (`Pong`) | `200` (`Pong! Pong!`) | `200` (`Pong`) |
| **SSE Streaming** | `stream-ticket` `201` | `stream-ticket` `201`, `retrieval.completed` (`19ms`) | `stream-ticket` `201`, `generation.completed` (`1259ms`) |
| **E2E Elapsed Time** | `24.09s` | `5.12s` | `3.31s` |
| **Evidence Chunks Retrieved** | `2` | `4` (initial + recovery) | `2` |
| **Claims Extracted / Supported** | `3` extracted / `3` supported | `2` extracted / `1` supported | `0` extracted |
| **Final Status & Reliability** | `completed` · `TRUSTED` (`1.0`) | `abstained` · `UNCERTAIN` (`0.5`) | `abstained` · `FAILED` (`0.0`) |
| **Diagnosis** | `NONE` | `LOW_COVERAGE` (`Only 1/2 claims supported`) | `RETRIEVAL_FAILURE` (`No claims extracted`) |
| **Bad-Model Error Handling** | `422 VALIDATION_ERROR` | `422 VALIDATION_ERROR` | `422 VALIDATION_ERROR` |
| **Offline Server Error Handling** | `503 LLM_UNAVAILABLE` | `503 LLM_UNAVAILABLE` (verified via unit/client) | `503 LLM_UNAVAILABLE` (verified via unit/client) |

---

## 3. Assessment

- **Protocol & Integration:** All three providers integrate cleanly with `model_registry.py`, `providers/capabilities.py`, SSE streaming, and error boundaries (`422` for unallowlisted models, `503` when unreachable).
- **Root Cause of Outcome Differences:** Differences are **model-size / structured-output capability differences** among 1B-class models under strict `0.80` coverage gating — not provider transport bugs. `gemma3:1b` (Ollama) failed claim decomposition (`0` claims extracted), triggering a misleading `RETRIEVAL_FAILURE` label even though 2 evidence chunks were retrieved (tracked in `REMAINING_ISSUES_ANALYSIS.md` §1.2).
