# TRUSTRAG — Free Performance & Efficiency Guide

How to tune TrustRAG without paid APIs or new hardware: use the existing configuration, local models, and caches. Start with the default provider for your platform, then measure latency and answer quality before switching.

> Rule: measure before and after. Every change below is verifiable with
> `GET /api/v1/metrics`, `k6 run load-test/smoke.js`, and
> `python scripts/eval/run_baseline_eval.py` (see [Measure first](#1-measure-first-free)).

---

## Table of Contents

1. [Measure first (free)](#1-measure-first-free)
2. [Biggest free wins (do these first)](#2-biggest-free-wins-do-these-first)
3. [LLM serving: pick the fastest free server per OS](#3-llm-serving-pick-the-fastest-free-server-per-os)
4. [MLX on Apple Silicon](#4-mlx-on-apple-silicon)
5. [Retrieval & verification knobs (free trade-offs)](#5-retrieval--verification-knobs-free-trade-offs)
6. [Ingestion efficiency (pay once, never per query)](#6-ingestion-efficiency-pay-once-never-per-query)
7. [RAM diet for 8 GB machines (free)](#7-ram-diet-for-8-gb-machines-free)
8. [Concurrency & timeouts (free correctness + speed)](#8-concurrency--timeouts-free-correctness--speed)
9. [Storage & infra (free)](#9-storage--infra-free)
10. [What NOT to do (costs money or hurts)](#10-what-not-to-do-costs-money-or-hurts)
11. [Change checklist (copy/paste runbook)](#11-change-checklist-copypaste-runbook)

---

## 1. Measure first (free)

Never tune blind. All three instruments are already in the repo:

```bash
# A. Live counters (no auth): requests, latency, analyses by status,
#    recovery by strategy, claim verdicts, token estimates, budget rejections
curl -s http://localhost:8000/api/v1/metrics | grep trustrag_

# B. Load gate (~3k requests): 0% failed, p95 < 300ms is the bar
API_BASE_URL=http://localhost:8000 k6 run load-test/smoke.js

# C. Quality gate (proves speed didn't break answers): frozen 25-query set
python scripts/eval/run_baseline_eval.py --email ... --password ... \
  --kb-id <KB_ID> --post-experiment
```

Record the snapshot-table row in `docs/evaluation/methodology.md` after each change. If a "speedup" moves coverage/support/abstention the wrong way, revert it — speed without trust is the thing TrustRAG exists to prevent.

---

## 2. Biggest free wins (do these first)

Ordered by impact per minute of effort. All are config-only.

### 2.1 Switch embeddings to ONNX (saves ~500–1000 MB RAM, faster cold start)

The torch process RSS floor dominates small hosts. The ONNX path is numerically identical (parity verified, max diff 0.000000).

```bash
# One-time fetch/export (needs the backend venv + network, once)
apps/api/.venv/bin/python scripts/setup/bootstrap.py
```

Files: `scripts/setup/bootstrap.py` (+ `ensure_onnx_models.py`), `apps/api/app/llm/onnx_embeddings.py`, `apps/api/app/llm/model_registry.py`. The API uses one ONNX embedding engine. Export the weights on the host before starting Compose; the API container mounts the host cache read-only.

### 2.2 Keep both caches ON (they already are — don't turn them off)

| Cache | Where | Effect |
|---|---|---|

Warm them once by ingesting your docs and asking your top questions — every repeat after that is nearly free.

### 2.3 Keep fused decompose+verify ON (halves NLI calls)

One structured call instead of decompose → batch. Default on; falls back to two-step automatically.

```bash
# .env — only touch to debug
FUSED_DECOMPOSE_VERIFY=1
```

File: `apps/api/app/rag/verification/verifier.py`, kill-switch in `apps/api/config/models.yaml` (`verification.fused_decompose_verify`).

### 2.4 Use the smallest model that still verifies (free tok/s)

Generation and verification both contribute to latency. Start with the [shipped model for your platform](../README.md#supported-llm-providers). If memory is tight, try a smaller quantized model and recheck citation accuracy and abstention before keeping it.

### 2.5 Set log level to WARNING outside debugging (free I/O)

```bash
# .env
LOG_LEVEL=WARNING
```

`structlog` JSON per request is not free on slow disks — `INFO`/`DEBUG` stays in dev.

---

## 3. LLM serving: pick the fastest free server per OS

| API process | Shipped `auto` choice | Startup |
|---|---|---|
| Native Apple Silicon macOS | MLX, Llama 3.2 3B 4-bit | `./scripts/servers/start_mlx_server.sh` (see §4) |
| Intel macOS, Linux, WSL, Linux containers | llama.cpp, LFM2.5 1.2B Q4_K_M | `./scripts/servers/start_local_llm.sh` on the inference host |
| Native Windows | llama.cpp, LFM2.5 1.2B Q4_K_M | [PowerShell example](../README.md#2c-windows-powershell) |

`auto` selects a provider; it does not launch servers or fail over. Ollama is opt-in. Benchmark any alternative on your hardware and corpus.

Rules that apply to **every** server:

- **Separate ports for local servers:** `llama-server` on **:9931**, MLX on **:8080** — they can run simultaneously. Ollama on :11434 coexists with both. Ports live in `config/ports.yaml`; both launchers read them, so `python3 scripts/checks/apply_ports.py` keeps everything in sync.
- **Keep `LOCAL_LLM_MAX_CONCURRENCY=1`.** Local servers are serial (llama-server `-np 2`, Ollama queue, MLX single model). The backend serializes generations with a semaphore (`app/llm/local_llm.py`); raising this without a parallel-capable server buys timeout cascades, not throughput.
- **Ollama on ≤8 GB** (shell env, before `ollama serve`):
  ```bash
  export OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_FLASH_ATTENTION=1
  export OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_KEEP_ALIVE=5m
  ```
- **llama-server flags are auto-tuned** by `app/core/system/hardware.py` (full GPU offload, q8_0 KV cache, context/concurrency by RAM tier) via `./scripts/servers/start_local_llm.sh` — prefer the script over hand-rolled flags.

---

## 4. MLX on Apple Silicon

[MLX](https://github.com/ml-explore/mlx) is Apple's array framework for Apple Silicon; `mlx-lm` runs LLMs directly on the Metal GPU with 4-bit quantized weights — no CUDA, no torch, no API key, no cost. Its server speaks the **OpenAI chat protocol**, which is exactly what TrustRAG's `ChatLlamaCppClient` already speaks (`{base_url}/chat/completions` with `model`, `messages`, `temperature`, `top_p`, `max_tokens`, `stop`).

### 4.1 Requirements (free, but strict)

- Apple Silicon Mac (M1+). **Intel Macs cannot run MLX** — use llama.cpp/Ollama instead.
- macOS 14+, Python 3.10–3.12, ~2–5 GB free disk per model.

### 4.2 Install (one line, isolated so it can't touch your venvs)

```bash
# Option A: plain pip (Apple Silicon only)
pip install mlx-lm

# Option B: fully isolated via uv (no env to manage)
brew install uv
uvx --python 3.12 --isolated --from mlx-lm mlx_lm.server --help
```

### 4.3 Pick a model (free, `mlx-community` 4-bit instruct builds)

| Your Mac | Pick | Why |
|---|---|---|
| 8 GB RAM | `mlx-community/Llama-3.2-1B-Instruct-4bit` | Smallest; leaves room for embeddings + Qdrant + MongoDB |
| 16 GB+ RAM | `mlx-community/Llama-3.2-3B-Instruct-4bit` | Best quality/speed balance for the ~9-calls-per-analysis pipeline |
| 24 GB+ / Max | `mlx-community/Qwen3-4B-Instruct-4bit` class | Larger reasoning headroom; verify first |

Any `mlx-community/*-Instruct-4bit` model works — instruct-tuned and 4-bit are the two properties that matter for this pipeline (verification needs instruction-following; 4-bit keeps it resident).

### 4.4 Serve it (on :8080, alongside llama-server on :9931)

The launcher reads the default model from `apps/api/config/models.yaml` and the port from `config/ports.yaml`. Choose one of these start commands:

```bash
# Shipped 3B model on port 8080
./scripts/servers/start_mlx_server.sh

# Optional: a lower-memory model on a different port
# ./scripts/servers/start_mlx_server.sh mlx-community/Llama-3.2-1B-Instruct-4bit --port 8081
```

From a second terminal, check discovery and inference for the shipped model:

```bash
./scripts/servers/start_mlx_server.sh --check

# Verify (the model name must match what the server was started with)
curl http://127.0.0.1:8080/health
curl http://127.0.0.1:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"mlx-community/Llama-3.2-3B-Instruct-4bit","max_tokens":50,
       "messages":[{"role":"user","content":"Say: MLX online."}]}'
```

> First request pays a one-time weight download/load — if the fetch dies mid-stream
> (e.g. `BrokenPipeError`), no weights are cached and the server still lists the
> model on `/v1/models` while completions hang. Re-run `./scripts/servers/start_mlx_server.sh`;
> retry until the download completes.
>
> Server default `--max-tokens` is 512 — the backend always sends its own `max_tokens`
> (up to 1024), so the launcher does not set it.

### 4.5 Connect TrustRAG to MLX

The native Apple Silicon macOS API uses `mlx` for both stages with the shipped `auto` settings. Start the server separately; no override is needed for the shipped 3B model on port 8080. For a different model or port, set `MLX_MODEL` or `MLX_BASE_URL` in `.env` to match the server. To pin both stages to MLX, set `AI_PROVIDER=mlx`. To pin the stages independently, leave `AI_PROVIDER` and `LLM_PROVIDER` unset and edit `llm.provider` and `verification.provider` in `apps/api/config/models.yaml`.

After a direct completion succeeds, run a TrustRAG analysis with a known answer and another with no supporting evidence. Check that the first cites the right passage and the second abstains before comparing latencies.

> **Historical test, 2026-09-20:** On an 8 GB Apple Silicon Mac with mlx-lm 0.31.3 and `mlx-community/LFM2.5-1.2B-Instruct-4bit`, plain and JSON chat worked; one analysis completed in ~15 s with verdict TRUSTED and 2/2 claims SUPPORTED. This was not an acceptance test of the current 3B default.

### 4.6 MLX troubleshooting

- **Match the exact model ID.** Compare the configured ID (`model_mlx` or `MLX_MODEL`) with `GET /v1/models` on the MLX server. Discovery alone does not prove generation works.
- **Compare plain and structured generation.** If verification fails while plain chat works, check the API logs for structured-output errors. `FUSED_DECOMPOSE_VERIFY=0` is a diagnostic switch; re-run the quality checks before keeping it off.
- **Keep `LOCAL_LLM_MAX_CONCURRENCY=1`** until you have measured server capacity and end-to-end reliability.
- **Docker runs the API as Linux.** `auto` selects llama.cpp. To reach host-side MLX from Compose, pin `AI_PROVIDER=mlx` and verify the endpoint is reachable from the API container.

---

## 5. Retrieval & verification knobs (free trade-offs)

All live in `apps/api/config/models.yaml` (`retrieval:`, `verification:`, `reliability:`). No code, no cost — but each trades speed for quality, so re-run §1C after touching them.

| Knob | Current | Faster direction | Cost of going faster |
|---|---|---|---|
| `sparse_top_k` | `20` | Start with `20` | Set `0` for a dense-only comparison. Check exact-term recall before keeping that change. |
| `dense_top_k` / `fusion_top_k` | `20` / `20` | lower (e.g. 10) | Fewer candidates → faster rerank/context, but recall drops |
| `max_context_chunks` | `8` | lower (e.g. 5) | Shorter prompts → faster + cheaper generation, thinner evidence |
| `reranker.enabled` | `false` | keep `false` until calibrated | Enabling costs +40–400 ms/query AND needs torch (`local-models` extra); calibrate thresholds from the Hybrid-vs-Hybrid+Rerank ablation first |
| `query_router.enabled` | `true` | keep `true` | The router is regex (zero LLM cost) and *saves* calls on simple queries |
| `max_sub_queries` | `3` | lower (e.g. 2) | Cheaper fan-out, weaker comparison/complex coverage |
| `max_recovery_attempts` | `2` | `1` | Bounded worst-case latency; more abstentions on hard queries |
| `cost_controls.max_analysis_seconds` | `120` | lower (e.g. 60) | Hard wall-clock ceiling for the whole run. Once spent, no new recovery round starts and the run abstains. This is the guard against multi-minute answers — the recovery budgets below only count time *inside* the recovery node, so they cannot bound a 3-round run. `0` disables the bound. |
| `claim_retrieval` budget | `≤3` | lower | Fewer NEUTRAL→SUPPORTED flips |
| `chunk_size` / `chunk_overlap` | `512` / `64` | larger chunks, smaller overlap | Fewer vectors to search, coarser evidence spans |

---

## 6. Ingestion efficiency (pay once, never per query)

Ingest cost is offline — spend it wisely once instead of per query forever:

- **Chunking strategy matters once:** `sliding_window` (default) is cheapest and byte-stable. `semantic`/`layout_aware` cost more at ingest for better spans — pick per corpus, then **re-index once** and stop switching (every switch = full re-upload).
- **OCR:** RapidOCR fires only on pages with <50 native chars and fails open. If your corpus has no scans, disable it (`ingestion.ocr.enabled: false` in `models.yaml`) to skip the `~/.onnx` first-use download stall. If it has scans, **pre-warm**: ingest one scanned PDF right after deploy.
- **Upload size cap** (`max_file_size_mb: 20`, `max_total_tokens_per_doc: 200000`) is a free DoS guard — leave it.
- **Embedding cost:** embeddings are computed fresh every ingest. There is no persistent embedding or answer cache; only a bounded in-process LRU avoids recompute within a single run.

---

## 7. RAM diet for 8 GB machines (free)

In order of MB saved:

1. Torch-free ONNX embedding engine (default, no flag) — removes torch entirely (~500–1000 MB). Biggest single item.
2. 1–3B Q4 local model (default 1.2B is already right-sized) + q8_0 KV cache (Ollama env or llama-server flags — both scripted; see §3).
3. `TOKENIZERS_PARALLELISM=false` + `MALLOC_ARENA_MAX=1` in `.env` — kills thread-pool/allocator bloat next to torch.
4. Qdrant embedded (`QDRANT_URL=local`) with INT8 on-disk vectors (already default per D-13) — 75% vector RAM saving, no server process.
5. Local MongoDB instead of Atlas M0 (no network, no sleep/wake stalls) for dev.
6. One resident model only (`OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=5m`).

---

## 8. Concurrency & timeouts (free correctness + speed)

Already correct in code — these are "verify, don't change" items:

- `LOCAL_LLM_MAX_CONCURRENCY=1` serializes the ~9-calls-per-analysis pipeline against serial servers (Ollama queue, llama-server `-np 2`, MLX). Raise **only** with a parallel-capable server.
- Per-branch retrieval timeouts (45 s each, 60 s total in `app/rag/retrieval/retriever.py`) degrade one hung branch to the other instead of failing the query.
- Pooled `httpx.AsyncClient` per endpoint (`app/llm/local_llm.py`) reuses keep-alive across the call fan-out — already done, don't regress to per-call clients.
- Rate limits are local-friendly. The global guard is one variable, `RATE_LIMIT_PER_MINUTE` (default 240 requests/minute per client per route); the auth routes are tighter (3/hour for register, 5/minute for login). Raise them only behind single-NAT production proxies, never to "go faster" locally.

---

## 9. Storage & infra (free)

- **Qdrant:** `local` (embedded, in-process) for dev = zero ops, zero latency hop. Docker Compose server + volume for team demos. Cloud only when you need off-host persistence.
- **MongoDB indexes** are created idempotently on startup (`ensure_indexes` in `app/persistence/mongodb/`) — nothing to do, don't hand-create.
- **Frontend:** `npm run build` + static CDN (Cloudflare Pages free tier) instead of running Vite dev in production.
- **Docker image** is torch-free by design — keep it that way (don't `pip install sentence-transformers` into the image; use the ONNX path).

---

## 10. What NOT to do (costs money or hurts)

- ❌ Bigger cloud LLM for "speed" — per-token cost on a ~9-call pipeline, and Gemini adds network latency per call. Local small models win on both.
- ❌ Enabling the reranker without the `local-models` extra — silent no-op in Docker that still costs code-path complexity; calibrate first.
- ❌ Raising `LOCAL_LLM_MAX_CONCURRENCY` on Ollama/llama-server/MLX — serial servers + parallel clients = timeout cascades.
- ❌ Cloud embeddings — removed for a reason (D-19): per-token cost inside the hot path plus cross-space contamination risk.
- ❌ Redis/Celery/K8s "for performance" — explicitly deferred (D-08) until *measured* queue/SSE pain. The in-process path is faster at this scale.
- ❌ Blanket OCR or larger chunks "for recall" without running the ablation — measure via §1C.

---

## 11. Change checklist (copy/paste runbook)

```bash
# 0. Baseline (write down metrics + methodology snapshot row)
curl -s http://localhost:8000/api/v1/metrics | grep trustrag_
API_BASE_URL=http://localhost:8000 k6 run load-test/smoke.js

# 1. .env free wins
LOG_LEVEL=WARNING
TOKENIZERS_PARALLELISM=false
LOCAL_LLM_MAX_CONCURRENCY=1

# 2. In a separate terminal, start the configured server (see §§3–4):
# ./scripts/servers/start_mlx_server.sh  # native Apple Silicon macOS
# ./scripts/servers/start_local_llm.sh   # llama.cpp elsewhere (Bash)

# 3. models.yaml: touch ONE knob at a time (§5 table), then:
python scripts/eval/run_baseline_eval.py --email ... --password ... \
  --kb-id <KB_ID> --post-experiment
# 4. Copy the aggregate row into docs/evaluation/methodology.md. Never hand-edit JSON.
```

> History note: superseded tuning advice lives in git (`git log -- docs/`). The configuration defaults in this guide refer to `models.yaml` v1.30. Treat dated benchmark results as historical.
