# TRUSTRAG — Deployment Guide

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Environment Variables](#environment-variables)
3. [Local Development](#local-development)
4. [MongoDB Atlas Setup](#mongodb-atlas-setup)
5. [Qdrant Cloud Setup](#qdrant-cloud-setup)
6. [Gemini API Setup](#gemini-api-setup)
7. [Backend Deployment](#backend-deployment)
8. [Frontend Deployment](#frontend-deployment)
9. [CORS Configuration](#cors-configuration)
10. [Health Checks](#health-checks)
11. [Indexing & Re-indexing](#indexing--re-indexing)
12. [Troubleshooting](#troubleshooting)

---

## Prerequisites

- Python 3.11+
- Node.js 22+
- Docker + Docker Compose (for local dev)
- Git

---

## Environment Variables

Copy `.env.example` to `.env` and fill in what you need (split responsibilities: secrets/endpoints here; model IDs and providers in `apps/api/config/models.yaml`):

```bash
cp .env.example .env
```

| Variable | Required | Description |
|----------|----------|-------------|
| `MONGODB_URI` | Yes | MongoDB Atlas or local connection string |
| `MONGODB_DATABASE` | Yes | Database name (default: `trustrag_db`) |
| `QDRANT_URL` | Yes | Qdrant URL: `local` (embedded) or `http://localhost:6335` |
| `QDRANT_API_KEY` | Prod only | Qdrant Cloud API key |
| `JWT_SECRET` | Yes | Min 32-char random secret |
| `CORS_ORIGINS` | Yes | Comma-separated allowed origins |
| `GEMINI_API_KEY` | Conditional | Only if models.yaml uses gemini AND the `cloud` extra is installed |
| `TAVILY_API_KEY` | No | Required for opt-in Tavily web search (with the `cloud` extra) |
| `HF_TOKEN` | No | Read-only token to avoid Hub rate-limits on embedding download |
| `APP_ENV` | No | `development` (default) + `staging`/`production` |
| `LOG_LEVEL` | No | `INFO` (default) |
| `JWT_EXPIRY_MINUTES` | No | JWT lifetime, default 60 |
| `RATE_LIMIT_PER_MINUTE` | No | Global abuse guard per client per route, default 240. Auth routes add tighter caps (register 3/hour, login 5/minute) |
| `MODEL_CACHE_DIR` | No | Where the ONNX weights live, default `apps/api/.model_cache` |
| `LOCAL_LLM_MAX_CONCURRENCY` | No | Concurrent local generations, default 1 (raise only on parallel servers) |
| `AI_PROVIDER`, `*_MODEL`, `*_BASE_URL`, `EMBEDDING_DIM` | No | Per-deploy overrides; env wins over models.yaml/ports.yaml (see `.env.example`) |
| `FUSED_DECOMPOSE_VERIFY` | No | `1`/`0` kill-switch for the fused decompose+verify fast path |
| `MAX_ANALYSIS_SECONDS` | No | Deadline between pipeline stages, default 600 (`0` disables) |
| `MALLOC_ARENA_MAX`, `TOKENIZERS_PARALLELISM` | No | Allocator tuning (`1`, `false`) to cut glibc/tokenizer RAM overhead |
| `OLLAMA_KV_CACHE_TYPE`, `OLLAMA_FLASH_ATTENTION`, `OLLAMA_MAX_LOADED_MODELS`, `OLLAMA_NUM_PARALLEL` | No | Ollama **server** memory tuning — set in the shell before `ollama serve`, not read by the backend |

<!-- AUTO-GENERATED: env-vars -->
> Generated from `.env.example` and `apps/api/app/config/settings.py`. Keep it in sync
> with the code — a variable that is not in the code does nothing.

The full list of optional knobs lives in [`.env.example`](../../.env.example). Every
line there is commented out except the ones you actually need to fill in.

Generate a strong JWT secret:
```bash
python -c "import secrets; print(secrets.token_hex(64))"
```

---

## Local Development

### Option 1: Docker Compose (recommended)

The API runs in a Linux container, so `auto` selects llama.cpp even on an
Apple Silicon Docker host. Start the model server separately; Compose points
inference URLs at `host.docker.internal`. To use a Mac-hosted MLX server, set
`AI_PROVIDER=mlx` in the root `.env`. Verify the selected endpoint is reachable
from the API container and keep unauthenticated model servers off public networks.

```bash
# 1. Set up environment
cp .env.example .env
# Set JWT_SECRET in .env; set GEMINI_API_KEY only if using Gemini.
# Compose overrides MONGODB_URI and QDRANT_URL to use host MongoDB and container Qdrant.

# 2. Start services
docker compose up

# 3. Verify
curl -fsS http://localhost:8000/api/v1/health/ready
# Frontend: http://localhost:5173
```

### Option 2: Manual (local-first lean setup)

Start MongoDB and configure `.env` for your storage endpoints. Install the
API package first: both Bash inference launchers use the backend virtualenv
for configuration. From the repo root on macOS or Linux:

```bash
python3.11 -m venv apps/api/.venv
apps/api/.venv/bin/python -m pip install -e 'apps/api[dev,local-models]'
(cd apps/web && npm ci)
```

Then start the [configured inference server](../../README.md#supported-llm-providers)
in a separate terminal. See the [macOS](../../README.md#2a-macos),
[llama.cpp](../../README.md#llamacpp-on-macos-linux-and-wsl), or
[native Windows](../../README.md#2c-windows-powershell) steps. On macOS or
Linux, finish from the repo root:

```bash
apps/api/.venv/bin/python scripts/setup/bootstrap.py
(cd apps/api && .venv/bin/python -m uvicorn app.main:app --reload --port 8000)
```

In another terminal, run `cd apps/web && npm run dev` from the repo root.

> **Embeddings:** TRUSTRAG runs one local embedding engine — ONNX BGE (`BAAI/bge-small-en-v1.5`, 384d) from `embedding.model` in `models.yaml`. Zero cloud cost, zero keys, no provider choice. One-time fetch with `apps/api/.venv/bin/python scripts/setup/bootstrap.py`. Cloud embeddings were removed.
>
> **OCR:** scanned/image PDF pages fall back to local RapidOCR-ONNX (`rapidocr-onnxruntime`, a default `pyproject.toml` dependency reusing the shipped `onnxruntime` — no Dockerfile change, no system binaries). Models download once to `~/.onnx` on the first scanned page and are cached afterwards: **pre-warm on deploy** (ingest one scanned PDF) or the first scanned upload stalls on the download. Disable per-deploy with `ingestion.ocr.enabled: false` in `models.yaml` if scanned input is out of scope.
>
> **Re-index windows (combine into one operator re-upload):** pre-IDF Qdrant collections recreate empty on next init (sparse values are scoring-incompatible); the newline-preserving normalization change shifts chunk text/embeddings; switching `ingestion.chunking_strategy` changes boundaries. All three require document re-upload.

---

## MongoDB Atlas Setup

1. Create a free account at [mongodb.com/atlas](https://www.mongodb.com/atlas)
2. Create a **free M0 cluster** (512MB storage — sufficient for MVP)
3. Create a database user with read/write access
4. Whitelist your IP address (or `0.0.0.0/0` for development — not recommended for production)
5. Get the connection string: `Clusters → Connect → Connect your application → Python`
6. Set `MONGODB_URI` in `.env`

> **Free tier note:** M0 clusters have a 500 connections limit and no dedicated RAM. Sufficient for MVP.

---

## Qdrant Cloud Setup

For production, use Qdrant Cloud free tier:

1. Create account at [cloud.qdrant.io](https://cloud.qdrant.io)
2. Create a free cluster (1GB storage)
3. Get the cluster URL and API key
4. Set `QDRANT_URL` and `QDRANT_API_KEY` in `.env`

For local development, use the Docker Compose Qdrant service:
```
QDRANT_URL=http://localhost:6335
QDRANT_API_KEY=   # empty = no auth
```

---

## Gemini API Setup

Follow these steps only if you select Gemini. The default stack uses local MLX or llama.cpp plus ONNX BGE embeddings and does not need a cloud inference key.

1. Go to [Google AI Studio](https://aistudio.google.com/app/apikey)
2. Create an API key (free tier available)
3. Set `GEMINI_API_KEY` in `.env`
4. Verify the configured model ID (`gemini-3.5-flash-lite` by default in `apps/api/config/models.yaml`) is available for your API key

> **Model ID verification:** Run `python -c "from app.llm.model_registry import get_llm; print(get_llm())"` after setting up credentials.

---

## Backend Deployment

### Render.com (Recommended — free tier)

Render provides free Docker web service hosting with zero credit-card setup hurdles and automatic SSL.

> 💡 **If you already have a Render account using Google Login**:
> 1. **Option A (Link GitHub)**: In Render Dashboard, click your Profile Avatar (top-right) → **Account Settings** → **Connected Accounts** → click **Connect GitHub**. Then deploy via **Blueprint** (`render.yaml`).
> 2. **Option B (Public Git URL)**: Click **New +** → **Web Service** → paste public URL `https://github.com/MaithreshVaddi-27/TrustRAG` → select the branch you intend to deploy.

#### Method 1: Web Service Deploy via Dockerfile (Fastest)
Deploy directly using `apps/api/Dockerfile`:
1. Log in to [render.com](https://render.com) using your Google or GitHub account.
2. In the Render Dashboard, click **New +** → **Web Service**.
3. Select your repository: `TrustRAG` and the branch you intend to deploy.
4. Configure the environment variables:
   - `JWT_SECRET`: *(auto-generated by Render)*
   - `GEMINI_API_KEY`: *(only if models.yaml uses gemini)*
   - `MONGODB_URI`: Paste your MongoDB Atlas connection string
   - `QDRANT_URL`: Paste your Qdrant cluster URL
   - `QDRANT_API_KEY`: Paste your Qdrant API key
5. Click **Apply**.
6. Render builds the container and provisions your live HTTPS URL:
   ```
   https://trustrag-api.onrender.com
   ```
7. Verify health:
   ```bash
   curl https://trustrag-api.onrender.com/api/v1/health
   ```

### Google Cloud Run (Alternative for GCP Users)

```bash
docker build -t trustrag-api ./apps/api
docker run -p 8000:8000 --env-file .env trustrag-api
```

---

## Frontend Deployment

### Cloudflare Pages (Recommended for Production)

Cloudflare Pages serves the built frontend from its global CDN. Every push gets a preview URL automatically, and you can attach a custom domain later.

> 💡 **If you already have a Cloudflare account using Google Login**:
> Log in with your Google account, then click **Connect to Git** to link GitHub to your Cloudflare account, OR deploy directly via `npx wrangler pages deploy dist`.

#### Method A: Git Integration (Recommended)
1. Log in to the [Cloudflare Dashboard](https://dash.cloudflare.com/) using your Google account and navigate to **Workers & Pages** → **Create application** → **Pages** → **Connect to Git**.
2. Select your `TrustRAG` repository.
3. Configure the build parameters:
   - **Project name**: `trustrag`
   - **Production branch**: the branch you intend to deploy
   - **Framework preset**: `Vite`
   - **Root directory**: `apps/web`
   - **Build command**: `npm run build`
   - **Build output directory**: `dist`
4. Under **Environment variables**, set:
   - `VITE_API_URL`: `https://trustrag-api.onrender.com` (your live Render backend URL).
5. Click **Save and Deploy**.

#### Method B: Direct Upload via Wrangler CLI
```bash
cd apps/web
npm install
VITE_API_URL="https://trustrag-api.onrender.com" npm run build
npx wrangler pages deploy dist --project-name trustrag
```

#### SPA Routing & Security Headers
The repository automatically includes:
- `apps/web/public/_redirects`: Routes all SPA paths (`/playground`, `/knowledge-bases`, `/evidence`, `/claims`, etc.) to `/index.html 200` without 404s.
- `apps/web/public/_headers`: Enforces `X-Frame-Options: DENY`, `nosniff`, and cache rules on immutable static bundles.

### Vercel / Netlify (Alternative)

- Root directory: `apps/web`
- Build command: `npm run build`
- Output directory: `dist`
- Environment variable: `VITE_API_URL=https://your-cloud-run-url.a.run.app`

---

## CORS Configuration

Set `CORS_ORIGINS` to match your frontend URL:

```env
# Development
CORS_ORIGINS=http://localhost:5173

# Production
CORS_ORIGINS=https://trustrag.netlify.app

# Multiple origins
CORS_ORIGINS=https://trustrag.netlify.app,https://trustrag.vercel.app
```

---

## Health Checks

Use `/api/v1/health/ready` for readiness. It returns HTTP 503 when MongoDB or Qdrant is unhealthy. The informational `/api/v1/health` can return HTTP 200 with `status: degraded`. Neither tests inference.

```bash
# Public informational health, no auth
GET /api/v1/health

# Expected response
{
  "status": "ok",
  "timestamp": "2026-09-12T10:00:00Z",
  "app": "TRUSTRAG",
  "version": "0.1.0"
}

# Detailed health (services, models, hardware) — requires Bearer JWT
GET /api/v1/health/detailed
# curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/health/detailed
```

---

## Indexing & Re-indexing

MongoDB indexes are created automatically on startup (idempotent).

When you change the embedding model in `models.yaml`:
1. Increment `embedding.version`
2. All existing Qdrant collections become stale
3. Re-ingest documents: delete the old Qdrant collection and re-upload documents
4. The system will detect embedding version mismatches and warn

The same re-upload applies when the **sparse config changes** (pre-IDF collections
recreate empty on next init), when **normalization/chunking changes** (chunk text and
embeddings shift), or when switching **`ingestion.chunking_strategy`**. Combine all
three into a single operator re-upload window.

---

## Pre-Production Checklist & Rollback (Phase 13)

Run these checks against the release candidate. The September 19, 2026 numbers are historical results from `ca10bb6`.

### Pre-deploy
- [ ] Run `python -m pytest tests/ -q` in the activated API virtualenv from `apps/api` and check the result.
- [ ] `ruff check app/ tests/` + `ruff format --check` clean
- [ ] `uv lock --check` clean (direct deps only: no `hvac`/`orjson` pins)
- [ ] No DB migration needed (Mongo schemaless + idempotent indexes; Qdrant
  collections self-migrate on IDF-config mismatch — re-upload KB docs instead)
- [ ] Kill-switches known (all safe defaults; flip via env or `models.yaml`):
  | Flag | Off state |
  |---|---|
  | `FUSED_DECOMPOSE_VERIFY=0` | Classic decompose→batch verification path |
  | `pre_request_budget_enforcement: false` | Over-budget queries run instead of 422 |
  | `retrieval.query_router.enabled: false` | Single hybrid call, no fan-out |
  | `reranker.enabled: false` (default) | RRF order, no cross-encoder |
- [ ] Rollback plan ready: KB-level `POST /knowledge-bases/{id}/rollback/{snap}`
  for bad ingests; `git revert` + redeploy for bad code (no migrations to unwind)

### Deploy verification (staging = local stack, then prod)
- [ ] `GET /api/v1/health/ready` returns HTTP 200 and `status: ok` (public, used by Compose)
- [ ] k6 gate: `API_BASE_URL=<backend> k6 run load-test/smoke.js` → 0% failed,
  p95 < 300ms (measured 2026-09-19: 7282 reqs, 0.00% failed, p95 9.28ms —
  includes `/metrics` + `/analyses` read paths)
- [ ] Key flows live: register → login → create KB → upload → analysis completes
- [ ] `GET /api/v1/metrics` exposes `trustrag_*` counters (public, no secrets)

### Rollback triggers (decide before deploy, not during)
- HTTP error rate > 1% sustained 5 min
- k6/API p95 latency > 300ms sustained
- `/health` reports `degraded` (Mongo/Qdrant down)
- Abstention rate spikes vs the `docs/evaluation/methodology.md` baseline row
- Any 5xx on auth/upload/analyses creation paths

### Observability
- `GET /api/v1/metrics` — Prometheus exposition (request counts/latency,
  analyses by status, recovery by strategy, claim verdicts, token estimates,
  budget rejections). Scrape it; alert on the triggers above.
- `GET /api/v1/health/detailed` (authed) — services, models, RSS, NLI metrics.
- Every response carries `X-Response-Time`; requests slower than 500ms are
  trace-logged server-side.

---

## Troubleshooting

### API returns 503 on startup

Check MongoDB connectivity (detailed endpoint needs auth):
```bash
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/health/detailed | jq .services
# Look for "mongodb": "degraded"
```

Verify `MONGODB_URI` is correct and Atlas IP whitelist includes your server IP.

### Embedding latency & zero-GPU operation

TRUSTRAG uses one local embedding engine — ONNX BGE (`BAAI/bge-small-en-v1.5`, 384d, torch-free ONNX Runtime) — zero cloud cost and zero required credentials. CPU hosts run cleanly; an in-memory thread-safe LRU cache serves repeat queries instantly.

```bash
# One-time fetch/export (needs the backend venv + network, once)
apps/api/.venv/bin/python scripts/setup/bootstrap.py
```

Knowledge bases indexed with a retired embedding model must be re-uploaded.

> **Docker note:** the API image ships `onnxruntime` but neither PyTorch nor model
> weights. Run bootstrap on the host before starting Compose. The API mounts
> `./apps/api/.model_cache` read-only at `/app/.model_cache`.
> The tokenizer still downloads from the Hub on first boot (pinned revision).

### Local model server offline

- Native Apple Silicon macOS: start MLX with `./scripts/servers/start_mlx_server.sh`.
- Other platforms: start llama.cpp with `./scripts/servers/start_local_llm.sh` or use the [native Windows command](../../README.md#2c-windows-powershell).
- For opt-in Ollama: start `ollama serve` if Ollama is not already running.
- Confirm the selected provider and exact model ID with authenticated `GET /api/v1/models/providers`. A healthy storage check does not prove inference works.

### Gemini API errors (only when a Gemini provider/model is selected)

- Verify `GEMINI_API_KEY` is set
- Verify the configured Gemini model ID (default `gemini-3.5-flash-lite`) is available in your region/plan at [AI Studio](https://aistudio.google.com)
- Check rate limits (Gemini free tier: 15 RPM, 1M tokens/day)

### CORS errors in browser

Ensure `CORS_ORIGINS` in `.env` exactly matches your frontend origin (including protocol and port).
