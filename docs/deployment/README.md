# Operating CiteLatch

For development, use the [native setup](../../README.md#installation). For a hosted deployment, review the [release checklist](deployment-guide.md) and [rollback procedure](deployment-runbook.md) first. The checked-in Compose file starts a development web server.

## Environment Variables

Follow the [setup for your shell](../../README.md#1-prepare-the-project) to create the root `.env` without replacing an existing file. Restart the API after changing settings.

| Variable | Required | Description |
|----------|----------|-------------|
| `MONGODB_URI` | Yes | MongoDB Atlas or local connection string |
| `MONGODB_DATABASE` | No | Database name (default: `trustrag_db`) |
| `QDRANT_URL` | No | The template sets `local` for embedded storage. Without an override, the native API expects `http://localhost:6333`. |
| `QDRANT_API_KEY` | Production or authenticated server | Required on production startup and for servers that require authentication |
| `JWT_SECRET` | Yes | Min 32-char random secret |
| `CORS_ORIGINS` | No | Comma-separated allowed origins |
| `GEMINI_API_KEY` | Conditional | Required when using Gemini, along with the `cloud` extra |
| `TAVILY_API_KEY` | No | Required for opt-in Tavily web search (with the `cloud` extra) |
| `HF_TOKEN` | No | Read-only token to avoid Hub rate-limits on embedding download |
| `APP_ENV` | No | `development` (default) + `staging`/`production` |
| `LOG_LEVEL` | No | `INFO` (default) |
| `JWT_EXPIRY_MINUTES` | No | JWT lifetime, default 60 |
| `RATE_LIMIT_PER_MINUTE` | No | Client ceiling across routes and per normalized route, default 240. Auth routes add tighter caps (register 3/hour, login 5/minute) |
| `MODEL_CACHE_DIR` | No | Where the ONNX weights live, default `apps/api/.model_cache` |
| `LOCAL_LLM_MAX_CONCURRENCY` | No | Concurrent local generations. Defaults depend on RAM. Use 1 for serial servers. |
| `AI_PROVIDER`, `*_MODEL`, `*_BASE_URL` | No | Per-deploy overrides; env wins over models.yaml/ports.yaml (see `.env.example`) |
| `FUSED_DECOMPOSE_VERIFY` | No | `1`/`0` kill-switch for the fused decompose+verify fast path |
| `MAX_ANALYSIS_SECONDS` | No | Deadline between pipeline stages, default 600 (`0` disables) |
| `MALLOC_ARENA_MAX`, `TOKENIZERS_PARALLELISM` | No | Allocator tuning (`1`, `false`) to cut glibc/tokenizer RAM overhead |
| `OLLAMA_KV_CACHE_TYPE`, `OLLAMA_FLASH_ATTENTION`, `OLLAMA_MAX_LOADED_MODELS`, `OLLAMA_NUM_PARALLEL` | No | Ollama **server** memory tuning — set in the shell before `ollama serve`, not read by the backend |

See the [environment template](../../.env.example) for optional settings and [model preferences](../../README.md#supported-llm-providers) for discovery rules.

## Docker Compose

The [Compose file](../../docker-compose.yml) starts the API on port 8000 and Vite on 5173. It binds the host’s exported `apps/api/.model_cache` read-only. Prepare the weights on the host before starting containers. The [runtime image](../../apps/api/Dockerfile) installs the base dependencies. A native installation of the optional `cloud` extra does not add it to that image.

| Dependency | How the API container connects |
|---|---|
| MongoDB | `DOCKER_MONGODB_URI` overrides `mongodb://host.docker.internal:27017`. The project does not define a MongoDB container. |
| Qdrant | Embedded by default with a named data volume. For the optional `qdrant` profile, set `DOCKER_QDRANT_URL=http://qdrant:6333` and enable the profile. The host HTTP mapping is 6335. |
| Inference | The API runs on Linux, so `auto` selects llama.cpp. For host MLX set `AI_PROVIDER=mlx`. The default container URLs use `host.docker.internal`. An explicit loopback override in `.env` would direct requests back into the API container. |

Check that host services accept connections from the container network without opening them to the public. Keep a single API process when using embedded Qdrant. Follow the [Compose commands](../../README.md#docker-compose) and check [readiness](http://localhost:8000/api/v1/health/ready) before uploading data.

## Frontend and browser sessions

For native development, leave both API origins in the [web template](../../apps/web/.env.example) blank. The Vite proxy forwards `/api`. For a separate frontend build set `VITE_API_URL` to the API origin without `/api/v1`, rebuild, and allow the exact frontend origin in `CORS_ORIGINS`. `VITE_API_BASE_URL` is a fallback. Only put public settings in the web build.

Prefer a single browser origin. Test sign-in, reload, a write and logout after deploying. An allowed CORS origin alone cannot make cookies available across unrelated sites.

## Indexing and recovery

Store original files separately. Before changing the embedding model, chunk boundaries or vector schema, back up both stores and index a new knowledge base. Verify representative searches, source identity and document versions before switching traffic.

The [Qdrant client](../../apps/api/app/persistence/qdrant/__init__.py) rejects a detected pre-IDF collection by default. `ALLOW_QDRANT_RECREATE=1` permits deletion and recreation of an incompatible collection. Leave it unset during normal operation. A new empty collection cannot recover the original data.

For startup symptoms, see [troubleshooting](onboarding-troubleshooting.md). For latency and memory, see [performance](performance-guide.md).
