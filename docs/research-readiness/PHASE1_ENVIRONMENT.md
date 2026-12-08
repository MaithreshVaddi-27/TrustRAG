# Phase 1 — Environment Inspection

**Date:** 2026-12-08 · **Branch:** `feature/trustrag-refined` (ahead 3 of `origin/feature/trustrag-refined`) ·
**Inspector role:** Senior Backend / DevOps Engineer · **Status:** Awaiting approval — no fixes or next phase started.

No source code, dependency, or configuration file was modified during this inspection.
All pre-existing working-tree changes were preserved untouched, and disposable test records created in local MongoDB/embedded Qdrant during the end-to-end probe (§7) are isolated to the local dev store.

Pre-existing working-tree state (preserved):

```text
 M scripts/eval/run_baseline_eval.py
?? apps/api/tests/eval/test_baseline_runner.py
?? apps/api/trustrag-brave-festival-guide.txt
?? docs/research-readiness/   (FRONTEND_AUDIT.md, PROGRESS.md, REMEDIATION_PLAN.md, PHASE1_ENVIRONMENT.md)
```

---

## 1. Host & Toolchain

| Item | Observed Value | Required / Expected | Verdict |
|---|---|---|---|
| OS / Arch | macOS 27.2.1 (`26B131`), Darwin 27.2.0, `arm64` | macOS Apple Silicon | OK |
| CPU / RAM | Apple M2, 8 cores, **8 GB RAM** (`8589934592` B) | 8 GB min, lean tier | **At floor** (lean tier) |
| Swap | `vm.swapusage`: 5120 MB total / 4050 MB used initially → 6144 MB total / 4737 MB used after probes | — | High swap pressure on 8 GB host |
| Disk | 460 GiB total, **227 GiB available** (`48%` used) | ~8 GB free | OK |
| Python (backend venv) | `3.11.15` (`apps/api/.venv/bin/python`) | `>=3.11,<3.13` (`pyproject.toml`) | OK (`pip check` clean) |
| Python (system) | `3.12.16` (`/opt/homebrew/opt/python@3.12/libexec/bin/python3`) | — | Not used by backend |
| Node / npm | `v24.22.1` / `12.2.3` | `node >=22.0.0` (`package.json`) | OK |
| `uv` | `/opt/homebrew/bin/uv` | Optional package manager | OK |
| MongoDB | `mongod` **v9.0.8** + `mongosh` (`/opt/homebrew/bin/`) | Spec / README mentions 7.0 | Works; ahead of documented 7.0 (§8.1) |
| Ollama | `/opt/homebrew/bin/ollama`, client `0.40.21` | Optional local LLM | OK (stopped initially) |
| llama.cpp | `llama-server` `1.1.1` (`build 12977`, commit `1579b0254`) | Optional local GGUF router | OK |
| MLX | `mlx_lm.server` via pipx venv (**Python 3.15.2**, `mlx 0.32.4`, `mlx-lm 0.32.2`, `transformers 5.21.0`, `huggingface-hub 2.3.0`) | Apple Silicon default runtime | OK, separate unpinned env (§8.3) |
| Docker | `/Applications/Docker.app/Contents/Resources/bin/docker` (`29.10.1`), not on default `PATH` | Excluded per user instruction | **NOT TESTED** (native non-Docker path selected) |

### Dependencies & Caches

- `apps/api/.venv` (`2.5 GB`): `apps/api/.venv/bin/python -m pip check` → `No broken requirements found.`
  - Core packages verified: `fastapi 0.141.1`, `uvicorn 0.52.4`, `langchain 1.3.18`, `langgraph 1.2.11`, `onnxruntime 1.30.0`, `transformers 5.16.1`, `pydantic 2.13.5`, `qdrant-client 1.19.0`, `motor 3.7.1`, `pymongo 4.17.0`, `rapidocr-onnxruntime 1.4.4`, `pytest 9.2.0`, `mypy 2.4.1`.
  - `cloud` extra installed: `langchain-google-genai 4.5.2`, `tavily-python 0.8.5`.
  - `local-models` extra **not** installed (`torch`, `sentence-transformers`, `onnx` missing by design — ONNX Runtime is the sole active embedding/reranker runtime).
  - `ruff` **not** installed inside `apps/api/.venv` (available globally at `/opt/homebrew/bin/ruff`).
  - `mlx-lm` **not** installed inside `apps/api/.venv` (served externally from pipx).
- `apps/web/node_modules` (`251 MB`): Vite `v6.4.6` ready.
- `apps/api/.model_cache` (`215 MB`): `bge-small-en-v1.5.onnx` (128 MB) + `reranker-ms-marco-MiniLM-L-6-v2_int8.onnx` (87 MB).
- `~/.cache/huggingface` (`23 GB`): 17 cached Hugging Face model directories (8 MLX models, 6 GGUF repos, BGE-small, MS-MARCO MiniLM, Qwen3.5-0.8B-Base).

---

## 2. Configuration Resolution

Canonical sources: `config/ports.yaml` → `apps/api/config/models.yaml` (`config_version: "1.30"`) → root `.env` (no `apps/api/.env`) + `apps/web/.env`.

- `python3 scripts/checks/apply_ports.py --check` → **exit 0** (no port drift).
- `apps/api/.venv/bin/python scripts/serve.py doctor` → **9/9 prerequisite checks PASS** (`ports registry`, `root .env`, `backend venv python`, `npm`, `frontend deps`, `dev proxy unblocked`, `onnx models`, `mongod`, `ollama`).
- Canonical ports (`config/ports.yaml`): `backend=8000`, `frontend=5173`, `mlx=8080`, `llamacpp=9931`, `ollama=11434`, `mongodb=27017`, `qdrant_http_host=6335` (`6333`), `qdrant_grpc_host=6336` (`6334`).

Resolved effective backend configuration (`Settings` + `ModelConfig` + startup log):

```text
app_env=development
mongodb_uri=mongodb://localhost:27017  mongodb_database=trustrag_db
qdrant_url=local  qdrant_api_key=<empty>
llm_provider=mlx  llm_model=mlx-community/Llama-3.2-3B-Instruct-4bit
verification_provider=mlx  verification_model=mlx-community/Llama-3.2-3B-Instruct-4bit
deep_reasoning_mode=False  deep_reasoning_model=qwen3:1.7b
embedding_model=BAAI/bge-small-en-v1.5 (ONNX, 384-d, CPUExecutionProvider)
reranker_enabled=False  reranker_model=cross-encoder/ms-marco-MiniLM-L-6-v2 (use_onnx=True)
ocr_enabled=True  ocr_dpi=300  qdrant_quantization=False
```

`.env` inventory (values redacted):
- `JWT_SECRET`: set (len 49; satisfies `>=32` requirement)
- `CORS_ORIGINS`: `http://localhost:5173`
- `GEMINI_API_KEY`: **set** (len 39)
- `TAVILY_API_KEY`: empty (len 0)
- `HF_TOKEN`: empty (len 0)
- `MONGODB_URI`: `mongodb://localhost:27017`, `MONGODB_DATABASE`: `trustrag_db`
- `QDRANT_URL`: `local`, `QDRANT_API_KEY`: empty (len 0)
- `apps/web/.env`: `VITE_API_URL=` (empty — Vite dev proxy routes `/api`), `VITE_BACKEND_PORT=8000`.

---

## 3. Model & Runtime Registry (Configured vs. Available)

Every configured LLM, embedding model, reranker, and inference runtime was checked with its exact configured model ID (no silent substitution).

### LLMs & Runtimes

| Runtime / Provider | Base URL / Transport | Configured Default(s) (`models.yaml`) | Locally Present / API Status | Direct Probe Result |
|---|---|---|---|---|
| **MLX** (active default) | `http://127.0.0.1:8080/v1` | `mlx-community/Llama-3.2-3B-Instruct-4bit` (gen + verification) | `/v1/models` 200 lists 8 HF-cached models incl. default | `POST /v1/chat/completions` (`Llama-3.2-3B-Instruct-4bit`) → `200` `'OK'` in **0.82 s**; also completed E2E RAG |
| **Ollama** | `http://localhost:11434` | `gemma3:1b` (default), `qwen3:1.7b` (`deep_reasoning_model`) | `ollama list` / `/api/tags`: `gemma3:1b` (815 MB), `qwen3:1.7b` (1.4 GB). YAML comments also list `Impulse2000/smollm3:3b-q4_K_M`, `granite4.2:3b-q4_K_M` — **not installed** | `gemma3:1b` `/api/chat` → `200` `'OK'` in **1.17 s**. `qwen3:1.7b` `/api/chat` → `200` `''` in **2.17 s** (`num_predict=16` consumed in thinking trace; 1.5 GB GPU in `ollama ps`) |
| **llama.cpp** | `http://127.0.0.1:9931/v1` | `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` | `/v1/models` 200 lists 5 cached GGUFs incl. default. YAML comments & `/models/hardware` recommendation (`ibm-granite/granite-4.0-h-1b-GGUF:Q4_K_M`, `granite-4.2-3b`, `EXAONE-3.5-2.4B`) — **not in HF cache** | `POST /v1/chat/completions` (`LFM2.5-1.2B-Instruct-GGUF:Q4_K_M`) → `200` `'OK'` in **3.19 s** (`267.73 tok/s` prompt, `87.79 tok/s` gen) |
| **Gemini (Cloud)** | Google GenAI API | `gemini-3.5-flash-lite`; allowlist: `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-2.5-flash`, `gemini-2.5-pro` | `GEMINI_API_KEY` set; `/api/v1/models/providers` `connected: true`; `models.list()` (28 models) confirms **all 7 allowlisted models PRESENT** | `generate_content` (`gemini-3.5-flash-lite`) → `'OK'` |

### Embeddings, Reranker & OCR

| Component | Configured (`models.yaml`) | Verification |
|---|---|---|
| **Embedding** | `BAAI/bge-small-en-v1.5` (ONNX, 384-d, `CPUExecutionProvider`) | `get_embedding_model().embed_query(...)` → **384-d vector in 1.3 s**; backend pre-warms at startup (`rss_mb=399.08`) |
| **Reranker** | `cross-encoder/ms-marco-MiniLM-L-6-v2`, `use_onnx: true`, `enabled: false`, `top_k: 20` | `get_reranker()` returns `None` by config; direct `ONNXCrossEncoder` on `reranker-ms-marco-MiniLM-L-6-v2_int8.onnx` scored `[6.5011816, -11.12813]` in **0.1 s** |
| **OCR** | RapidOCR-ONNX (`enabled: true`, `dpi: 300`, `min_confidence: 0.5`) | `rapidocr-onnxruntime 1.4.4` installed; no scanned PDF probed |

---

## 4. Component Classification

| # | Component | Classification | Evidence |
|---|---|---|---|
| 1 | MongoDB `9.0.8` (native, `:27017`) | **WORKING** | Started via `serve.py` (`pid 67534`); `mongosh` ping `1`; `/api/v1/health/ready` `mongodb:ok`; E2E persisted |
| 2 | Backend FastAPI (`:8000`) | **WORKING** | Started via `serve.py` (`pid 67537`); `/api/v1/health` 200; `/api/v1/health/ready` 200; `/docs` 200; `/api/v1/metrics` 200; clean startup log (`399.08 MB` RSS post-warmup). Note: root `/metrics` returns 404 |
| 3 | Frontend Vite dev (`:5173`) | **WORKING** | Started via `serve.py` (`pid 67540`); Vite `v6.4.6` ready in `259 ms`; `/` 200; `/api/v1/health/ready` via Vite proxy 200 |
| 4 | Qdrant embedded (`QDRANT_URL=local`) | **WORKING** | `/api/v1/health/ready` `qdrant:ok`; E2E document upload, chunk embedding, and hybrid retrieval succeeded |
| 5 | MLX server (`:8080`) + `Llama-3.2-3B-Instruct-4bit` | **WORKING** | `start_mlx_server.sh` up (`pid 68408`); `/v1/models` 200 (8 cached models); chat probe `'OK'` in 0.82 s; E2E RAG completed |
| 6 | MLX other 7 HF-cached models | **INCONCLUSIVE** | Listed in `/v1/models` & HF cache; no per-model generation probe |
| 7 | Ollama (`:11434`) + `gemma3:1b` | **WORKING** | Started, probed (`'OK'` in 1.17 s), and stopped cleanly to save RAM |
| 8 | Ollama `qwen3:1.7b` (deep reasoning) | **INCONCLUSIVE** | Loaded in GPU (`1.5 GB`) and returned HTTP 200 in 2.17 s, but `content` was `''` under `num_predict=16` due to default thinking-token trace |
| 9 | llama.cpp router (`:9931`) + `LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` | **WORKING** | `start_local_llm.sh` started, `/v1/models` 200 (5 GGUFs), chat probe `'OK'` in 3.19 s, stopped cleanly |
| 10 | llama.cpp other 4 cached GGUFs | **INCONCLUSIVE** | Listed by router `/v1/models`; no per-model generation probe |
| 11 | Gemini Cloud (`gemini-3.5-flash-lite` + 6 allowlist models) | **WORKING** | `models.list()` confirmed all 7 allowlisted models present; `gemini-3.5-flash-lite` generated `'OK'` |
| 12 | Embedding ONNX (`BAAI/bge-small-en-v1.5`) | **WORKING** | 384-d vector in 1.3 s + E2E ingestion & retrieval |
| 13 | Reranker ONNX (`ms-marco-MiniLM-L-6-v2`) | **WORKING** (direct) / **NOT TESTED** (in-pipeline) | Direct `ONNXCrossEncoder` scored `6.50` vs `-11.13` in 0.1 s; disabled in `models.yaml` (`enabled: false`) |
| 14 | Auth → KB → Ingest → Analyse (E2E) | **WORKING** | §7 |
| 15 | Venv console scripts (`pip` / `uvicorn` directly) | **FAILED** | Stale shebang pointing to `/Users/maithresh/Downloads/TrustRAG/apps/api/.venv/bin/python3.12`; `python -m pip` / `python -m uvicorn` work |
| 16 | Docker / Compose stack & Qdrant container | **NOT TESTED** | Excluded per user directive to use native Vite/Python/local servers |
| 17 | Tavily web search | **NOT TESTED** | `TAVILY_API_KEY` empty; E2E ran with `enable_web_search: false` |
| 18 | OCR fallback (RapidOCR) | **NOT TESTED** | Package installed; no scanned PDF ingested |
| 19 | Frontend production build & test suites | **NOT TESTED** | Out of Phase 1 environment/startup scope |

---

## 5. Exact Commands Used

```bash
# 1. Read-only environment & config checks
git status && git branch -a
apps/api/.venv/bin/python --version && apps/api/.venv/bin/python -m pip check
python3 scripts/checks/apply_ports.py --check
apps/api/.venv/bin/python scripts/serve.py doctor
./scripts/servers/start_mlx_server.sh --dry-run
./scripts/servers/start_local_llm.sh --dry-run

# 2. Native stack startup (MongoDB :27017, FastAPI :8000, Vite :5173) + MLX (:8080)
apps/api/.venv/bin/python scripts/serve.py serve --skip-ollama --detach
apps/api/.venv/bin/python scripts/serve.py status
./scripts/servers/start_mlx_server.sh   # run as background daemon

# 3. Health & connectivity verification
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
curl -s -o /dev/null -w "docs:%{http_code}\n" http://127.0.0.1:8000/docs
curl -s -o /dev/null -w "api_v1_metrics:%{http_code}\n" http://127.0.0.1:8000/api/v1/metrics
curl -s -o /dev/null -w "frontend:%{http_code}\n" http://127.0.0.1:5173/
curl -fsS http://127.0.0.1:5173/api/v1/health/ready
mongosh --quiet --eval 'db.runCommand({ping:1}).ok' mongodb://127.0.0.1:27017/trustrag_db
curl -fsS http://127.0.0.1:8080/v1/models

# 4. Sequential auxiliary runtime & cloud probes (Ollama & llama.cpp stopped after probe)
ollama serve                  # probed /api/tags, ollama list, /api/chat for gemma3:1b & qwen3:1.7b
./scripts/servers/start_local_llm.sh   # probed /v1/models & /v1/chat/completions for LFM2.5-1.2B-Instruct-GGUF:Q4_K_M
# Gemini probe via google.genai.Client.models.list() & generate_content(model="gemini-3.5-flash-lite")
```

---

## 6. Startup Failures Encountered

1. **Native stack (`serve.py` + `start_mlx_server.sh` + `ollama serve` + `start_local_llm.sh`):** **None.** Every native service started and passed readiness checks cleanly.
2. **Venv console script shebangs:** Direct invocation of `apps/api/.venv/bin/pip` or `apps/api/.venv/bin/uvicorn` fails because their shebang references a non-existent path (`/Users/maithresh/Downloads/TrustRAG/apps/api/.venv/bin/python3.12`). `serve.py` avoids this by invoking `python -m uvicorn`.
3. **Sandbox observation (tooling only):** Standard macOS sandbox blocks localhost TCP connections, `ps`, and `brew services`; all host service checks ran with normal host socket access.

---

## 7. End-to-End Functional Probe

- **Auth:** Unauthenticated `GET /api/v1/models/providers` → `401`; `POST /api/v1/auth/register` → `201`; `POST /api/v1/auth/login` → `200`.
- **Discovery & Hardware:** `GET /api/v1/models/providers` → `200` (`active_provider: "mlx"`, `active_model: "mlx-community/Llama-3.2-3B-Instruct-4bit"`, `embedding: "BAAI/bge-small-en-v1.5"`, `gemini.connected: true`); `GET /api/v1/models/hardware` → `200` (`accelerator: "mps"`, `tier: "lean_accelerated"`, `8.0 GB` total / `2.0 GB` free / `75.0%` used).
- **KB + Ingestion:** Created `Phase1 E2E KB 2` (`201`), uploaded `library.txt` (`"The Cedar Library opens at 9 a.m. on Saturdays and closes at 5 p.m."`, `201`), polled until `ingestion_status: "completed"`.
- **Analysis:** `POST /api/v1/analyses` (`"When does the Cedar Library open on Saturdays?"`, `enable_web_search: false`) → `completed` in **10.41 s**:
  - `answer`: `"- The Cedar Library opens at 9 a.m. on Saturdays."`
  - `reliability`: `{"score": 1.0, "status": "TRUSTED"}`
  - `diagnosis`: `{"type": "NONE", "failures": []}`
  - Backend log (`request_id=123eeae4-2015-488d-ad05-650ceeb47d32`): `Batch NLI verification complete` (`verified_count=1`), `Unified verdict computed` (`verdict=PASS`), `LLM usage for analysis` (`calls=3`, `by_model={'mlx-community/Llama-3.2-3B-Instruct-4bit': 1}`).

---

## 8. Compatibility Issues, Missing Dependencies & Risks

1. **MongoDB `9.0.8` vs. documented `7.0`:** Wire-compatible in this run (ping, index setup, E2E all succeeded), but outside the documented 7.0 target.
2. **Broken `.venv/bin/{pip,uvicorn}` shebangs:** Venv appears copied/moved from `/Users/maithresh/Downloads/TrustRAG` and switched from Python 3.12 to `3.11.15`. Recreating the venv or running `uv sync` in `apps/api` is needed so README CLI examples work directly.
3. **MLX external pipx dependency:** `mlx_lm.server` runs under Python `3.15.2` in pipx (`mlx 0.32.4`, `mlx-lm 0.32.2`), unpinned by `apps/api/pyproject.toml`.
4. **8 GB RAM / swap pressure:** Host has 8 GB unified memory (`vm.swapusage` reached `4737 MB` used). Running multiple local LLM runtimes simultaneously risks severe swap thrashing; only MLX (`:8080`) should stay loaded alongside backend + MongoDB + Vite.
5. **Model registry vs. local cache drift:**
   - `models.yaml` comments reference Ollama `smollm3:3b` / `granite4.2:3b` and llama.cpp `granite-4.2-3b`, `EXAONE-3.5-2.4B`, `granite-4.0-h-1b` — none are present on disk.
   - `/api/v1/models/hardware` recommends `ibm-granite/granite-4.0-h-1b-GGUF:Q4_K_M`, which is not in the local HF cache.
6. **`ruff` missing from `apps/api/.venv`:** Only global `/opt/homebrew/bin/ruff` is installed.
7. **Direct `ONNXCrossEncoder` side-effect:** Running `ONNXCrossEncoder` from `apps/api` emitted an ORT telemetry warning and created a 51-byte `apps/api/:memory:.ses` file (removed after the probe).
8. **`QDRANT_API_KEY` empty & `TAVILY_API_KEY` empty:** Fine for `app_env=development` with `QDRANT_URL=local` and web search disabled; production mode requires `QDRANT_API_KEY`.

---

## 9. Resource Usage & Running State

Measured process RSS at rest after stack startup (`ps -o pid,rss,comm`):

| Process | PID | RSS | Notes |
|---|---|---|---|
| `mongod` | `67534` | ~40.5 MB | `serve.py`-managed (`$TMPDIR/trustrag-serve/a2899a07/mongodata`) |
| `uvicorn` (backend) | `67537` | ~33.4 MB (idle) / `399.08 MB` (post-warmup log) | Pre-warms ONNX BGE-small + embedded Qdrant |
| `node` / Vite (frontend) | `67561` | ~29.5 MB | Vite `v6.4.6` dev server (`serve.py` parent `67540`) |
| `mlx_lm.server` | `68408` | ~56.6 MB (idle) | Model weights load into unified Metal memory (~2 GB) on first request |

**Currently left running:** MongoDB (`:27017`), FastAPI backend (`:8000`), Vite frontend (`:5173`), MLX server (`:8080`).
**Stopped cleanly after probing:** Ollama (`:11434`), llama.cpp router (`:9931`).

Stop commands if needed:

```bash
apps/api/.venv/bin/python scripts/serve.py stop
pkill -f mlx_lm.server
```

---

## 10. Recommended Next Steps (Awaiting Approval)

1. Recreate `apps/api/.venv` (`uv sync`) to fix stale `pip`/`uvicorn` shebangs and include `ruff` in the venv.
2. Align `models.yaml` comments (and `/models/hardware` recommendations) with the models actually installed in Ollama/HF cache, or pull the missing models.
3. Decide whether to document/support MongoDB 9.x or pin MongoDB 7.0.
4. Decide whether Phase 2 should run backend `pytest`, frontend `vitest`/`vite build`, and optional in-pipeline reranker/OCR/Tavily probes.
