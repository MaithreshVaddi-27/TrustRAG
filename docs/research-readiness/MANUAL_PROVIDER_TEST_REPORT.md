# Manual Provider & End-to-End Test Report

> **Date:** 2026-12-09  
> **Host:** macOS Darwin `arm64` (Apple M2, 8.0 GB unified memory, `tier: lean_accelerated`, MPS available)  
> **Branch:** `feature/trustrag-refined` · **HEAD:** `6582f22`

---

## 1. Core Stack & Ingestion Verification

Started via `apps/api/.venv/bin/python scripts/serve.py serve --skip-ollama`:
- **MongoDB (`127.0.0.1:27017`):** Started (`pid 44698`); `/api/v1/health/ready` → `200 {'services': {'mongodb': 'ok', 'qdrant': 'ok'}}`.
- **FastAPI Backend (`127.0.0.1:8000`):** Started (`pid 44701`); `/api/v1/health` → `200 ok`.
- **Vite Frontend (`127.0.0.1:5173`):** Started (`pid 44704`); `GET http://127.0.0.1:5173` → `200` (2,878 bytes).
- **Auth & KB/Document Ingestion:**
  - `POST /api/v1/auth/register` → `201`, `POST /api/v1/auth/login` → `200`, `GET /api/v1/auth/me` → `200`.
  - `POST /api/v1/knowledge-bases` → `201`.
  - `POST /api/v1/knowledge-bases/{kb_id}/documents` (`trustrag_verify_policy.txt`, 521 bytes) → `201`; background ingestion reached `completed` with `2` chunks (`GET /api/v1/documents/{doc_id}/chunks` → `200`, count `2`).
- **Offline Provider Error Path:**
  - With `mlx_lm.server` stopped, `POST /api/v1/analyses` (`llm_provider="mlx"`) returned **`503 LLM_UNAVAILABLE`** with actionable startup instructions.

---

## 2. Individual Local LLM Provider Results (One at a Time)

### 2.1 MLX (`mlx_lm.server`, port `8080`)
- **Launch:** `mlx_lm.server --model mlx-community/Llama-3.2-1B-Instruct-4bit --port 8080`
- **Provider Discovery (`GET /api/v1/models/providers`):** `200`, `mlx.connected = True`, 8 cached MLX models listed.
- **Direct Inference (`POST /v1/chat/completions`):** `200` → `Pong`.
- **End-to-End RAG Workflow (`POST /api/v1/analyses`):**
  - `create_analysis` → `201`, `stream-ticket` → `201`.
  - Final status: **`completed`** in **`24.09s`**; `reliability: {'score': 1.0, 'status': 'TRUSTED'}`; `diagnosis: {'type': 'NONE', 'failures': []}`.
  - `claims` → `200` (**3 claims**), `evidence` → `200` (**2 items**), `trace` → `200`.
- **Error Handling (Bad Model):** `mlx-community/NonExistent-4bit` → **`422 VALIDATION_ERROR`** (`Model is not enabled for provider 'mlx'`).
- **Cleanup:** Stopped `mlx_lm.server` before starting `llama-server`.

### 2.2 llama.cpp (`llama-server` router mode, port `9931`)
- **Launch:** `bash scripts/servers/start_local_llm.sh` (router mode; 4 cached GGUF models discovered)
- **Provider Discovery (`GET /api/v1/models/providers`):** `200`, `llama_cpp.connected = True`.
- **Direct Inference (`POST /v1/chat/completions`, `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M`):** `200` → `Pong! Pong!`.
- **End-to-End RAG Workflow (`POST /api/v1/analyses`) + SSE Stream:**
  - `create_analysis` → `201`, `stream-ticket` → `201`.
  - SSE stream (`GET /api/v1/analyses/{id}/stream?ticket=...`): received live `retrieval.completed` event (`latency_ms: 19`).
  - Final status: **`abstained`** in **`5.12s`**; `reliability: {'score': 0.5, 'status': 'UNCERTAIN'}`; `diagnosis: {'type': 'LOW_COVERAGE', 'failures': ['Only 1/2 claims supported by evidence']}`.
  - `claims` → `200` (**2 claims**), `evidence` → `200` (**4 items**), `trace` → `200`.
- **Error Handling (Bad Model):** `non-existent-gguf-model` → **`422 VALIDATION_ERROR`** (`Model is not enabled for provider 'llama_cpp'`).
- **Cleanup:** Stopped `llama-server` before starting Ollama.

### 2.3 Ollama (`ollama serve`, port `11434`)
- **Launch:** `ollama serve` (installed models: `qwen3:1.7b`, `gemma3:1b`)
- **Provider Discovery (`GET /api/v1/models/providers`):** `200`, `ollama.connected = True`.
- **Direct Inference (`POST /api/generate`, `gemma3:1b`):** `200` → `Pong`.
- **End-to-End RAG Workflow (`POST /api/v1/analyses`) + SSE Stream:**
  - `create_analysis` → `201`, `stream-ticket` → `201`.
  - SSE stream: received live `generation.completed` event (`latency_ms: 1259`).
  - Final status: **`abstained`** in **`3.31s`**; `reliability: {'score': 0.0, 'status': 'FAILED'}`; `diagnosis: {'type': 'RETRIEVAL_FAILURE', 'failures': ['No claims extracted for verification']}`.
  - `claims` → `200` (**0 claims**), `evidence` → `200` (**2 items**), `trace` → `200`.
- **Error Handling (Bad Model):** `nonexistent:1b` → **`422 VALIDATION_ERROR`** (`Model is not enabled for provider 'ollama'`).
- **Resource & Data Cleanup:** `POST /api/v1/models/memory/trim` → `200`, `DELETE /api/v1/documents/{id}` → `204`, `DELETE /api/v1/knowledge-bases/{id}` → `204`. Stopped `ollama serve` and `serve.py`; all ports confirmed closed.
