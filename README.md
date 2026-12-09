# TrustRAG — Local-First RAG Reliability Workbench

TrustRAG lets you ask questions about your documents and inspect the evidence behind each answer. It splits drafts into claims, checks them against retrieved passages, and uses SHA-256 hashes to audit source integrity. If the evidence is weak, the pipeline can look for more sources or withhold an answer.

![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)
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
- [Frontend Design System](#frontend-design-system)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
  - [macOS](#2a-macos)
  - [Linux and WSL](#2b-linux-ubuntu)
  - [Windows (PowerShell)](#2c-windows-powershell)
  - [Docker Compose](#2d-docker-compose)
  - [Stack launcher and shutdown](#stack-launcher-and-shutdown)
- [Configuration](#configuration)
- [Usage](#usage)
  - [End-to-end via API](#end-to-end-via-api)
  - [Via the Playground UI](#via-the-playground-ui)
- [Supported LLM Providers](#supported-llm-providers)
- [API Reference](#api-reference)
- [Testing](#testing)
- [Audit Tracker](#audit-tracker)
- [Deployment](#deployment)
- [Optimization](#optimization)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Note](#note)

---

## Overview

Standard RAG pipelines fail silently — confident-sounding answers with wrong or fabricated facts. TrustRAG closes that gap with an 8-stage pipeline:

```
Query → Route → Retrieve (hybrid) → Generate (grounded) → Decompose
      → Verify (NLI) → Audit (SHA-256) → Recover or Answer / Abstain
```

1. **Route** — deterministic query classification (no LLM call).
2. **Retrieve** — dense vectors (BGE-small, 384-d) + BM25 sparse + RRF fusion, optional cross-encoder rerank.
3. **Generate** — LLM answers only from retrieved chunks, each factual sentence pinned to a source segment for verification.
4. **Decompose** — answer split into atomic, checkable claims.
5. **Verify** — each claim judged `SUPPORTED` / `CONTRADICTED` / `NEUTRAL`.
6. **Audit** — SHA-256 tamper detection + temporal validity on sources.
7. **Recover** — budget-aware LangGraph loop (rewrite → re-retrieve → regenerate, ≤2 attempts).
8. **Answer or abstain** — returns the grounded answer, or refuses to guess.

The default stack runs **entirely locally** (MLX on native Apple Silicon macOS or llama.cpp elsewhere, plus local embeddings, embedded Qdrant, and local MongoDB). No API keys required. The two cloud clients (Gemini LLM, Tavily search) are **not installed by default** — see [Optional cloud extras](#optional-cloud-extras).

---

## Features

| Area | Highlights |
|------|------------|
| **Verification** | 8-stage pipeline: route → retrieve → rerank → generate → decompose → verify → audit → recover |
| **Retrieval** | Hybrid dense + BM25 with server-side IDF and RRF fusion; deterministic router; 4 chunking strategies |
| **Ingestion** | PDF, DOCX, CSV, JSON, HTML, TXT, MD + RapidOCR fallback for scanned pages |
| **Reliability** | LangGraph self-heal loop with token/latency budgets; safe abstention; conflict detection |
| **Auth & security** | JWT (HS256, `iss`/`aud`), bcrypt, JTI revocation, login lockout, rate limits, SSRF guards |
| **Integrations** | MCP server (JSON-RPC 2.0) for Claude Desktop / Cursor / Windsurf; SSE live-progress streaming |
| **Workbench UI** | Strictly dark Obsidian / Chrome Silver / Laser Crimson workbench; registration-seal signature; scroll-linked pipeline and finite state motion; real measured evidence in the landing ledger; MCP live web search switch; NLI claim triples & SHA-256 evidence viewers |
| **Efficiency** | ONNX embedding runtime (torch-free, ~500–1000 MB RAM saved); Metal/CUDA auto-detection |
| **Inference Acceleration** | KV cache quantization (q8_0 default), flash attention, prompt caching, context compression |
| **Ops** | KB snapshots + rollback; Prometheus `/metrics` |

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Frontend** | React 18, Vite 6, Tailwind CSS 3, TanStack Query 5, React Router 7 |
| **Backend** | FastAPI 0.115, Python 3.11+, Pydantic v2, LangGraph, LangChain |
| **LLM** | MLX on native Apple Silicon macOS, llama.cpp elsewhere · Ollama (opt-in) · Gemini (optional, `cloud` extra) |
| **Embeddings** | `BAAI/bge-small-en-v1.5` via ONNX Runtime (torch-free, default) |
| **Reranker** | `cross-encoder/ms-marco-MiniLM-L-6-v2` via ONNX Runtime (int8) |
| **Storage** | Qdrant (vectors) + MongoDB 7 (documents, async `motor`) |
| **Quality gates** | Ruff, ESLint, pytest, Vitest, Playwright, k6, token-drift check |

---

## Frontend Design System

The shipped UI is strictly dark: **Obsidian Black** is the surface, **Chrome Silver** is the action colour, and **Laser Crimson** is a signal — a caught contradiction, the registration seal, a live state, keyboard focus, or a destructive action. One focal silver plate per view; every other action is a hairline.

The signature is the **registration seal** (two opposing corner brackets and one crimson point), borrowed from printer registration targets: it appears on verified records, in the results header, on the dashboard's verdict panel, and in the auth card. The landing page shows a real evidence ledger with measured claims and SHA-256 hashes, not an illustration.

Motion is finite or tied to input: one entrance, one scroll reveal, a scroll-linked six-stage pipeline, claim alignment, and short state transitions. Nothing loops for decoration, and `prefers-reduced-motion` resolves every effect to a static state.

- Source of truth: [`apps/web/DESIGN.md`](apps/web/DESIGN.md) and [`docs/design/dark-luxury/`](docs/design/dark-luxury/README.md).
- Design history and decision records: [`docs/design/README.md`](docs/design/README.md).
- Brand mark and kit: [`assets/brand/README.md`](assets/brand/README.md).

---

## Project Structure

```
TrustRAG/
├── apps/
│   ├── api/                    # FastAPI backend (Python 3.11-3.12)
│   │   ├── app/
│   │   │   ├── api/v1/         # REST routers + Pydantic v2 schemas + deps
│   │   │   │   └── schemas/    # request/response models
│   │   │   ├── rag/            # RAG capability
│   │   │   │   ├── embedding/  # ONNX engine + cache wrapper  <- the implementation
│   │   │   │   ├── retrieval/  # hybrid retrieval + reranker + Qdrant client
│   │   │   │   ├── ingestion/  # parsers, chunkers, OCR, pipeline
│   │   │   │   ├── verification/ # decompose -> NLI -> verdict + pipeline orchestrator
│   │   │   │   ├── generation/ # grounded answer generator
│   │   │   │   └── agent/      # LangGraph self-heal loop + query router
│   │   │   ├── llm/            # LLM capability
│   │   │   │   ├── providers/  # ollama, llama_cpp, mlx, gemini + discovery + health
│   │   │   │   ├── model_registry.py  # model selection + ONNX singletons
│   │   │   │   └── onnx_embeddings.py  # the one public embedding shim (patch point)
│   │   │   ├── mcp/            # MCP tool server (JSON-RPC 2.0)
│   │   │   ├── config/         # settings, model_config, loader (config v1.30)
│   │   │   ├── persistence/    # mongodb + qdrant clients
│   │   │   ├── observability/  # logging, metrics, tracing
│   │   │   ├── security/       # exceptions, JWT + bcrypt auth
│   │   │   ├── core/system/    # concurrency, hardware, memory telemetry
│   │   │   ├── services/       # analysis, KB, auth, search, claims_evidence, pipeline, sse, analytics
│   │   │   └── main.py         # create_app() factory entry point
│   │   ├── config/models.yaml  # model IDs, thresholds, tuning (config v1.30)
│   │   ├── scripts/            # benchmark, accuracy, resilience and integration harnesses
│   │   ├── tests/              # backend suite (mocked, no live services)
│   │   └── pyproject.toml
│   └── web/                    # React frontend (Node 22+)
│       ├── src/{pages,components,services,lib,store,hooks,layouts,styles}/
│       └── e2e/                # Playwright specs
├── config/ports.yaml           # canonical port registry
├── scripts/                    # bootstrap.py, setup.sh, start_local_llm.sh, start_mlx_server.sh,
│                               #   eval_provider.sh, apply_ports.py, ensure_onnx_models.py, ...
├── docs/                       # specs, architecture, ADRs, evaluation, research, deployment, backend log
├── load-test/smoke.js          # k6 smoke test
├── ruff.toml                   # the lint rules, shared by the whole repository
├── docker-compose.yml          # api + web + qdrant
└── .env.example                # documented env template (copy to .env)
```

**One import path worth knowing.** `app.llm.onnx_embeddings` is the single
public shim over the embedding implementation — it re-exports
`ONNXBGEEmbeddings` and the ONNX Runtime handles, and it is the only place
ONNX Runtime can be patched. Everything else imports the implementation
directly from `app.rag.embedding`.

Model weights (`apps/api/.model_cache/*.onnx`, `*.gguf`, Hugging Face
snapshots) are **never committed to git** — every machine fetches them once
via `scripts/setup/bootstrap.py` (see [Installation](#installation)).

---

## Prerequisites

| Requirement | Version | Purpose |
|-------------|---------|---------|
| Python | 3.11–3.12 | Backend (3.13+ breaks the torch/onnxscript ONNX export) |
| Node.js (+ npm) | 22+ | Frontend |
| MongoDB | 7.0 | Document store (local or Atlas) |
| Ollama **or** llama.cpp **or** MLX | latest | Local LLM (at least one) |
| Docker + Compose | latest | Docker path only |
| Git | latest | Clone |
| Disk / RAM | ~8 GB free · 8 GB RAM min (16 GB recommended) | Models: embeddings ~120 MB, LLM ~1–5 GB |

### OS Compatibility Matrix

| Operating System | Architecture | Acceleration | Memory Telemetry & Trimming | Tested Status |
|------------------|--------------|--------------|-----------------------------|---------------|
| **macOS 14+** | Apple Silicon (`arm64`) | Metal (MLX & llama-server) | `getrusage` / `vm_stat` | **Validated** (Dev host) |
| **macOS 12+** | Intel (`x86_64`) | CPU (llama-server / Ollama) | `getrusage` / `vm_stat` | **Validated** (CI/Fallback) |
| **Linux (Ubuntu/Debian)** | `x86_64` / `aarch64` | CUDA / CPU (llama-server / Ollama) | `sysconf`, `/proc/meminfo`, `malloc_trim` | **Validated** (CI & Docker) |
| **Windows 10/11** | `x86_64` | CUDA / CPU (Ollama / llama-server) | `GlobalMemoryStatusEx`, `EmptyWorkingSet` via `ctypes` | **Validated** (Unit/Simulated) |
| **Windows on ARM** | `aarch64` | N/A | Untested | *Untested* |

---

## Installation

### 1. Choose your setup

Use [macOS](#2a-macos), [Linux or WSL](#2b-linux-ubuntu), or [native Windows PowerShell](#2c-windows-powershell) below. Each path sets up Python, Node, MongoDB, and the default inference server. You do not need Docker for a native install: Qdrant runs inside the API process by default. [Docker Compose](#2d-docker-compose) is a separate option for local demos.

Commands that say “repo root” run in the `TrustRAG` directory created by `git clone`. If you already have a checkout, use it instead of cloning again. Copy `.env.example` only if you do not already have a `.env`.

### 2a. macOS

Install [Homebrew](https://brew.sh/) first if `brew` is not available. On Apple Silicon, use a native terminal (`uname -m` should print `arm64`), not a Rosetta terminal.

```bash
brew tap mongodb/brew
brew install git python@3.11 node@22 mongodb-community@7.0
export PATH="$(brew --prefix node@22)/bin:$PATH"
brew services start mongodb-community@7.0

git clone https://github.com/MaithreshVaddi-27/TrustRAG.git
cd TrustRAG
[ -f .env ] || cp .env.example .env
```

Set up the API from the repo root:

```bash
cd apps/api
"$(brew --prefix python@3.11)/bin/python3.11" -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,local-models]'
python -c 'import secrets; print(secrets.token_hex(64))'
```

From `apps/api`, return to the repo root, then install the web dependencies:

```bash
deactivate
cd ../..
cd apps/web
npm ci
```

Set `JWT_SECRET` in `.env` to the generated value for a new install. Keep the local MongoDB and Qdrant settings for this walkthrough. If `node` is missing in a new terminal, run the `export PATH` line there too.

On **Apple Silicon**, open a model-server terminal at the repo root and run:

```bash
cd apps/api
source .venv/bin/activate
python -m pip install mlx-lm
cd ../..
./scripts/servers/start_mlx_server.sh
```

Leave MLX running on port `8080`, then [bootstrap and start the app](#3-fetch-model-weights-all-platforms-one-time). On **Intel**, run `brew install llama.cpp` and follow the [llama.cpp steps](#llamacpp-on-macos-linux-and-wsl) instead. The same llama.cpp steps apply on Apple Silicon if you set `AI_PROVIDER=llama_cpp`.

### 2b. Linux (Ubuntu)

These package commands target **Ubuntu 24.04**. On **Ubuntu 22.04**, use Python 3.11 with its `venv` and development packages from a trusted package source, and use the [MongoDB 7.0 Ubuntu instructions](https://www.mongodb.com/docs/v7.0/tutorial/install-mongodb-on-ubuntu/) for `jammy`. On Debian or other distributions, use their package instructions for Python 3.11 or 3.12, Node 22+, and MongoDB. The repo commands are the same once those tools are installed.

For **WSL2**, run `wsl --install -d Ubuntu-24.04` from an administrator PowerShell if the distro is not installed. Complete the rest of this section in the Ubuntu shell. Keep the checkout and virtualenv in the Linux filesystem (for example, under `~`).

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv python3.12-dev build-essential curl git ca-certificates
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install -y nodejs
```

Install MongoDB using a package for your distribution, or run MongoDB 7 with Docker. With Docker already installed, create the loopback-only database container once:

```bash
docker run -d --name trustrag-mongodb -p 127.0.0.1:27017:27017 \
  -v trustrag_mongodb:/data/db mongo:7.0
```

On subsequent runs use `docker start trustrag-mongodb`. If you installed MongoDB as a systemd service instead, run `sudo systemctl start mongod`. In WSL, use a distro with systemd enabled for this service or Docker with WSL integration.

```bash
git clone https://github.com/MaithreshVaddi-27/TrustRAG.git
cd TrustRAG
[ -f .env ] || cp .env.example .env
```

From the repo root, install the API dependencies. Use `python3.11` in the `venv` command if that is the version you installed.

```bash
cd apps/api
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,local-models]'
python -c 'import secrets; print(secrets.token_hex(64))'
```

From `apps/api`, return to the repo root before installing the web dependencies:

```bash
deactivate
cd ../..
cd apps/web
npm ci
```

Set `JWT_SECRET` in `.env` to the generated value for a new install, then start llama.cpp.

#### llama.cpp on macOS, Linux, and WSL

Install `llama-server` on `PATH` from [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases)
(or Homebrew on macOS). From the repo root, cache the configured GGUF before
starting the router. This downloads model weights if they are not already cached:

```bash
cd apps/api
source .venv/bin/activate
python -c 'from huggingface_hub import hf_hub_download; hf_hub_download("LiquidAI/LFM2.5-1.2B-Instruct-GGUF", "LFM2.5-1.2B-Instruct-Q4_K_M.gguf")'
cd ../..
./scripts/servers/start_local_llm.sh
```

The launcher uses `HF_HUB_CACHE` if set, otherwise `~/.cache/huggingface/hub`.
If you customize Hugging Face cache paths, make sure the download and router
use the same directory. Follow [step 3](#3-fetch-model-weights-all-platforms-one-time)
to bootstrap and start the app.

### 2c. Windows (PowerShell)

```powershell
winget install --id Python.Python.3.11 --exact
winget install --id OpenJS.NodeJS.LTS --exact
winget install --id Git.Git --exact
```

Install [MongoDB Community Server 7.0 for Windows](https://www.mongodb.com/docs/v7.0/tutorial/install-mongodb-on-windows/) using the MSI and select **Install MongoD as a Service**. If the installer did not start it already, run `Start-Service MongoDB` from administrator PowerShell. Then open a fresh, regular PowerShell for the app:

```powershell
git clone https://github.com/MaithreshVaddi-27/TrustRAG.git
cd TrustRAG
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

From the repo root, create and activate the API virtual environment:

```powershell
cd apps\api
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev,local-models]'
python -c 'import secrets; print(secrets.token_hex(64))'
```

If PowerShell blocks activation, run the two `python` commands with `.\.venv\Scripts\python.exe` instead. Then return to the repo root and install the web dependencies:

```powershell
cd ..\..
cd apps\web
npm.cmd ci
```

Set `JWT_SECRET` in `.env` to the generated value for a new install. Extract a matching Windows build from the [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) into its own directory and add that directory to `PATH`, or use the full path to `llama-server.exe`. In a separate PowerShell at the repo root, download the GGUF if it is not cached, then leave the server running:

```powershell
$gguf = & .\apps\api\.venv\Scripts\python.exe -c 'from huggingface_hub import hf_hub_download; print(hf_hub_download(''LiquidAI/LFM2.5-1.2B-Instruct-GGUF'', ''LFM2.5-1.2B-Instruct-Q4_K_M.gguf''))'
if ($LASTEXITCODE -ne 0) { throw 'Could not download the GGUF' }
llama-server.exe --model "$gguf" `
  --alias 'LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M' `
  --host 127.0.0.1 --port 9931 --ctx-size 4096 --parallel 1
```

Follow [step 3](#3-fetch-model-weights-all-platforms-one-time) for the PowerShell bootstrap and startup commands. They call `python.exe` and `npm.cmd` directly, so you do not have to change PowerShell's execution policy.

### 2d. Docker Compose (Lowest Docker Load — Host DBs)

To keep Docker memory and CPU load minimal, `docker-compose.yml` starts **only the lean application containers (`api` and `web`)** by default. MongoDB runs natively on your host (`host.docker.internal:27017`), and Qdrant runs either **embedded inside `api`** (`QDRANT_URL=local`, persisted in the `qdrant_local_data` volume) or as a separate host binary (`DOCKER_QDRANT_URL=http://host.docker.internal:6333`) with zero DB containers in Docker.

1. Set up `.env` (`JWT_SECRET`, `MONGODB_URI`, `QDRANT_URL=local`), start host MongoDB (`brew services start mongodb-community` on macOS or `systemctl start mongod` on Linux), and export `.model_cache` (`python scripts/setup/bootstrap.py`). Compose bind-mounts `apps/api/.model_cache` read-only.
2. Start the lean app containers (`api` + `web`):

```text
docker compose up -d --build
docker compose ps
```

The API container runs Linux, so `auto` selects `llama.cpp` even on Apple Silicon; start `llama-server` on the host, or set `AI_PROVIDER=mlx` in `.env` to reach Mac-hosted MLX. Do not expose MongoDB or an unauthenticated model server to untrusted networks. To inspect API logs, run `docker compose logs -f api`. Tear down cleanly with `docker compose down` (your `qdrant_local_data` volume is preserved).

### 3. Fetch model weights (all platforms, one-time)

Bootstrap exports missing ONNX assets for embeddings and the optional reranker. It also tries to discover local models, but it neither downloads their generative weights nor checks that they can answer. Use `--verify` to check ONNX assets without downloading them. First API startup may still need network access for the tokenizer.

Open a new terminal at the repo root. On macOS, Linux or WSL:

```bash
cd apps/api
source .venv/bin/activate
cd ../..
python scripts/setup/bootstrap.py
```

On native Windows (PowerShell):

```powershell
cd apps\api
.\.venv\Scripts\Activate.ps1
cd ..\..
python scripts\setup\bootstrap.py
```

If activation is blocked, run `.\apps\api\.venv\Scripts\python.exe scripts\setup\bootstrap.py` from the repo root.

**Start the API and web app.** If you are using Compose, skip these commands. Otherwise, use two terminals, each starting at the repo root. On macOS, add the Homebrew Node directory to `PATH` in the frontend terminal if needed.

On macOS, Linux or WSL, run this in the **API terminal**:

```bash
cd apps/api
source .venv/bin/activate
python -m uvicorn app.main:app --reload --port 8000
```

In the **web terminal**, start from the repo root again:

```bash
cd apps/web
npm run dev
```

On Windows, run this in the **API terminal** (PowerShell):

```powershell
cd apps\api
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --port 8000
```

If PowerShell blocks `Activate.ps1`, run `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000` from `apps\api` instead. No execution-policy change is needed.

In the **web terminal** (a second PowerShell at the repo root):

```powershell
cd apps\web
npm.cmd run dev
```

### 4. Verify the install

Check storage readiness from a separate terminal:

```bash
curl -fsS http://localhost:8000/api/v1/health/ready
```

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health/ready
```

Readiness returns HTTP 503 when MongoDB or Qdrant is unhealthy. The informational `/api/v1/health` can return HTTP 200 with `status: degraded`. Neither checks whether inference works. Open the [Playground walkthrough](#via-the-playground-ui) to check indexing, citations and abstention, or use the [API walkthrough](#end-to-end-via-api) for authenticated discovery and polling.

### Stack launcher and shutdown

Use the launcher **instead of** the manual API and Vite commands. Run these from the repo root; the launcher can start installed MongoDB and Ollama services, but it does not start or probe MLX or llama.cpp. Omit `--skip-ollama` if you chose local Ollama.

```bash
apps/api/.venv/bin/python scripts/serve.py doctor
apps/api/.venv/bin/python scripts/serve.py serve --skip-ollama --detach
apps/api/.venv/bin/python scripts/serve.py status
```

```powershell
.\apps\api\.venv\Scripts\python.exe scripts\serve.py doctor
.\apps\api\.venv\Scripts\python.exe scripts\serve.py serve --skip-ollama --detach
.\apps\api\.venv\Scripts\python.exe scripts\serve.py status
```

When finished, stop the launcher-managed processes from the repo root:

```bash
apps/api/.venv/bin/python scripts/serve.py stop
```

```powershell
.\apps\api\.venv\Scripts\python.exe scripts\serve.py stop
```

For manual startup, press Ctrl+C in the API, web and inference terminals. If you started a MongoDB service solely for this session, stop it with `brew services stop mongodb-community@7.0` (macOS), `sudo systemctl stop mongod` (Linux), `docker stop trustrag-mongodb` (the Linux Docker example), or `Stop-Service MongoDB` (administrator PowerShell). Leave shared databases running.

> **Run both llama.cpp and MLX simultaneously (Apple Silicon):**
> ```bash
> # Terminal 1: llama.cpp on :9931
> ./scripts/servers/start_local_llm.sh
>
> # Terminal 2: MLX on :8080 (id must match MLX_MODEL in .env / model_mlx in models.yaml)
> ./scripts/servers/start_mlx_server.sh mlx-community/Llama-3.2-3B-Instruct-4bit
>
> # Terminal 3: Backend (auto-detects both)
> cd apps/api && source .venv/bin/activate && uvicorn app.main:app --reload --port 8000
> ```
>
> Both servers appear in `/api/v1/models/providers` and the Playground dropdown independently.

---

## Configuration

Resolution order: `apps/api/config/models.yaml` (defaults) → `config/ports.yaml` (ports) → `.env` (secrets + overrides win).

### Required (`.env`)

```bash
JWT_SECRET=<output of: python3 -c "import secrets; print(secrets.token_hex(64))">
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=trustrag_db
```

### Common optional overrides (full list in [.env.example](.env.example))

```bash
# Leave provider overrides unset to use the shipped platform defaults.
# AI_PROVIDER=llama_cpp  # ollama | llama_cpp | mlx | gemini
# LLAMACPP_MODEL=LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M
# MLX_MODEL=mlx-community/Llama-3.2-3B-Instruct-4bit  # Apple Silicon only
# Embeddings: single ONNX engine (BAAI/bge-small-en-v1.5, 384d) from
# apps/api/config/models.yaml `embedding.model` — no provider choice, no env flag.
QDRANT_URL=local                  # local (embedded) | http://localhost:6335 (Docker) | cloud URL
TAVILY_API_KEY=                   # optional; web search also needs the cloud extra
# VITE_API_URL=                   # leave blank in local dev to use Vite /api proxy
APP_ENV=production                # production requires QDRANT_API_KEY
CORS_ORIGINS=https://your-domain.com
```

Default ports: API `8000` · Vite `5173` · llama-server `9931` · **MLX server `8080`** · Ollama `11434` · MongoDB `27017` · Qdrant `6335→6333`. Change ports in `config/ports.yaml`, then run `python3 scripts/checks/apply_ports.py` (enforced in CI with `--check`).

### Optional cloud extras

TrustRAG runs fully on-prem by default. Two features can send data off-box and
their client libraries are therefore **not installed by default**:

| Feature | Extra | Env var |
|---|---|---|
| Gemini LLM provider | `cloud` | `GEMINI_API_KEY` |
| Tavily web search | `cloud` | `TAVILY_API_KEY` |

```bash
cd apps/api
source .venv/bin/activate
python -m pip install -e ".[cloud]"
```

In PowerShell, start from the repo root:

```powershell
cd apps\api
.\.venv\Scripts\python.exe -m pip install -e ".[cloud]"
```

Web search is off by default. Enable it per analysis after setting the Tavily key.

The Docker image (`uv sync --locked --no-dev`) ships the on-prem set only, so a
containerized deployment cannot reach either endpoint unless rebuilt with the
extra. Distributed tracing is likewise **off unless `TRUSTRAG_TRACING=1` is set
explicitly**, so prompts and evidence never reach a third-party SaaS by default.

---

## Usage

### End-to-end via API

Run one section below in a separate terminal with the API and the model server already running. Use the example credentials only on your own local dev stack. If the account already exists, skip registration and log in with that account. Stop at any error before moving to the next step.

#### macOS, Linux, or WSL (Bash)

From the repo root, activate the API environment. Register once, then log in and check which provider and model the API advertises:

```bash
cd apps/api
source .venv/bin/activate

curl -fsS http://localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"Str0ng!Passphrase2026","full_name":"You"}'

TOKEN=$(curl -fsS http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"Str0ng!Passphrase2026"}' \
  | python -c "import json, sys; print(json.load(sys.stdin)['access_token'])")

curl -fsS http://localhost:8000/api/v1/models/providers \
  -H "Authorization: Bearer $TOKEN" | python -m json.tool
```

Create a knowledge base and upload a disposable text file. The upload returns a document ID before indexing finishes.

```bash
KB_ID=$(curl -fsS http://localhost:8000/api/v1/knowledge-bases \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Library notes"}' \
  | python -c "import json, sys; print(json.load(sys.stdin)['id'])")

DEMO_DIR=$(mktemp -d)
(cd "$DEMO_DIR" && printf '%s\n' 'The Cedar Library opens at 9 a.m. on Saturdays.' > library.txt)
DOC_ID=$(cd "$DEMO_DIR" && curl -fsS "http://localhost:8000/api/v1/knowledge-bases/$KB_ID/documents" \
  -H "Authorization: Bearer $TOKEN" -F 'file=@library.txt' \
  | python -c "import json, sys; print(json.load(sys.stdin)['id'])")
```

Repeat this read every few seconds until `ingestion_status` is `completed`. If it is `degraded` or `failed`, stop and check `error_message` and the API log.

```bash
curl -fsS "http://localhost:8000/api/v1/documents/$DOC_ID" \
  -H "Authorization: Bearer $TOKEN" | python -m json.tool
```

Submit the question with web search off. Repeat the second command until `status` is `completed`, `abstained`, or `failed`.

```bash
ANALYSIS_ID=$(curl -fsS http://localhost:8000/api/v1/analyses \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"knowledge_base_id\":\"$KB_ID\",\"query\":\"When does the Cedar Library open on Saturdays?\",\"enable_web_search\":false}" \
  | python -c "import json, sys; print(json.load(sys.stdin)['id'])")

curl -fsS "http://localhost:8000/api/v1/analyses/$ANALYSIS_ID" \
  -H "Authorization: Bearer $TOKEN" | python -m json.tool
```

#### Windows (PowerShell)

From the repo root, register once, then log in. This section uses the built-in `Invoke-RestMethod` and `curl.exe` for the file upload; it does not require venv activation.

```powershell
$registration = @{
    email = 'you@example.com'
    password = 'Str0ng!Passphrase2026'
    full_name = 'You'
}
Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/api/v1/auth/register' `
    -ContentType 'application/json' -Body ($registration | ConvertTo-Json)

$credentials = @{ email = $registration.email; password = $registration.password }
$login = Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/api/v1/auth/login' `
    -ContentType 'application/json' -Body ($credentials | ConvertTo-Json)
$headers = @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/models/providers' -Headers $headers
```

Create the knowledge base and upload a disposable text file:

```powershell
$kb = Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/api/v1/knowledge-bases' `
    -Headers $headers -ContentType 'application/json' -Body '{"name":"Library notes"}'
$demoDir = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $demoDir | Out-Null
Push-Location $demoDir
try {
    Set-Content -Path library.txt -Encoding Ascii -Value 'The Cedar Library opens at 9 a.m. on Saturdays.'
    $upload = curl.exe -fsS "http://localhost:8000/api/v1/knowledge-bases/$($kb.id)/documents" `
        -H "Authorization: $($headers.Authorization)" -F 'file=@library.txt'
    if ($LASTEXITCODE -ne 0) { throw 'Document upload failed' }
    $doc = $upload | ConvertFrom-Json
} finally {
    Pop-Location
}
```

Repeat this read until `ingestion_status` is `completed`. For `degraded` or `failed`, stop and check `error_message` and the API log.

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/documents/$($doc.id)" -Headers $headers
```

Submit the question with web search off. Repeat the second command until `status` is `completed`, `abstained`, or `failed`.

```powershell
$question = @{
    knowledge_base_id = $kb.id
    query = 'When does the Cedar Library open on Saturdays?'
    enable_web_search = $false
}
$analysis = Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/api/v1/analyses' `
    -Headers $headers -ContentType 'application/json' -Body ($question | ConvertTo-Json)

Invoke-RestMethod -Uri "http://localhost:8000/api/v1/analyses/$($analysis.id)" -Headers $headers
```

#### Read the result

Once the run has settled, check `reliability` and `diagnosis`. `status: completed` means the run finished; it does not mean the answer was trusted. Open the claims and evidence to see whether a cited passage supports **9 a.m. on Saturdays**. A failed run may have no claim or evidence records.

```bash
curl -fsS "http://localhost:8000/api/v1/analyses/$ANALYSIS_ID/claims" \
  -H "Authorization: Bearer $TOKEN" | python -m json.tool
curl -fsS "http://localhost:8000/api/v1/analyses/$ANALYSIS_ID/evidence" \
  -H "Authorization: Bearer $TOKEN" | python -m json.tool
```

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/analyses/$($analysis.id)/claims" -Headers $headers
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/analyses/$($analysis.id)/evidence" -Headers $headers
```

### Via the Playground UI

1. Open <http://localhost:5173>, create a local account or sign in, and create a knowledge base under **Knowledge Bases**.
2. Save `The Cedar Library opens at 9 a.m. on Saturdays.` in a plain-text file and upload it. Wait for **Indexed**. If it says **Partially indexed** or **Failed**, check the upload details before continuing.
3. Open **Playground**, select that knowledge base, and leave web search off. Ask “When does the Cedar Library open on Saturdays?” The source says **9 a.m.** Open the cited passage and check that it supports the claim. If the model drafts the right answer but verification fails, that is not a passing citation check.
4. With web search still off, ask “What time does the Cedar Library close on Sundays?” The file does not say. Withholding an answer is the expected behavior; distinguish abstention from a failed run or an answer withheld because verification failed.

---

## Supported LLM Providers

By default, answer generation and verification select a provider from the **API host**, not the browser:

| API host | Provider | Default model |
|---|---|---|
| Native Apple Silicon macOS | MLX | `mlx-community/Llama-3.2-3B-Instruct-4bit` |
| All other API hosts (including Intel macOS, Windows, Linux, WSL, and Linux containers) | llama.cpp | `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` |

`auto` only selects the provider; it does not start a server or fail over.
Start `./scripts/servers/start_mlx_server.sh` for MLX or
`./scripts/servers/start_local_llm.sh` for llama.cpp (see the
[Windows example](#2c-windows-powershell) for native `llama-server`). To use
Ollama, set `AI_PROVIDER=ollama` in `.env`, start Ollama, and make the exact tag
available (`ollama pull gemma3:1b` if not installed).

A nonblank `AI_PROVIDER` takes precedence over a nonblank `LLM_PROVIDER`;
either overrides both YAML stages. Leave both unset to configure the stages
independently in `apps/api/config/models.yaml`. An explicit Playground
provider/model selection applies to both generation and verification for that run.

| Provider | Models | RAM | Notes |
|----------|--------|-----|-------|
| **llama_cpp** | LFM2.5-1.2B, Granite-4.2-3B, Granite-4.0-H-1B, SmolLM3-3B, EXAONE-3.5-2.4B | 1–4 GB | Default outside native Apple Silicon macOS. Hardware-aware `scripts/servers/start_local_llm.sh` auto-detects Metal/CUDA, sets KV q8_0 + flash-attn, max 1 concurrent model on 8 GB |
| **ollama** | gemma3:1b (default), granite4.2:3b, qwen3:1.7b (deep-reasoning only) | 1–3 GB | `ollama serve` + `ollama pull <model>`. Set `OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_FLASH_ATTENTION=1` for 8 GB RAM |
| **mlx** | Llama-3.2-1B-4bit, Llama-3.2-3B-4bit (default), LFM2.5-1.2B-4bit, Qwen3-1.7B-8bit | 1–4 GB | Apple Silicon only. `./scripts/servers/start_mlx_server.sh [id]` on :8080. Run only one local inference server at a time — MLX, Ollama and llama.cpp share unified memory |
| **gemini** (cloud) | gemini-4-hydrogen (free tier); gemini-4-carbon, gemini-4-neon (paid) | — | Opt-in only. Default is `gemini-4-hydrogen`, the only Gemini 4 text model on the free tier. Sends document text off-box. Install the extra below and set `GEMINI_API_KEY` in the repo-root `.env` |

Gemini is not part of the default install. Enable it explicitly:

```bash
cd apps/api
python -m pip install -e ".[cloud]"   # use `python -m pip`, not a bare pip script
# set GEMINI_API_KEY in the repo-root .env, then restart the API
```

A missing extra or key produces an actionable error instead of a silent abstention. Note that a virtualenv created by a different Python version can leave `pip` pointing at another interpreter: `python -m pip` always installs into the interpreter that runs the server.

#### Small vs large models

The pipeline adapts to model size automatically — no env var, no separate mode:

| | ≤3B (LFM2.5-1.2B, Llama-3.2-1B, Qwen3-1.7B) | larger (Granite-16B, Gemini, …) |
|---|---|---|
| Generation prompt | compact CRAFT — 4 rules + 1 worked example (~770 chars) | full CRAFT — 6 rules, scope/loop guidance (~2350 chars) |
| Verification | two-step decompose → NLI (compact decompose + NLI prompts) | fused decompose+verify in one call (full prompts) |
| Claim/context caps | `lean_tier` (5 claims / 3 chunks) | `balanced_tier` / `cloud_tier` (8 / 8) |

Detection is by model-id size marker (`is_small_model()` in `app/llm/providers/capabilities.py`), deliberately conservative: an unrecognised id keeps the full-strength path, and cloud providers are never downgraded.

Measured prompt sizes — the win is mostly *rule count*, not characters: generation 2356→773 (33%), decompose 1037→494 (48%), single-claim NLI 969→626 (65%), batch NLI 977→715 (73%). To compare providers on the frozen dataset:

```bash
./scripts/eval/eval_provider.sh llama_cpp --email you@example.com --password '…' --kb-id $ID
./scripts/eval/eval_provider.sh gemini    --email you@example.com --password '…' --kb-id $ID
```

Each provider writes to its own `docs/evaluation/results/<provider>/` and records a separate experiment.

### Per-tier caps (auto-selected by provider + context window)

| Tier | `max_verification_claims` | `max_context_chunks` | `max_claim_retrievals` |
|------|---------------------------|----------------------|------------------------|
| Lean (`num_ctx` < 8192) | 5 | 3 | 2 |
| Balanced (`num_ctx` ≥ 8192) | 8 | 8 | 3 |
| Cloud (Gemini) | 8 | 8 | 3 |

The selector is `tier_caps()` in `app/config/model_config.py`: Gemini always
maps to `cloud_tier`; local providers (MLX, Ollama, llama.cpp) map to
`balanced_tier` when `local_llm.num_ctx` is at least 8192 and to `lean_tier`
otherwise. `num_ctx` is a proxy for host headroom — raise it on a larger
machine to unlock the wider context window.

### Provider-aware temperature

For factual/verification queries with local models, temperature is automatically set to **0.0** to minimize hallucination. Generation uses 0.2 by default.

---

## API Reference

Interactive docs: <http://localhost:8000/docs> (Swagger) · `/redoc`. Base URL `http://localhost:8000`.

| Group | Endpoints |
|-------|-----------|
| **Auth** | `POST /api/v1/auth/register` · `POST /api/v1/auth/login` · `GET /api/v1/auth/me` · `POST /api/v1/auth/logout` |
| **Knowledge bases** | `POST/GET /api/v1/knowledge-bases` · `GET/DELETE /api/v1/knowledge-bases/{id}` · `GET …/{id}/documents` · `POST …/{id}/documents` · `POST …/{id}/snapshots` · `POST …/{id}/rollback/{snapshot_id}` |
| **Analyses** | `POST/GET /api/v1/analyses` · `GET /api/v1/analyses/{id}` · `…/{id}/claims` · `…/{id}/evidence` · `…/{id}/trace` · `…/{id}/detail` · `…/{id}/export` · `POST …/{id}/stream-ticket` · `GET …/{id}/stream` (SSE) |
| **Evidence & claims** | `GET /api/v1/evidence` · `GET /api/v1/claims` · `GET /api/v1/conflicts` |
| **Documents** | `GET/DELETE /api/v1/documents/{id}` · `GET /api/v1/documents/{id}/chunks` · `GET /api/v1/documents/{id}/pages/{page}/image` |
| **Ops** | `GET /api/v1/health` · `GET /api/v1/health/ready` · `GET /api/v1/health/detailed` · `GET /api/v1/metrics` · `GET /api/v1/models/providers` · `GET /api/v1/models/hardware` · `POST /api/v1/models/memory/trim` |
| **Internal** (service-token auth) | `POST /api/v1/internal/tokens` · `POST /api/v1/internal/ingest/document` · `POST /api/v1/internal/search` · `POST /api/v1/internal/verify/claims` · `GET /api/v1/internal/status` |

**Analysis result contract.** `GET /api/v1/analyses/{id}` exposes the verdict as
`reliability: { status, score }`, where `status` is one of `TRUSTED`,
`UNCERTAIN`, `FAILED` or `ABSTAINED` and `score` is a float in `[0, 1]`.
`diagnosis: { type, failures }` explains any non-trusted result. Internal
pipeline keys such as `verdict_status` and `reliability_score` are not part of
the public response; `GET …/{id}/detail` adds claims, evidence and trace.
Document endpoints (`GET /api/v1/documents/{id}` and
`GET /api/v1/knowledge-bases/{id}/documents`) include `chunk_count`, and
`GET /api/v1/documents/{id}/chunks` returns ordered indexed text segments.

---

## Testing

```bash
# Backend — pytest (no live services needed; mocked). macOS/Linux:
cd apps/api && source .venv/bin/activate && python3 -m pytest -v
# Windows:
cd apps\api; .\.venv\Scripts\Activate.ps1; python -m pytest -v
# With coverage: python3 -m pytest -v --cov=app --cov-report=term-missing
```

```bash
# Frontend — Vitest unit tests, lint, palette drift, build
cd apps/web && npm test
npm run lint
npm run check:tokens      # chart theme mirrors the colour tokens
npm run build

# End-to-end — Playwright (needs the live stack running)
npx playwright install    # first time only
npm run test:e2e          # includes e2e/design.spec.js: one focal action per view
npm run test:e2e:ui       # interactive

# Re-running locally against a long-lived API? /auth/register is capped at
# 3/hour per IP. Point both e2e specs at an existing synthetic account:
E2E_TEST_EMAIL=someone@example.com E2E_TEST_PASSWORD='…' npm run test:e2e
# Windows PowerShell equivalent:
#   $env:E2E_TEST_EMAIL='someone@example.com'
#   $env:E2E_TEST_PASSWORD='...'
#   npm run test:e2e
# The Playwright web server is started by scripts/e2e-preview.mjs (no POSIX
# shell syntax), so the suite works unchanged on macOS, Linux and Windows.
# CI starts a fresh API, so the default strict-registration path is used there.
# Use the single repo-root .env (gitignored); copy .env.example if absent.
# Local dev: leave VITE_API_URL empty in apps/web/.env so /api uses the Vite
# proxy; a remote origin there bypasses it and produces CORS errors.

# Load — k6 (repo root)
k6 run load-test/smoke.js
```

Two harnesses keep the frontend and the backend honest about each other.
Both need the live stack (see the fastest path above):

```bash
# Integration — every API call the frontend makes is checked against the
# backend's routes, and the whole user flow is exercised directly and
# through the frontend's own proxy.
cd apps/api && python scripts/verify/validate_integration.py

# Resilience — concurrency, the rate limit, a provider outage and a
# database outage, each induced and repaired.
cd apps/api && python scripts/verify/validate_resilience.py
```

Lint — the rules live in the repository-root `ruff.toml`, so the same standard
applies to the root `scripts/` package and to `apps/api/`:

```bash
ruff check . && ruff format --check .     # from the repository root
cd apps/api && ruff check app/ tests/ && ruff format --check app/ tests/
cd apps/web && npm run lint
```

> **Toolchain notes:** backend Python 3.11–3.12 with `uv` (`cd apps/api && uv sync --locked --extra dev`; pass `--reinstall` if moving a checkout directory breaks `.venv/bin/*` shebangs, and use `uv pip check` to confirm compatibility), MongoDB 7.0 / 8.0 / 9.x (`pymongo>=4.7`, `motor>=3.4`; Homebrew `9.0.x` validated), external `mlx-lm` (`pipx install mlx-lm` on Apple Silicon), and frontend Node 22+ (`engines`-pinned — Vitest breaks on Node 20). CI runs Ubuntu jobs plus a Windows + macOS smoke matrix (`cross-platform`), all gated in `ci-gate`.

---

## Audit Tracker

The backend audit, every change made against it, and the measurements behind
each decision live in one living log:
**[`docs/engineering/backend-changelog-and-recommendations.md`](docs/engineering/backend-changelog-and-recommendations.md)**.

It carries the reproduced findings, the upgrades (with before/after numbers),
the degradations, the refinements, the open decisions and the blockers, each
with the change that closed it and the measurements that justified it.

Two scripts keep the frontend and the backend honest about each other:

| Script | What it proves |
|---|---|
| `apps/api/scripts/verify/validate_integration.py` | Every API call the frontend makes exists on the backend, and the whole user flow answers correctly — directly and through the frontend's own proxy |
| `apps/api/scripts/verify/validate_resilience.py` | Concurrency, the rate limit, a provider outage and a database outage all behave as designed |

Frontend architecture, the Obsidian / Chrome Silver / Laser Crimson design
system, WCAG AA contrast and component decomposition live in
[`docs/design/dark-luxury/`](docs/design/dark-luxury/) and
[`apps/web/DESIGN.md`](apps/web/DESIGN.md).

Service-layer contracts and acceptance criteria are specified in
[`docs/architecture/specifications.md`](docs/architecture/specifications.md); verification results are
tracked in the living
[`backend changelog`](docs/engineering/backend-changelog-and-recommendations.md).

Research-readiness verification, model compatibility, manual UI/API audits,
and benchmark/evaluation plans live in [`docs/research/`](docs/research/):

- [`phase-1-environment.md`](docs/research/reports/phase-1-environment.md)
- [`model-compatibility-report.md`](docs/research/reports/model-compatibility-report.md)
- [`manual-test-report.md`](docs/research/reports/manual-test-report.md)
- [`quality-performance-security-report.md`](docs/research/reports/quality-performance-security-report.md)
- [`research-gap-and-evaluation-plan.md`](docs/research/planning/research-gap-and-evaluation-plan.md)

---

## Deployment

The rollback drill procedure is in
[`docs/deployment/deployment-runbook.md`](docs/deployment/deployment-runbook.md). Run it against
staging before a public release; do not treat an unexecuted rollback as a plan.

| Component | Local dev | Docker Compose | Production |
|-----------|-----------|----------------|------------|
| **LLM** | MLX on native Apple Silicon; llama.cpp elsewhere | Host via `host.docker.internal` | Reachable local server or opt-in Gemini |
| **Embeddings** | ONNX BGE-small via `scripts/setup/bootstrap.py` (~120 MB, one-time) | Read-only mount of the host-exported ONNX cache | Same as dev |
| **Vectors** | Qdrant embedded (`local`) | `qdrant` container + volume | Qdrant Cloud |
| **Database** | Host MongoDB | Host via `host.docker.internal` | MongoDB Atlas |
| **API** | `uvicorn … --reload` | `api` container (non-root, hot-reload) | Cloud Run / Render / Railway / Fly.io |
| **Web** | `npm run dev` (HMR) | `web` container (Node 22 Alpine) | Cloudflare Pages / Vercel (`npm run build`) |

Production checklist: `APP_ENV=production` (+ `QDRANT_API_KEY`), `CORS_ORIGINS` locked to your domain. The `/api/v1/internal/*` routes are not switched on by an environment variable — they are gated by service tokens, minted with `POST /api/v1/internal/tokens` (24 h TTL) and scoped by permission (e.g. `admin:token:create`, `kb:ingest`, `kb:search`). Full runbook: [docs/deployment/deployment-guide.md](docs/deployment/deployment-guide.md).

---

## Optimization

TrustRAG speeds up inference and trims memory usage. Every option is configurable via `apps/api/config/models.yaml` (config version **1.30**), and environment variables override the YAML when you need a one-off change.

### Inference Acceleration

| Feature | Description | Config Key | Default |
|---------|-------------|------------|---------|
| **KV Cache Quantization** | Quantize KV cache to q8_0/q4_0/q4_1, honored by `start_local_llm.sh` (saves 50-75% VRAM) | `optimization.kv_cache_quantization` | `"q8_0"` |
| **Flash Attention** | O(N) memory attention via SRAM tiling (llama.cpp) | `optimization.flash_attention` | `true` |
| **Prompt Caching** | Reuse KV cache for static prompt prefixes (llama.cpp `cache_prompt`, Ollama `num_keep`) | `optimization.prompt_caching` | `true` |
| **Sampling Knobs** | Min-p / top-k sampling (disabled by default: `0.0`/`0` = off) + early EOS exit for faster generation | `local_llm.min_p`, `local_llm.top_k`, `local_llm.early_exit_eos` | `0.0`, `0`, `true` |
| **Batch Prompt Processing** | `n_batch` controls prompt encoding parallelism | `local_llm.num_batch` | `512` |
| **Connection Pooling** | HTTP keep-alive (30s) with connection limits for local servers | Internal | `5 keepalive / 10 max` |

### Frontend Optimization

| Feature | Description | Benefit |
|---------|-------------|---------|
| **Route-based code splitting** | `React.lazy` + `Suspense` on all 13 pages | Initial JS bundle only includes auth/landing; each route loads on demand |
| **Vendor chunk splitting** | Vite `manualChunks`: `react-vendor` (react, react-dom, react-router-dom), `query-vendor` (tanstack-query), `ui-vendor` (lucide-react, clsx, date-fns), `http-vendor` (axios) | Vendors cached separately; app changes don't invalidate vendor cache |
| **Component memoization** | `React.memo` on `ClaimInspector`, `EvidenceViewer`, `TrustRagLogo`, `TrustRagEmblem` | List subtrees skip re-renders on parent SSE/trace ticks |
| **Hidden sourcemaps** | `build.sourcemap = 'hidden'` | Stack traces debuggable via uploaded maps; no source shipped to visitors |

### Memory Optimization

| Feature | Description | Config Key | Default |
|---------|-------------|------------|---------|
| **Dynamic Context Sizing** | Token-aware `num_ctx` per request using tiktoken | `local_llm.num_ctx` (base) | `4096` |
| **No LLM instance cache** | Each generation builds a fresh client; only embeddings and the reranker are cached | Internal | By design |
| **Load guard** | Caps concurrent generations against the single local server | `LOCAL_LLM_MAX_CONCURRENCY` | `1` (hardware tier: 2 / 4 / 8) |
| **ONNX Reranker (int8)** | 3-4x CPU speedup, torch-free inference (reranking itself is **off** by default) | `reranker.enabled`, `reranker.use_onnx` | `false`, `true` |
| **ONNX Runtime (shared)** | One tuned session factory for embeddings + reranker: capped threads, full graph fusion, sequential exec | `onnx.intra_op_threads`, `onnx.graph_optimization`, `onnx.cpu_mem_arena` | `0` (auto ≤4), `all`, `true` |
| **Reranker Batch/SeqLen** | Tokenize+infer micro-batches; max pair length | `reranker.batch_size`, `reranker.max_seq_length` | `16`, `512` |
| **Retrieval Budgets** | Per-branch + hybrid timeouts; one hung branch degrades instead of pinning a worker | `retrieval.branch_timeout_seconds`, `retrieval.hybrid_timeout_seconds` | `0` (45s/60s fallback) |
| **Qdrant Upsert Batch** | Points per upsert call (no network timeouts on big docs) | `ingestion.qdrant_upsert_batch` | `100` |
| **ONNX Embeddings** | Single torch-free embedding engine, ~500-1000 MB RAM saved | `embedding.model` | `BAAI/bge-small-en-v1.5` |
| **Context Compression** | Hierarchical summarization before LLM call | `optimization.context_compression_enabled` | `false` |
| **Adaptive Top-K** | Narrows the context window to 4 chunks when the top hit is high-confidence (RRF ≥ 0.02) | Internal (no config key) | Always on |

### Environment Variable Overrides

All config options support env overrides:

| Config | Env Variable |
|--------|-------------|
| KV Cache Quantization | `KV_CACHE_QUANTIZATION` |
| Flash Attention | `FLASH_ATTENTION` |
| Prompt Caching | `PROMPT_CACHING` |
| Retrieval Budgets | `RETRIEVAL_BRANCH_TIMEOUT_SECONDS`, `RETRIEVAL_HYBRID_TIMEOUT_SECONDS` |
| Qdrant Upsert Batch | `QDRANT_UPSERT_BATCH` |
| Context Compression | `CONTEXT_COMPRESSION_ENABLED`, `CONTEXT_COMPRESSION_PROVIDER`, `CONTEXT_COMPRESSION_MIN_TOKENS` |
| Local LLM Params | `LOCAL_LLM_NUM_CTX`, `LOCAL_LLM_NUM_BATCH`, `LOCAL_LLM_KEEP_ALIVE`, `LOCAL_LLM_MIN_P`, `LOCAL_LLM_TOP_K`, `LOCAL_LLM_EARLY_EXIT_EOS` |
| Local LLM Load Guard | `LOCAL_LLM_MAX_CONCURRENCY` |
| Verification Thinking | `LLM_VERIFICATION_THINKING` |
| Rate Limiting & Proxy Trust | `RATE_LIMIT_PER_MINUTE`, `TRUSTED_PROXIES` |
| Tracing Opt-In | `TRUSTRAG_TRACING`, `LANGSMITH_API_KEY` |
| Reranker | `RERANKER_USE_ONNX`, `RERANKER_ONNX_MODEL_PATH`, `RERANKER_BATCH_SIZE`, `RERANKER_MAX_SEQ_LENGTH` |
| ONNX Runtime | `ONNX_PROVIDERS`, `ONNX_INTRA_OP_THREADS`, `ONNX_INTER_OP_THREADS`, `ONNX_GRAPH_OPTIMIZATION`, `ONNX_CPU_MEM_ARENA`, `ONNX_MEM_PATTERN`, `ONNX_EMBED_MICRO_BATCH` |
| Embedding model | `embedding.model` in `apps/api/config/models.yaml` (single engine, no env flag) |
| Model weights dir | `MODEL_CACHE_DIR` (ONNX embedding + reranker `.onnx` files) |

---

## Security

- **JWT** — HS256, `iss`/`aud` validation, JTI revocation denylist, 60 min expiry
- **Passwords** — bcrypt cost 12, timing-safe comparison
- **Login lockout** — MongoDB TTL collection (`failed_logins`), configurable attempts/window
- **Rate limiting** — in-process fixed window, 240 requests/minute per client per route (`RATE_LIMIT_PER_MINUTE`); auth routes add tighter caps (register 3/hour, login 5/minute); `X-Forwarded-For` is honored only from RFC1918/ULA proxies or `TRUSTED_PROXIES`
- **Prompt-injection defense** — separates `<premise>` and `<query>` XML fences, strips query override/exfiltration clauses (`ABSTAIN` on pure overrides), redacts imperative directives in retrieved context, and filters echoed directives in NLI claim verification
- **SSRF protection** — URL validation with DNS allowlist, IP pinning, host-header guard
- **MCP auth** — Service token required for all tools, prompt/model caps
- **CORS** — Origins from `CORS_ORIGINS`, credentials allowed
- **Input validation** — Pydantic v2, filename sanitization, size limits, charset detection on sample

---

## Troubleshooting

Full per-OS field guide (31-row failure table): [docs/deployment/onboarding-troubleshooting.md](docs/deployment/onboarding-troubleshooting.md).

| Issue | Fix |
|-------|-----|
| `LLM_UNAVAILABLE` (llama.cpp) | Start `./scripts/servers/start_local_llm.sh --max 1` (serves on :9931) |
| `LLM_UNAVAILABLE` (ollama) | `ollama serve` + `ollama pull <model>` |
| `LLM_UNAVAILABLE` (gemini) | Check API key, retry, or switch provider |
| `LLM_UNAVAILABLE` (MLX) | `./scripts/servers/start_mlx_server.sh` (Apple Silicon); `--check` to see which ports are up |
| `Database not initialized` | Ensure MongoDB running; check `MONGODB_URI` |
| `503 Service Unavailable` | DB not connected; check `connect_db()` in lifespan |
| OOM on 8 GB | `export OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_FLASH_ATTENTION=1 OLLAMA_MAX_LOADED_MODELS=1` |
| ONNX weights missing / stale after `git pull` | `apps/api/.venv/bin/python scripts/setup/bootstrap.py` (`--verify` to check, `--force` to rebuild) |
| ONNX export fails (`No module named 'onnxscript'` / `torch` / `onnx`) | Reinstall export deps: `cd apps/api && .venv/bin/pip install -e ".[local-models]"`, then re-run bootstrap |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) (workflow: `READ → PLAN → BUILD → VERIFY → FIX → DOCUMENT → NEXT`; model IDs in `apps/api/config/models.yaml`, secrets in `.env` only; conventional commits `feat:`/`fix:`/`docs:`/`test:`/`refactor:`). Security policy: [SECURITY.md](SECURITY.md).

```bash
python scripts/serve.py doctor        # cross-platform prerequisite check
./scripts/setup/setup.sh              # deeper POSIX-only setup check
cd apps/api && ruff check app/ tests/ && python3 -m pytest -v
cd apps/web && npm run lint && npm test
```

---

## Note

- For **macOS**, use [MLX on native Apple Silicon](docs/deployment/performance-guide.md#4-mlx-on-apple-silicon) or llama.cpp on Intel.
- For **Linux**, start MongoDB and the configured inference server before launching the app.
- For **Windows**, the native PowerShell launcher is supported (`scripts\serve.ps1`); WSL2 is optional, not required.
- Docker Compose expects MongoDB and the configured inference server to be reachable via `host.docker.internal`; Qdrant runs in Compose.
