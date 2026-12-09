# TrustRAG — Onboarding & Troubleshooting (Mac / Windows / Linux)

> New-user field guide: what the installer chain does, what each OS needs,
> and every known first-run failure with its fix. Code references are
> `file:line` from the repo root unless noted (`apps/api/` prefix kept).

---

## 1. What runs, in order

```
1. cp .env.example .env  (+ set JWT_SECRET to 64 hex chars)
2. backend venv:  cd apps/api && python3 -m venv .venv && pip install -e ".[dev,local-models]"
3. python scripts/setup/bootstrap.py        # ONNX weights + LLM discovery snapshot
4. Start the configured inference server (see below)
5. ./scripts/setup/setup.sh                 # verifier: prints copy-paste fixes (bash/WSL only)
6. backend:  cd apps/api && .venv/bin/uvicorn app.main:app --port 8000
7. frontend: cd apps/web && npm install && npm run dev   # :5173
```

With the shipped `auto` settings, start `./scripts/servers/start_mlx_server.sh`
on native Apple Silicon macOS (`:8080`) or `./scripts/servers/start_local_llm.sh`
for llama.cpp elsewhere (`:9931`, bash/WSL). For native Windows and provider
pins, see the [root setup guide](../README.md#installation).

You can replace steps 6 and 7 with the stack launcher after installing frontend
and backend dependencies. It can start MongoDB and Ollama, but it neither
starts nor checks MLX or llama.cpp. The commands work in bash, PowerShell, and
cmd.exe:

```bash
python scripts/serve.py doctor
python scripts/serve.py serve --skip-ollama  # omit the flag if using local Ollama
python scripts/serve.py status
python scripts/serve.py stop                 # stops only launcher-managed services
```
All ports come from `config/ports.yaml`; the launcher discovers a Python
3.11–3.12 interpreter itself (`$PYTHON`, then the project virtualenv in both
POSIX and Windows layouts, then `python3`/`python` on `PATH`). Children run
in their own session so they survive the launching shell, and their PIDs and
logs are recorded under the OS temp directory.

`doctor` also checks the local dev-proxy configuration (see failure #28 below).

`apps/api/scripts/start_local_services.sh` remains as the backend-only path
under Git Bash or WSL on Windows.

`bootstrap.py` delegates to `scripts/setup/ensure_onnx_models.py`, which guarantees
two files in `apps/api/.model_cache/`:

| File | Source | Size | Needed by |
|---|---|---|---|
| `bge-small-en-v1.5.onnx` | exported from `BAAI/bge-small-en-v1.5` via `scripts/setup/export_bge_onnx.py` | ~130 MB | default embedding engine (ONNX-only, no provider choice) |
| `reranker-ms-marco-MiniLM-L-6-v2_int8.onnx` | exported from `cross-encoder/ms-marco-MiniLM-L-6-v2` via `app/rag/retrieval/onnx_reranker.py` | ~90 MB | `reranker.use_onnx: true` |

Both exports need the torch stack (`pip install -e ".[local-models]"`:
`sentence-transformers` pulls torch, plus `onnx`/`onnxscript`). The export is
**CPU-only** (`model.to("cpu")` — MPS is unsupported by `torch.export`) and
needs **network once** (Hugging Face snapshot + tokenizer). The Docker runtime
image is torch-free. Export on the host before starting Compose. Compose mounts
`./apps/api/.model_cache` at `/app/.model_cache` read-only.

Verify any time without downloading: `python scripts/setup/bootstrap.py --verify`
(exit 0 = ready). Re-export: `--force`. Changing the embedding model in
`apps/api/config/models.yaml` is detected automatically (old cache file stops
matching) since 2026-09-23 — `export_bge_to_onnx()` takes the configured
model instead of a hardcoded id.

---

## 2. Per-OS prerequisites

### OS Compatibility Matrix

| Operating System | Architecture | Acceleration | Memory Telemetry & Trimming | Tested Status |
|------------------|--------------|--------------|-----------------------------|---------------|
| **macOS 14+** | Apple Silicon (`arm64`) | Metal (MLX & llama-server) | `getrusage` / `vm_stat` | **Validated** (Dev host) |
| **macOS 12+** | Intel (`x86_64`) | CPU (llama-server / Ollama) | `getrusage` / `vm_stat` | **Validated** (CI/Fallback) |
| **Linux (Ubuntu/Debian)** | `x86_64` / `aarch64` | CUDA / CPU (llama-server / Ollama) | `sysconf`, `/proc/meminfo`, `malloc_trim` | **Validated** (CI & Docker) |
| **Windows 10/11** | `x86_64` | CUDA / CPU (Ollama / llama-server) | `GlobalMemoryStatusEx`, `EmptyWorkingSet` via `ctypes` | **Validated** (Unit/Simulated) |
| **Windows on ARM** | `aarch64` | N/A | Untested | *Untested* |

### macOS (Apple Silicon recommended)

```bash
brew tap mongodb/brew   # required once for the mongodb-community formula
brew install python@3.11 node@22 mongodb-community
brew services start mongodb-community
# Apple Silicon with a native arm64 API: brew install pipx && pipx install mlx-lm
# Intel: brew install llama.cpp
```

- Use Python **3.11–3.12** (`./scripts/setup/setup.sh` enforces this). 3.13+ breaks
  `torch`/`onnxscript` export. `python@3.11` is keg-only — use
  `$(brew --prefix python@3.11)/bin/python3.11 -m venv`.
- MLX requires a native Apple Silicon macOS installation. On Intel, use llama.cpp by default.
- If you customize MLX, keep the served model ID and port in sync with `MLX_MODEL` and `MLX_BASE_URL`.
- If you opt in to Ollama on an 8 GB Mac, see the server tuning comments in [`.env.example`]](../../.env.example).

### Linux (Ubuntu/Debian)

```bash
# Stock Ubuntu ≤22.04 ships Python ≤3.10 — add deadsnakes first:
sudo add-apt-repository ppa:deadsnakes/ppa
sudo apt update && sudo apt install -y python3.11 python3.11-venv python3.11-dev \
  python3-pip build-essential curl git
```

- The MongoDB repo line in the README targets **`jammy`** — on 24.04 (noble),
  Debian, Fedora, or Arch adjust to your distro (or use Docker MongoDB).
- No systemd (WSL2/Docker): `sudo service mongod start` instead of
  `sudo systemctl enable --now mongod`.
- No GPU needed for ONNX export/runtime (`onnxruntime` CPU). `nvidia-smi` is
  only probed for llama-server flags.

### Windows (PowerShell)

```powershell
winget install Python.Python.3.11 OpenJS.NodeJS.LTS MongoDB.Server Git.Git
# reopen the shell so PATH refreshes
net start MongoDB
```

- Python must be **3.11–3.12** (winget may offer newer — pin 3.11).
- Venv lives at `.venv\Scripts\python.exe` (not `.venv/bin/python`):
  `cd apps\api; python -m venv .venv; .\.venv\Scripts\Activate.ps1`.
- `scripts/*.sh` are **bash-only** — run them under **Git Bash**
  (`bash scripts/setup/setup.sh`) or **WSL** (`wsl ./scripts/servers/start_local_llm.sh`).
  Native `setup.sh` probes use `/dev/tcp`, which PowerShell/`cmd` lack.
- For native Windows, use the [PowerShell llama-server example](../README.md#2c-windows-powershell).
  For the Bash launcher, follow the Linux setup inside WSL.
- Avoid cloning into deep/OneDrive-synced paths (260-char limit bites the
  `.model_cache` + HF hub paths); SQLite WAL + OneDrive file locking can
  silently disable the embedding disk cache.

---

## 3. Failure table (symptom → cause → fix)

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | `ConfigurationError: ONNX embedding model not found in …` on first query / boot ERROR log names the path | Skipped `bootstrap.py` (weights are never committed: `.gitignore`) | `python scripts/setup/bootstrap.py` (needs network once), restart backend |
| 2 | `Service configuration error.` (old builds) with no detail | Pre-2026-09-23 handler redacted the message | Upgrade; the handler now returns the actionable message |
| 3 | Backend exits: `Settings validation failed — fresh clone? …` | No `.env` (`JWT_SECRET`/`MONGODB_URI` missing) | `cp .env.example .env`, set `JWT_SECRET` to `secrets.token_hex(64)` |
| 4 | `No module named 'sentence_transformers'` / `'torch'` during bootstrap export | Installed `.[dev]` without `local-models` | `cd apps/api && pip install -e ".[local-models]"` (CONTRIBUTING fixed 2026-09-23) |
| 5 | Reranker export warns, backend falls back to RRF order | Reranker `.onnx` missing (non-fatal by design) | Same `local-models` install, re-run bootstrap (no `optimum` needed — warning text fixed) |
| 6 | `tokenizers` / HF download blocked (`OfflineError`) on fresh clone | Pre-2026-09-23 boot forced `HF_HUB_OFFLINE=1` even with no bake | Upgrade; offline is now forced only when weights are cached |
| 7 | `curl: command not found` gaps / `setup.sh` errors about missing venv python | Ran checks before creating the venv | Create venv first; `setup.sh` now skips venv-gated checks with a pointer |
| 8 | `./scripts/setup/setup.sh: /dev/tcp: No such file` / syntax errors | Ran under `sh`/`dash`/PowerShell instead of bash | `bash scripts/setup/setup.sh` (or WSL on Windows) |
| 9 | `llama-server: command not found` | llama.cpp never installed (README had no step) | macOS: `brew install llama.cpp`; Linux: GitHub release binary; Windows: WSL |
| 10 | `ERROR: Models directory not found: ~/.cache/huggingface/hub` (old builds) | Hard fail on first run | Upgrade; script creates the dir and prints fetch commands |
| 11 | Backend 404s from MLX / model mismatch | Server started with a different model id than `llm.model_mlx` | `./scripts/servers/start_mlx_server.sh [id]` with the exact id; port must be `:8080` (`apply_ports.py` syncs it) |
| 11a | `ModuleNotFoundError: No module named 'app.core.hardware'` from `start_local_llm.sh` | Script predated the `app/core/` → `app/core/system/` move | Update the import. Ruff cannot catch this: the import is inside a bash-embedded Python string, and ruff only runs on `apps/api/app` (see CONTRIBUTING). Prove it with `bash scripts/servers/start_local_llm.sh` |
| 11b | `mlx_lm.server: command not found` when launching MLX | `mlx-lm` not installed (often only in a pipx/user env, not the API venv) | `pipx install mlx-lm` — it runs as a separate process, so it does NOT need to be in `apps/api/.venv` |
| 12 | `ollama pull` model 404 / backend talks to a model that isn't served | Requested id not in `ollama list` / router cache | `ollama pull gemma3:1b`; llama.cpp: `hf download … --include '*Q4_K_M*'` into the hub dir |
| 13 | MongoDB unreachable (`DatabaseError`, boot blocks ~minutes of retries) | `mongod` not running / wrong `MONGODB_URI` | Start per OS table above; boot is fail-hard by design (no degraded mode) |
| 14 | Qdrant errors only on first KB op, never at boot | Qdrant client is lazy (good for boot, confusing in logs) | Start Qdrant (compose includes it) or use `:memory:`/path `QDRANT_URL` for dev |
| 15 | `setup.sh` warns `:9931/:8080 already in use` while LLM checks above say healthy | False alarm: occupied LLM ports **are** the healthy state | Ignore if the LLM lines above report the servers |
| 16 | Small local model abstains on questions a cloud model answers | ≤3B gets a compact prompt + the two-step verify path automatically, but it is still much weaker | Compare objectively: `./scripts/eval/eval_provider.sh llama_cpp …` vs `./scripts/eval/eval_provider.sh gemini …` |
| 17 | A strong model behaves like a small one | `is_small_model()` matched its id (e.g. a size marker in the name) | Check `python -c "from app.llm.providers.capabilities import is_small_model; print(is_small_model('<id>'))"`; the classifier is conservative by design |
| 18 | `python3.11: command not found` on Ubuntu | Stock Ubuntu ships 3.10 | deadsnakes PPA (see Linux section) |
| 19 | MongoDB apt 404 on Ubuntu 24.04 | README repo line hardcodes `jammy` | Use the `noble` repo path or Docker MongoDB |
| 20 | `pip install mlx-lm` fails on Intel Mac / Linux | MLX is Apple-Silicon-only | Skip MLX; use Ollama or llama.cpp |
| 21 | First query slow (~minutes), then fast | Cold ONNX load + hardware probe + disk cache warmup (by design, non-blocking) | Wait for `Embedding model pre-warmed` in logs |
| 22 | `Large diff` / OOM during export on 8 GB hosts | torch export + `/tmp` spikes on top of the ~8 GB note | Close browsers/IDEs, ensure ~4 GB free beyond the README figure |
| 23 | `Invalid QDRANT_URL` at first KB op | URL without scheme (e.g. `localhost:6333`) — rejected instead of being mkdir'd | Use `http://localhost:6333`, `local`, `:memory:`, or a path |
| 24 | `pip install -e .` fails on Python 3.13+ | `requires-python` now caps at `<3.13` (torch/onnxscript export incompatible) | Use Python 3.11 or 3.12 |
| 25 | `mlx_lm.server not applicable here` from `setup.sh` | Host is not Apple Silicon (check is now platform-gated) | Expected — use Ollama or llama.cpp instead |
| 26 | `No Python 3.11-3.12 interpreter found` from `start_local_services.sh` | No supported interpreter on `PATH`, and no project virtualenv | Create the venv first (step 2 above), or point the script at one: `PYTHON=/path/to/python3.12 bash apps/api/scripts/start_local_services.sh` |
| 27 | The API is up but every request answers 429 `RATE_LIMITED` | The global abuse guard is 240 requests/minute per client per path. A load test or a polling loop can exceed it | Expected behaviour, not a bug — wait for the window to roll over (`Retry-After` says how long), or raise the budget for a measured run with `RATE_LIMIT_PER_MINUTE` |
| 28 | Dashboard says "API offline"; console shows CORS `No 'Access-Control-Allow-Origin' header` | `apps/web/.env` sets `VITE_API_URL` to a remote origin. That bypasses the Vite dev proxy, so the browser calls :8000 cross-origin | Clear `VITE_API_URL` in `apps/web/.env` and restart Vite. `python scripts/serve.py doctor` now detects this |
| 29 | Playwright E2E registration answers 429 | `/auth/register` is capped at 3/hour per IP and the API is long-lived | Reuse an existing account: set `E2E_TEST_EMAIL` / `E2E_TEST_PASSWORD` (`$env:…` in PowerShell) before `npm run test:e2e` |
| 30 | `.venv/bin/uvicorn` or `.venv/bin/pytest` fails with `bad interpreter` after moving a checkout | Python console scripts embed an absolute `#!...` shebang from creation time | Rebuild the lockfile-pinned environment from `apps/api`: `uv sync --locked --extra dev --reinstall` (add `--extra local-models` if re-exporting ONNX), then verify with `uv pip check`. Note: `MongoDB` 7.0 through 9.x (e.g. Homebrew `9.0.8`) work via `pymongo>=4.7` / `motor>=3.4`, and `mlx-lm` stays isolated via `pipx install mlx-lm`. |

---

## 4. Environment knobs that matter on day one

- `HF_HUB_OFFLINE=1` — set automatically at boot **only when weights are
  cached**; unset it (or just run bootstrap) for the one-time download.
- `HF_TOKEN` — only for rate-limited/private HF repos.
- `MODEL_CACHE_DIR` — overrides `apps/api/.model_cache` location.
- `SKIP_ONNX_EXPORT=1` — verify-only escape hatch for air-gapped CI.
- `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`,
  `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`,
  `MALLOC_ARENA_MAX=1`, `TOKENIZERS_PARALLELISM=false` — 8 GB survival kit
  (`.env.example:139-168`).
- `config/ports.yaml` is the port source of truth; after editing run
  `python3 scripts/checks/apply_ports.py` (now also syncs the MLX `:8080` consumers;
  `--check` is the CI gate).

---

## 5. Live verification backlog (carried over from the retired `UPGRADE.md`)

Mocked tests are green, but these need a running stack + human judgment:

- **Provider acceptance:** verify a cited answer and a correct abstention with the
  exact provider/model combination you intend to deploy. Historical MLX runs
  do not verify the current default end to end.
- **qwen3:1.7b** hallucinated unrelated claims in manual testing — retry with
  `temperature=0` before trusting it for verification.
- **LFM2.5-1.2B** verification fixated on SHA-256 and missed NLI context —
  may need a larger `max_output_tokens` cap.
- **k6 smoke:** `k6 run load-test/smoke.js` against a live backend with seeded auth.
- **Playwright e2e:** needs Mongo + Qdrant + LLM + web all running.

## 6. Sanity checklist (should all be green)

```bash
bash scripts/setup/setup.sh                                        # prereqs + ports
python scripts/setup/bootstrap.py --verify                        # ONNX bake present
# Start the configured inference server separately, then start the stack.
python scripts/serve.py serve --skip-ollama --detach  # omit --skip-ollama for Ollama
curl http://localhost:8000/api/v1/health             # storage readiness
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/models/providers
cd apps/web && npm run lint && npm test                     # frontend gate
```

And the two harnesses that keep the frontend and the backend honest about
each other (both need the stack above running):

```bash
cd apps/api
python scripts/verify/validate_integration.py                      # routes + user flow
python scripts/verify/validate_resilience.py                       # concurrency + outages
```
