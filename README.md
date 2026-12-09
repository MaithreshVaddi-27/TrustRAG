# TrustRAG — Local-First RAG Reliability Workbench

TrustRAG lets you ask questions about your documents and inspect the evidence behind each answer. It decomposes drafts into atomic claims, verifies them against retrieved passages via NLI, and uses SHA-256 hashes to audit source integrity. When evidence is missing or contradicted, the pipeline either runs a bounded recovery loop or abstains safely.

![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)
![Python 3.11–3.12](https://img.shields.io/badge/python-3.11--3.12-blue.svg)
![Node 22+](https://img.shields.io/badge/node-22%2B-339933.svg)
![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688.svg)
![React 18](https://img.shields.io/badge/frontend-React%2018-61dafb.svg)
![Docker](https://img.shields.io/badge/deploy-Docker-2496ED.svg)

**Repository:** <https://github.com/MaithreshVaddi-27/TrustRAG> · **Version:** 0.1.0 · **License:** MIT ([LICENSE](LICENSE))

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [OS Compatibility](#os-compatibility)
- [Installation](#installation)
  - [2a. macOS](#2a-macos)
  - [2b. Linux and WSL2](#2b-linux-and-wsl2)
  - [2c. Windows (PowerShell)](#2c-windows-powershell)
  - [2d. Docker Compose](#2d-docker-compose)
  - [Stack launcher and shutdown](#stack-launcher-and-shutdown)
- [Configuration](#configuration)
- [Supported LLM Providers](#supported-llm-providers)
- [Usage](#usage)
- [API Reference](#api-reference)
- [Testing & Quality Gates](#testing--quality-gates)
- [Security](#security)
- [Documentation](#documentation)

---

## Overview

Standard RAG pipelines fail silently—producing confident-sounding answers with fabricated or unsupported facts. TrustRAG closes that gap with an 8-stage pipeline:

```text
Query → Route → Retrieve (hybrid) → Generate (grounded) → Decompose
      → Verify (NLI) → Audit (SHA-256) → Recover or Answer / Abstain
```

1. **Route** — deterministic query classification (no LLM call).
2. **Retrieve** — dense ONNX vectors (`BAAI/bge-small-en-v1.5`, 384-d) + BM25 sparse + RRF fusion, with optional ONNX cross-encoder reranking.
3. **Generate** — LLM answers strictly from retrieved chunks, pinning factual sentences to source segments.
4. **Decompose** — splits the draft answer into atomic, checkable claims.
5. **Verify** — judges each claim `SUPPORTED`, `CONTRADICTED`, or `NEUTRAL`.
6. **Audit** — SHA-256 tamper detection and temporal validity checks on sources.
7. **Recover** — budget-aware LangGraph self-heal loop (rewrite → re-retrieve → regenerate, ≤2 attempts).
8. **Answer or Abstain** — returns the grounded answer with reliability score, or refuses to guess.

The default stack runs **100% locally** (MLX on native Apple Silicon macOS, llama.cpp elsewhere, embedded Qdrant, local ONNX embeddings, and MongoDB) with zero API keys required. Cloud extras (`gemini`, `tavily`) are opt-in.

---

## Features

| Area | Highlights |
|------|------------|
| **Verification** | 8-stage pipeline: route → retrieve → rerank → generate → decompose → verify → audit → recover |
| **Retrieval** | Hybrid dense + BM25 with server-side IDF and RRF fusion; deterministic router; 4 chunking strategies |
| **Ingestion** | PDF, DOCX, CSV, JSON, HTML, TXT, MD + RapidOCR fallback for scanned pages |
| **Reliability** | LangGraph self-heal loop with token/latency budgets; safe abstention; conflict detection |
| **Auth & Security** | JWT (HS256, `iss`/`aud`), bcrypt, JTI revocation, login lockout, rate limits, SSRF & injection guards |
| **Integrations** | MCP server (JSON-RPC 2.0) for Claude Desktop / Cursor / Windsurf; SSE live-progress streaming |
| **Workbench UI** | Obsidian / Chrome Silver / Laser Crimson design system; NLI claim triples & SHA-256 evidence viewers |
| **Efficiency** | Torch-free ONNX embeddings & int8 reranker; KV cache quantization (`q8_0`); Metal/CUDA auto-detection |
| **Ops** | KB snapshots + rollback; Prometheus `/api/v1/metrics`; cross-platform `scripts/serve.py` & `scripts/serve.ps1` |

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Frontend** | React 18, Vite 6, Tailwind CSS 3, TanStack Query 5, React Router 7 |
| **Backend** | FastAPI 0.115, Python 3.11–3.12, Pydantic v2, LangGraph, LangChain |
| **LLM** | MLX (`mlx-lm`) on Apple Silicon · llama.cpp (`llama-server`) · Ollama · Gemini (`cloud` extra) |
| **Embeddings & Reranker** | `BAAI/bge-small-en-v1.5` & `ms-marco-MiniLM-L-6-v2` via ONNX Runtime (torch-free) |
| **Storage** | Qdrant (embedded `local` or server) + MongoDB 7+ (async `motor`) |
| **Quality Gates** | Ruff, mypy ratchet, pytest, ESLint, Vitest, Playwright, k6, token-drift & port-sync checks |

---

## Project Structure

```text
TrustRAG/
├── apps/
│   ├── api/                    # FastAPI backend (Python 3.11–3.12)
│   │   ├── app/
│   │   │   ├── api/v1/         # REST routers, Pydantic v2 schemas, auth deps
│   │   │   ├── rag/            # embedding/, retrieval/, ingestion/, generation/, verification/, agent/
│   │   │   ├── llm/            # providers/ (mlx, llama_cpp, ollama, gemini), model_registry.py, onnx_embeddings.py
│   │   │   ├── mcp/            # JSON-RPC 2.0 MCP tool server
│   │   │   ├── config/         # settings, model_config, YAML loader
│   │   │   ├── persistence/    # MongoDB & Qdrant clients
│   │   │   ├── observability/  # structured logging, Prometheus metrics, optional tracing
│   │   │   ├── security/       # JWT, bcrypt, SSRF, exceptions
│   │   │   ├── core/system/    # concurrency, hardware & memory telemetry (macOS/Linux/Windows)
│   │   │   ├── services/       # analysis, KB, auth, search, pipeline, SSE, analytics
│   │   │   └── main.py         # create_app() factory
│   │   ├── config/models.yaml  # model IDs, thresholds, tuning (v1.30)
│   │   ├── scripts/            # bench/, eval/, verify/ harnesses
│   │   └── tests/              # mocked unit & integration suite
│   └── web/                    # React 18 + Vite frontend (Node 22+)
│       ├── src/                # pages, components, services, lib, store, hooks, layouts, styles
│       └── e2e/                # Playwright specs (cross-platform e2e-preview.mjs)
├── config/ports.yaml           # canonical port registry (synced via scripts/checks/apply_ports.py)
├── scripts/
│   ├── serve.py                # cross-platform stack launcher (macOS, Linux, Windows)
│   ├── serve.ps1               # native Windows PowerShell wrapper for serve.py
│   ├── setup/                  # bootstrap.py, ensure_onnx_models.py, export_bge_onnx.py, setup.sh
│   ├── servers/                # start_local_llm.sh, start_mlx_server.sh
│   ├── checks/                 # apply_ports.py, typecheck_ratchet.sh, check_token_drift.py, e2e_manual_verify.sh
│   └── eval/                   # eval_provider.sh, run_baseline_eval.py, run_ragas_eval.py
├── docs/                       # architecture, deployment, security, design, engineering, research
├── experiments/                # research datasets & raw experiment outputs
├── load-test/smoke.js          # k6 load smoke test
├── docker-compose.yml          # lean api + web containers (host MongoDB + embedded/host Qdrant)
└── .env.example                # documented env template (copy to .env)
```

> **Note:** `apps/api/app/llm/onnx_embeddings.py` is the single public shim for ONNX Runtime embeddings. Model weights (`apps/api/.model_cache/*.onnx`, `*.gguf`, HF snapshots) are never committed to Git and are fetched once via `scripts/setup/bootstrap.py`.

---

## OS Compatibility

| OS | Architecture | Default Local LLM | Memory Telemetry & Trimming | Status |
|----|--------------|-------------------|-----------------------------|--------|
| **macOS 14+** | Apple Silicon (`arm64`) | MLX (`mlx_lm.server`) or llama.cpp | `getrusage` / `vm_stat` | Validated |
| **macOS 12+** | Intel (`x86_64`) | llama.cpp / Ollama | `getrusage` / `vm_stat` | Validated |
| **Linux (Ubuntu/Debian)** | `x86_64` / `aarch64` | llama.cpp / Ollama (CUDA/CPU) | `sysconf`, `/proc/meminfo`, `malloc_trim` | Validated |
| **Windows 10/11** | `x86_64` | llama.cpp / Ollama (CUDA/CPU) | `GlobalMemoryStatusEx`, `EmptyWorkingSet` (`ctypes`) | Supported (`serve.ps1` + CI matrix) |

**Prerequisites (all platforms):** Python **3.11–3.12** (3.13+ breaks ONNX export), **Node.js 22+**, **MongoDB 7.0+** (or Docker), **Git**, ~8 GB free disk, 8 GB RAM min (16 GB recommended).

---

## Installation

Copy `.env.example` to `.env` at the repo root and set `JWT_SECRET` before starting the API:

```bash
python3 -c "import secrets; print(secrets.token_hex(64))"
```

### 2a. macOS

Use a native terminal on Apple Silicon (`uname -m` → `arm64`).

```bash
brew tap mongodb/brew
brew install git python@3.11 node@22 mongodb-community@7.0
export PATH="$(brew --prefix node@22)/bin:$PATH"
brew services start mongodb-community@7.0

git clone https://github.com/MaithreshVaddi-27/TrustRAG.git && cd TrustRAG
[ -f .env ] || cp .env.example .env

# Backend venv + ONNX bootstrap
cd apps/api
"$(brew --prefix python@3.11)/bin/python3.11" -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,local-models]"
python -m pip install mlx-lm   # Apple Silicon only
cd ../..
apps/api/.venv/bin/python scripts/setup/bootstrap.py

# Frontend
cd apps/web && npm ci && cd ../..
```

Start your local LLM server in a separate terminal:
- **Apple Silicon (MLX on `:8080`):** `./scripts/servers/start_mlx_server.sh`
- **Intel or `AI_PROVIDER=llama_cpp` (`:9931`):** `brew install llama.cpp && ./scripts/servers/start_local_llm.sh`

### 2b. Linux and WSL2

Targets Ubuntu 24.04 (for WSL2, keep the repo and `.venv` inside the Linux filesystem, e.g. `~`).

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv python3.12-dev build-essential curl git ca-certificates
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install -y nodejs

# MongoDB 7.0 via Docker (or install mongod natively)
docker run -d --name trustrag-mongodb -p 127.0.0.1:27017:27017 -v trustrag_mongodb:/data/db mongo:7.0

git clone https://github.com/MaithreshVaddi-27/TrustRAG.git && cd TrustRAG
[ -f .env ] || cp .env.example .env

cd apps/api
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,local-models]"
cd ../..
apps/api/.venv/bin/python scripts/setup/bootstrap.py

cd apps/web && npm ci && cd ../..
```

Install `llama-server` from [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) on `PATH`, download the default GGUF, and start the router:

```bash
apps/api/.venv/bin/python -c 'from huggingface_hub import hf_hub_download; hf_hub_download("LiquidAI/LFM2.5-1.2B-Instruct-GGUF", "LFM2.5-1.2B-Instruct-Q4_K_M.gguf")'
./scripts/servers/start_local_llm.sh
```

### 2c. Windows (PowerShell)

Install Python 3.11, Node 22 LTS, Git, and [MongoDB 7.0 for Windows](https://www.mongodb.com/docs/v7.0/tutorial/install-mongodb-on-windows/) (as a Windows service):

```powershell
winget install --id Python.Python.3.11 --exact
winget install --id OpenJS.NodeJS.LTS --exact
winget install --id Git.Git --exact

git clone https://github.com/MaithreshVaddi-27/TrustRAG.git
cd TrustRAG
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

cd apps\api
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,local-models]"
cd ..\..
.\apps\api\.venv\Scripts\python.exe scripts\setup\bootstrap.py

cd apps\web
npm.cmd ci
cd ..\..
```

Download `llama-server.exe` from [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) (add it to `PATH`) and start it in a separate PowerShell:

```powershell
$gguf = & .\apps\api\.venv\Scripts\python.exe -c "from huggingface_hub import hf_hub_download; print(hf_hub_download('LiquidAI/LFM2.5-1.2B-Instruct-GGUF', 'LFM2.5-1.2B-Instruct-Q4_K_M.gguf'))"
llama-server.exe --model "$gguf" --alias "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M" --host 127.0.0.1 --port 9931 --ctx-size 4096 --parallel 1
```

### 2d. Docker Compose

`docker-compose.yml` runs lean `api` + `web` containers connected to host MongoDB (`host.docker.internal:27017`) and embedded Qdrant (`QDRANT_URL=local` persisted in `qdrant_local_data`).

```bash
# After configuring .env and running scripts/setup/bootstrap.py:
docker compose up -d --build
docker compose ps
```

### Stack launcher and shutdown

`scripts/serve.py` (and `scripts/serve.ps1` on Windows) manages MongoDB (if installed locally), FastAPI (`:8000`), and Vite (`:5173`). Start MLX or llama.cpp separately first; omit `--skip-ollama` if using Ollama.

```bash
# macOS / Linux / WSL2
apps/api/.venv/bin/python scripts/serve.py doctor
apps/api/.venv/bin/python scripts/serve.py serve --skip-ollama --detach
apps/api/.venv/bin/python scripts/serve.py status
apps/api/.venv/bin/python scripts/serve.py stop
```

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File scripts\serve.ps1 doctor
powershell -ExecutionPolicy Bypass -File scripts\serve.ps1 serve --skip-ollama -Detach
powershell -ExecutionPolicy Bypass -File scripts\serve.ps1 status
powershell -ExecutionPolicy Bypass -File scripts\serve.ps1 stop
```

---

## Configuration

Resolution order: `apps/api/config/models.yaml` (defaults) → `config/ports.yaml` (canonical ports) → `.env` (secrets & overrides).

- **Required in `.env`:** `JWT_SECRET` (≥32 chars), `MONGODB_URI`, `MONGODB_DATABASE`, `QDRANT_URL=local`, `CORS_ORIGINS=http://localhost:5173`.
- **Canonical ports (`config/ports.yaml`):** API `8000` · Vite `5173` · llama-server `9931` · MLX `8080` · Ollama `11434` · MongoDB `27017` · Qdrant `6335→6333`. After editing `ports.yaml`, run `python scripts/checks/apply_ports.py`.
- **Optional cloud extras:** Install `pip install -e ".[cloud]"` inside `apps/api/.venv` and set `GEMINI_API_KEY` (default `gemini-4-hydrogen`) and/or `TAVILY_API_KEY`. Distributed tracing is off unless `TRUSTRAG_TRACING=1`.

See [.env.example](.env.example) and [apps/web/.env.example](apps/web/.env.example) for all overrides.

---

## Supported LLM Providers

When `AI_PROVIDER=auto` (default), TrustRAG selects **MLX** on native Apple Silicon macOS and **llama.cpp** elsewhere. Run only one local inference server at a time on shared-memory hosts.

| Provider | Default / Supported Models | Port | Notes |
|----------|----------------------------|------|-------|
| **mlx** | `mlx-community/Llama-3.2-3B-Instruct-4bit` (default), `Llama-3.2-1B-4bit`, `LFM2.5-1.2B-4bit`, `Qwen3-1.7B-8bit` | `8080` | Apple Silicon only (`start_mlx_server.sh`) |
| **llama_cpp** | `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` (default), `Granite-4.2-3B`, `Granite-4.0-H-1B`, `SmolLM3-3B` | `9931` | Default outside Apple Silicon; KV `q8_0` + flash-attn |
| **ollama** | `gemma3:1b` (default), `granite4.2:3b`, `qwen3:1.7b` (gated behind `DEEP_REASONING_MODE=true`) | `11434` | Set `AI_PROVIDER=ollama`; `ollama pull gemma3:1b` |
| **gemini** | `gemini-4-hydrogen` (free tier), `gemini-4-carbon`, `gemini-4-neon` | — | Opt-in (`[cloud]` extra + `GEMINI_API_KEY`) |

Small models (≤3B) automatically receive compact CRAFT prompts, two-step decompose → NLI verification, and `lean_tier` caps (5 claims / 3 chunks); larger models and Gemini use fused verification and `balanced_tier` / `cloud_tier` (8 / 8).

---

## Usage

### Via the Playground UI

1. Open <http://localhost:5173>, register/sign in, and create a Knowledge Base under **Knowledge Bases**.
2. Upload a document (e.g. a `.txt` or `.pdf` file) and wait for **Indexed**.
3. Open **Playground**, select the KB, and ask a question supported by the document to inspect grounded claims, NLI verdicts, and SHA-256 evidence hashes.
4. Ask an out-of-scope question (with web search off) to verify safe abstention (`ABSTAINED`).

### End-to-end via API

Register once, log in to obtain a JWT token, and inspect available providers:

```bash
curl -fsS http://localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"Str0ng!Passphrase2026","full_name":"You"}'

TOKEN=$(curl -fsS http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"Str0ng!Passphrase2026"}' \
  | python3 -c "import json, sys; print(json.load(sys.stdin)['access_token'])")

curl -fsS http://localhost:8000/api/v1/models/providers \
  -H "Authorization: Bearer $TOKEN"
```

---

## API Reference

Interactive Swagger docs: <http://localhost:8000/docs> · ReDoc: <http://localhost:8000/redoc>.

- **Auth:** `POST /api/v1/auth/{register,login,logout}` · `GET /api/v1/auth/me`
- **Knowledge Bases:** `POST/GET /api/v1/knowledge-bases` · `GET/DELETE /api/v1/knowledge-bases/{id}` · `GET/POST …/{id}/documents` · `POST …/{id}/snapshots` · `POST …/{id}/rollback/{snapshot_id}`
- **Analyses:** `POST/GET /api/v1/analyses` · `GET …/{id}` · `GET …/{id}/{claims,evidence,trace,detail,export}` · `POST …/{id}/stream-ticket` · `GET …/{id}/stream` (SSE)
- **Documents & Evidence:** `GET/DELETE /api/v1/documents/{id}` · `GET …/{id}/chunks` · `GET /api/v1/{evidence,claims,conflicts}`
- **Ops:** `GET /api/v1/health{,/ready,/detailed}` · `GET /api/v1/metrics` · `GET /api/v1/models/{providers,hardware}` · `POST /api/v1/models/memory/trim`
- **Internal (service-token gated):** `POST /api/v1/internal/{tokens,ingest/document,search,verify/claims}` · `GET /api/v1/internal/status`

---

## Testing & Quality Gates

```bash
# Backend (mocked, no live services required)
cd apps/api && .venv/bin/python -m pytest -q
# Windows: cd apps\api; .\.venv\Scripts\python.exe -m pytest -q

# Frontend
cd apps/web && npm test -- --run && npm run lint && npm run check:tokens && npm run build

# Repo-wide lint, ports & typecheck ratchet
ruff check app apps/api/tests apps/api/scripts scripts
python scripts/checks/apply_ports.py --check
bash scripts/checks/typecheck_ratchet.sh

# E2E & Load (requires live stack)
cd apps/web && npm run test:e2e
k6 run load-test/smoke.js
```

---

## Security

- **Auth:** HS256 JWT (`iss`/`aud`, JTI revocation denylist), bcrypt cost 12, MongoDB TTL login lockout (`failed_logins`).
- **Rate Limiting & Proxies:** Fixed-window per-route rate limiting (`RATE_LIMIT_PER_MINUTE`); `X-Forwarded-For` trusted only from RFC1918/ULA or `TRUSTED_PROXIES`.
- **RAG Defenses:** XML `<premise>`/`<query>` fences, prompt-injection stripping, SSRF DNS/IP pinning, Pydantic v2 upload validation, and scoped MCP service tokens.

See [SECURITY.md](SECURITY.md), [docs/security/security-controls.md](docs/security/security-controls.md), and [docs/security/threat-model.md](docs/security/threat-model.md).

---

## Documentation

- **Master Docs Index:** [docs/README.md](docs/README.md)
- **Living Engineering Log:** [docs/engineering/backend-changelog-and-recommendations.md](docs/engineering/backend-changelog-and-recommendations.md)
- **System & RAG Architecture:** [docs/architecture/architecture.md](docs/architecture/architecture.md) · [docs/architecture/rag-architecture.md](docs/architecture/rag-architecture.md)
- **Project Health & Remaining Issues:** [docs/research-readiness/FINAL_PROJECT_HEALTH_REPORT.md](docs/research-readiness/FINAL_PROJECT_HEALTH_REPORT.md) · [docs/research-readiness/PRIORITIZED_FIX_PLAN.md](docs/research-readiness/PRIORITIZED_FIX_PLAN.md)
- **Research Evaluation:** [docs/research/README.md](docs/research/README.md) · [docs/evaluation/methodology.md](docs/evaluation/methodology.md)
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md)
