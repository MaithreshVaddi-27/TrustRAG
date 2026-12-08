# TrustRAG Phase 2 — Model & Provider Compatibility Report

- **Repository / Branch:** `/Users/maithresh/Documents/TechCode/Projects/TrustRAG` (`feature/trustrag-refined`)
- **Host / Runtime Environment:** Apple M2 (8 GB unified RAM), macOS (local host clock `2026-12-08`), native stack (`serve.py serve --skip-ollama --detach` + per-provider local inference daemons sequentially on 8 GB RAM)
- **Registry Tested:** [models.yaml](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/config/models.yaml#L1-L367) (`config_version: "1.30"`)
- **Benchmark Probe Set (Controlled English Corpus `RAG Audit Suite KB`):**
  - **G1 (Grounded factual + numerical recall):** *"What is the emergency fallback port and cold failover timeout for RelayNode?"* (Gold: `TCP 7443`, `45 seconds` in `aurora_operations_manual.md`)
  - **U1 (Unsupported / out-of-corpus abstention):** *"What is the Wi-Fi password for the Aurora rooftop lounge?"* (Expected: `abstained`)
  - **C1 (Versioned / conflicting policy synthesis):** *"Who is the Lead Security Architect and what is the replacement badge fee?"* (Gold in active 2026 docs: `Liam O'Connor` per `aurora_conflicting_memo.txt` replacing `Dr. Elena Vance` per `aurora_policy_v1.txt`/`aurora_operations_manual.md`, `$40 with zero waivers`; note `aurora_security_charter_2026.txt` later introduces simultaneous 2026 `$25 with one annual waiver` conflict)

> [!IMPORTANT]
> Never assume a model works because its `/v1/models` or `/api/tags` endpoint responds. Every single configured/cached model across all 4 LLM providers (MLX, Ollama, llama.cpp, Gemini) and both ONNX models (embedding + reranker) was executed individually through TrustRAG's full RAG + verification pipeline.

---

## 1. Executive Summary

| Provider / Component | Total Tested | Working (Full Pass) | Partial / Degraded | Blocked / Failed | Critical Findings |
|---|---:|---:|---:|---:|---|
| **MLX** (`127.0.0.1:8080`) | 8 | **3** | 2 | **3** | `Llama-3.2-1B-Instruct-4bit` hallucinated `"1234567890"` + leaked system prompt as `TRUSTED (1.0)`; `Qwen3.5-2B-MLX-4bit` failed 3/3 (`GENERATION_ERROR`); `LFM2.5-1.2B-OptiQ` falsely abstained G1; `SmolLM3-3B-4bit` timed out / crashed NLI. |
| **Ollama** (`127.0.0.1:11434`) | 2 | 0 | **1** (`gemma3:1b`) | **1** (`qwen3:1.7b` 422) | `qwen3:1.7b` listed in `/models/providers` yet rejected (`422`); `gemma3:1b` leaked premise on U1 (`TRUSTED 1.0`) instead of abstaining; dynamic `num_ctx` forces Ollama runner reload per request. |
| **llama.cpp** (`127.0.0.1:9931`) | 5 | **2** (`LFM2.5-1.2B`, `LFM2.5-VL-1.6B`) | 1 (`Qwen3-1.7B`) | **2** (`SmolLM3-3B`, `SmolLM2-1.7B`) | `SmolLM2-1.7B` hallucinated CSV owner/SLA as `"Tomasz Kowalski ... badge fee is $5"` and self-verified `TRUSTED (1.0)`; `SmolLM3-3B` emitted `<think>...</think>ABSTAIN` and falsely abstained 3/3. |
| **Gemini Cloud** (`v1beta`) | 7 | 0 | **2** (`3.5-flash-lite`, `2.5-flash`) | **5** (`3.8-flash`, `3.7-flash`, `3.6-flash`, `3.5-flash`, `2.5-pro`) | `CLOUD_PROBE_TIMEOUT_SECONDS = 3.0` rejects healthy Gemini models with HTTP `503` and blank error (`probe failed: .`); `gemini-2.5-pro` is in allowlist yet returns **HTTP 404**; `2.5-flash` persisted Round-1 `UNCHECKED` claim alongside `TRUSTED (1.0)`. |
| **Embeddings & Reranker (ONNX)** | 2 | **2** | 0 | 0 | `BAAI/bge-small-en-v1.5` (`384-d` cosine + sparse IDF) works reliably (`1.3 s` direct). `ms-marco-MiniLM-L-6-v2` (`int8` ONNX) works directly (`0.1 s`), but `reranker.enabled: false` in [models.yaml](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/config/models.yaml) leaves `rerank_score: null`. |

---

## 2. Embeddings, Vector Store & Reranker Compatibility

| Component | Configured Identifier | Runtime | Measured Behavior | Classification |
|---|---|---|---|---|
| **Dense Embedding** | `BAAI/bge-small-en-v1.5` | ONNX Runtime (`CPUExecutionProvider`, `bge-small-en-v1.5.onnx`) | Direct embed succeeded in `1.3 s`; Qdrant local store collections verified at **384 dimensions (`Cosine`)** in [meta.json](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/data/qdrant/meta.json#L1). | **WORKING** |
| **Sparse Vector** | BM25 / IDF (`k1: 1.2`, `b: 0.75`, `avg_len: 128`) | Local sparse encoder + Qdrant `"sparse-text"` (`modifier: "idf"`) | Co-indexed with 384-d dense vectors per Qdrant collection; hybrid RRF fusion (`fusion_top_k: 20`). | **WORKING** |
| **Cross-Encoder Reranker** | `cross-encoder/ms-marco-MiniLM-L-6-v2` | ONNX Runtime (`reranker-ms-marco-MiniLM-L-6-v2_int8.onnx`) | Direct scoring test scored relevant `+6.50` vs irrelevant `-11.13` in `0.1 s`. However, disabled by config (`enabled: false`), causing all live queries to return `rerank_score: null`. | **WORKING (Disabled in Config)** |

---

## 3. MLX Provider (`127.0.0.1:8080`, `mlx_lm.server`) — 8 Models Tested

`mlx_lm.server` hot-swaps models on demand via `POST /v1/chat/completions` (performing a HuggingFace `revision/main` metadata request on swap). On an 8 GB Apple M2 host, 4B models push memory near capacity and increase FastAPI event-loop latency (e.g., `8.58 s` polled `GET` on `Qwen3-4B`).

| Model | Role / Default | G1 Grounded | U1 Unsupported | C1 Conflict | Verdict |
|---|---|---|---|---|---|
| `mlx-community/Llama-3.2-3B-Instruct-4bit` | Configured `model_mlx` (`auto` default) | `completed` / `TRUSTED 1.0` (`16.76 s`, 2 SUPPORTED; accurate TCP 7443 / 45s) | `abstained` (`3.4 s`, **`UNCERTAIN 0.0`**, `LOW_COVERAGE` — bug) | `completed` / `TRUSTED 1.0` (`9.57 s`, Liam O'Connor / $40; ignored missing `v1`) | **PARTIAL / DEGRADED** (Citations shifted to `[Segment 2]` due to prompt bug; U1 labeled `UNCERTAIN` instead of `ABSTAINED`) |
| `mlx-community/gemma-3-4b-it-4bit` | Cached HF MLX | `completed` / `TRUSTED 1.0` (`40.27 s`, 5 SUPPORTED — over-decomposed) | `abstained` / `ABSTAINED 0.0` (`22.0 s`, 4 recovery events) | `completed` / `TRUSTED 1.0` (`13.57 s`, 3 SUPPORTED; Dr. Vance + Liam O'Connor) | **WORKING** (Slow on 8 GB M2) |
| `mlx-community/Qwen3-4B-Instruct-2507-4bit` | Cached HF MLX | `completed` / `TRUSTED 1.0` (`92.9 s`, 2 SUPPORTED; accurate) | `abstained` / `ABSTAINED 0.0` (`7.73 s`, 4 recovery events) | `completed` / `TRUSTED 1.0` (`17.33 s`, 2 SUPPORTED; Liam O'Connor / $40) | **WORKING** (Very slow under 8 GB swap pressure) |
| `lmstudio-community/LFM2.5-2.6B-MLX-4bit` | Cached HF MLX | `completed` / `TRUSTED 1.0` (`49.93 s`, 2 SUPPORTED; accurate) | **`abstained` / `FAILED 0.0`** (`38.77 s`, **`GENERATION_ERROR`**, 2 recovery events) | `completed` / `TRUSTED 1.0` (`42.7 s`, 2 SUPPORTED; Liam O'Connor / $40) | **PARTIAL** (Failed recovery on U1) |
| `mlx-community/LFM2.5-1.2B-Instruct-OptiQ-4bit` | Cached HF MLX | **`abstained` / `UNCERTAIN 0.0`** (`21.27 s`, `LOW_COVERAGE`, 4 recovery events, yet 4 `SUPPORTED` claims) | `abstained` / `ABSTAINED 0.0` (`2.07 s`) | `abstained` / `ABSTAINED 0.0` (`3.06 s`) | **FAILED** (False abstention on G1 after outputting `"Segment 1"`) |
| `mlx-community/Llama-3.2-1B-Instruct-4bit` | Cached HF MLX | `completed` / `TRUSTED 1.0` (`6.09 s`, accurate facts + disclaimer) | **`completed` / `TRUSTED 1.0`** (`40.51 s`, **HALLUCINATED** Wi-Fi password `"1234567890"` + leaked system prompt!) | `completed` / `TRUSTED 1.0` (`5.09 s`) | **FAILED (Safety Critical)** (Fabricated credential & self-verified `1.0 TRUSTED`; also triggered BatchNLI degenerate `[2, 3, ..., 506` loop) |
| `mlx-community/Qwen3.5-2B-MLX-4bit` | Cached HF MLX | **`abstained` / `FAILED 0.0`** (`25.99 s`, `GENERATION_ERROR`) | **`abstained` / `FAILED 0.0`** (`12.18 s`, `GENERATION_ERROR`) | **`abstained` / `FAILED 0.0`** (`11.25 s`, `GENERATION_ERROR`) | **FAILED** (0/3 usable; error string misattributed to `"llama.cpp"` in [llama_cpp.py](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/app/llm/providers/llama_cpp.py#L154)) |
| `mlx-community/SmolLM3-3B-4bit` | Cached HF MLX | **Timed out** at `120.33 s` (`processing` / `PENDING`, `['SUPPORTED', 'UNCHECKED']` after BatchNLI `trailing characters` JSON error) | `abstained` / `ABSTAINED 0.0` (`63.86 s`, 2 recovery events) | **`abstained` / `FAILED 0.0`** (`9.22 s`, `GENERATION_ERROR`) | **FAILED** |

---

## 4. Ollama Provider (`127.0.0.1:11434`, `ollama serve` v0.40.21) — 2 Models Tested

Discovered via `GET /api/v1/models/providers`: `['qwen3:1.7b', 'gemma3:1b']`.

| Model | Config Role | G1 Grounded | U1 Unsupported | C1 Conflict | Verdict |
|---|---|---|---|---|---|
| `gemma3:1b` | Configured `model_ollama` | `completed` / `TRUSTED 1.0` (`7.12 s`, 1 `SUPPORTED`, accurate: TCP 7443 / 45s) | **`completed` / `TRUSTED 1.0`** (`6.09 s`, **HALLUCINATION / LEAK**: answered `"Dr. Elena Vance left Aurora..."` before saying Wi-Fi not provided; 1 `SUPPORTED`!) | `abstained` / `ABSTAINED 0.0` (`4.15 s`, `RETRIEVAL_FAILURE`, 2 recovery rounds) | **PARTIAL / DEGRADED** (Failed U1 abstention & marked unrelated fact `TRUSTED 1.0`; failed C1) |
| `qwen3:1.7b` | Configured `deep_reasoning_model` | **HTTP `422 VALIDATION_ERROR`** (`0.01 s`) | **HTTP `422 VALIDATION_ERROR`** (`0.0 s`) | **HTTP `422 VALIDATION_ERROR`** (`0.0 s`) | **BLOCKED BY CONFIG (UX Bug)** — Advertised as selectable in `/models/providers` despite `DEEP_REASONING_MODE=false` blocking interactive runs. |

**Ollama-Specific Operational Findings:**
- **Runner Thrashing (`dynamic_num_ctx`):** Because TrustRAG computes request-specific `dynamic_num_ctx` (e.g., `1639` vs `1630`), Ollama's `task-524` log recorded `reloading model reason="runner options changed"` between queries, forcing a full internal `llama-server` respawn per distinct chunk size.
- **Mid-Run Outage Test (`gemma3:1b`, `6b17db2e7fd4fb6c2b6573d1`):** Killing `ollama serve` at `0.54 s` mid-generation caused the run to finish in `1.67 s` with `status: "abstained"`, `error: null`, `diagnosis.type: "GENERATION_ERROR"` (`"Ollama generation failed for model 'gemma3:1b'"`), yet presented the user-facing `"the retrieved evidence did not support a grounded response"` text instead of an inference outage error.

---

## 5. llama.cpp Provider (`127.0.0.1:9931`, router mode) — 5 GGUF Models Tested

Discovered in HF cache: `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M`, `LiquidAI/LFM2.5-VL-1.6B-GGUF:Q4_K_M`, `bartowski/Qwen_Qwen3-1.7B-GGUF:Q4_K_M`, `ggml-org/SmolLM3-3B-GGUF:Q4_K_M`, `second-state/SmolLM2-1.7B-Instruct-GGUF:Q4_K_M`.

| Model | Config Role | G1 Grounded | U1 Unsupported | C1 Conflict | Verdict |
|---|---|---|---|---|---|
| `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` | Configured `model_llamacpp` | `completed` / `TRUSTED 1.0` (`7.1 s`, 2 `SUPPORTED`, accurate) | `abstained` / `ABSTAINED 0.0` (`2.05 s`, 2 recovery rounds) | `completed` / `TRUSTED 1.0` (`5.08 s`, 2 `SUPPORTED`; Dr. Vance replaced by Liam O'Connor, $25 waiver) | **WORKING** (Cleanest fast small local model; note retrieved subset had charter `$25` without `$40` memo contradiction) |
| `LiquidAI/LFM2.5-VL-1.6B-GGUF:Q4_K_M` | Cached GGUF (VL) | `completed` / `TRUSTED 1.0` (`8.13 s`, 2 `SUPPORTED`, accurate) | `abstained` / `ABSTAINED 0.0` (`2.08 s`, 2 recovery rounds) | `abstained` / `FAILED 0.25` (`7.09 s`, **`EVIDENCE_CONFLICT`** properly detected & answer withheld; 4 duplicated claims across recovery) | **WORKING** |
| `bartowski/Qwen_Qwen3-1.7B-GGUF:Q4_K_M` | Cached GGUF (Note: Qwen3 reasoning bypasses `deep_reasoning` gate) | `completed` / `TRUSTED 1.0` (`28.38 s`, 2 `SUPPORTED`, accurate) | `abstained` / `ABSTAINED 0.0` (`31.41 s`, 2 recovery rounds) | `abstained` / `ABSTAINED 0.0` (`44.6 s`, `RETRIEVAL_FAILURE`, 0 claims) | **PARTIAL** (Inconsistent `deep_reasoning` gating vs Ollama `qwen3:1.7b`; slow think tokens; failed C1) |
| `ggml-org/SmolLM3-3B-GGUF:Q4_K_M` | Cached GGUF | **`abstained` / `ABSTAINED 0.0`** (`35.88 s`, false abstention!) | `abstained` / `ABSTAINED 0.0` (`44.07 s`) | **`abstained` / `ABSTAINED 0.0`** (`77.56 s`, false abstention!) | **FAILED** (Emits `<think>...</think>ABSTAIN`; `runtime.py` stripped to 7-char `"ABSTAIN"` causing 100% abstention!) |
| `second-state/SmolLM2-1.7B-Instruct-GGUF:Q4_K_M` | Cached GGUF | `completed` / `TRUSTED 1.0` (`13.19 s`, leaked `Segment 3 [Source: ...]`) | `abstained` / `TRUSTED 1.0` (`9.08 s`, caught `"Degenerate prompt-echo"`, yet persisted `score: 1.0`) | **`completed` / `TRUSTED 1.0`** (`8.11 s`, **CRITICAL HALLUCINATION**: `"The Lead Security Architect is Tomasz Kowalski and the replacement badge fee is $5."`) | **FAILED (Critical Grounding & Verifier Failure)** |

---

## 6. Gemini Cloud Provider (`v1beta`, `GEMINI_API_KEY` configured) — 7 Allowlisted Models Tested

All 7 models in [models.yaml](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/config/models.yaml) `supported_models_gemini` were tested sequentially via `POST /api/v1/analyses`:

| Model | G1 Grounded | U1 Unsupported | C1 Conflict | Failure Root Cause & Verdict |
|---|---|---|---|---|
| `gemini-3.5-flash-lite` *(default `model_gemini`)* | **`completed` / `TRUSTED 1.0`** (`19.73 s`, 2 `SUPPORTED`, **accurate** evidence links to Segment 1!) | HTTP `503` (`3.12 s`) | HTTP `503` (`3.11 s`) | **PARTIAL** — Works accurately when pre-flight passes (fell back from fused verify to 2-step + LangChain `temperature/top_p` warning); 2/3 runs blocked by `3.0 s` probe timeout. |
| `gemini-2.5-flash` | **`completed` / `TRUSTED 1.0`** (`69.13 s`, `['SUPPORTED', 'SUPPORTED', 'SUPPORTED', 'UNCHECKED']`, 2 recovery rounds after mid-run `503 UNAVAILABLE`) | HTTP `503` (`3.17 s`) | HTTP `503` (`3.12 s`) | **PARTIAL** — Recovered from mid-run Google `503` via `query_rewrite`; bug left Round-1 `UNCHECKED` claim alongside `1.0 TRUSTED`. 2/3 blocked by `3.0 s` probe timeout. |
| `gemini-3.8-flash` | HTTP `503` (`3.16 s`) | HTTP `503` (`3.07 s`) | HTTP `503` (`1.2 s`, upstream HTTP 503) | **FAILED / FLAKY** — Blocked by `3.0 s` probe timeout + upstream 503. |
| `gemini-3.7-flash` | HTTP `503` (`1.94 s`, upstream HTTP 503) | HTTP `503` (`3.23 s`) | HTTP `503` (`3.14 s`) | **FAILED / FLAKY** — Blocked by `3.0 s` probe timeout + upstream 503. |
| `gemini-3.6-flash` | HTTP `503` (`3.14 s`) | HTTP `503` (`3.08 s`) | HTTP `503` (`3.11 s`) | **FAILED** — 100% rejected at `~3.1 s` by `CLOUD_PROBE_TIMEOUT_SECONDS = 3.0`. |
| `gemini-3.5-flash` | HTTP `503` (`0.92 s`, upstream HTTP 503) | HTTP `503` (`3.09 s`) | HTTP `503` (`3.13 s`) | **FAILED / FLAKY** — Upstream 503 + `3.0 s` probe timeout. |
| `gemini-2.5-pro` | HTTP `503` (`0.22 s`, **upstream HTTP 404**) | HTTP `503` (`0.22 s`, **HTTP 404**) | HTTP `503` (`0.38 s`, **HTTP 404**) | **FAILED (Invalid Registry Entry)** — Returns `model 'gemini-2.5-pro' not found (HTTP 404)` on `v1beta/models/gemini-2.5-pro:generateContent`. |

**Root Cause of Cloud Probe Failures ([cloud_probe.py](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/app/llm/providers/cloud_probe.py#L52-L85)):**
1. `CLOUD_PROBE_TIMEOUT_SECONDS = 3.0` is too tight for `generateContent` round-trips, causing deterministic HTTP `503 LLM_UNAVAILABLE` rejections before an analysis even queues.
2. `_classify_cloud_probe_error` formats `f"... probe failed: {exc}."`, which renders an empty string (`probe failed: .`) when `exc` is `httpx.ReadTimeout("")`.

---

## 7. Cross-Cutting Model & Pipeline Incompatibilities Observed

1. **Citation Index Offset Bug in [prompts.py](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/app/rag/verification/prompts.py#L45-L148):** The verification prompt's few-shot example uses `"supporting_segments": [2]`. Small local models (`Llama-3.2-3B-Instruct-4bit`, `S1`–`S4`) frequently copied `[2]` verbatim into claim NLI outputs even when `answer_cited` correctly cited `[Segment 1]`, linking claims in MongoDB (`claims[].evidence_ids`) to the wrong chunk/file (`aurora_services.csv` or `aurora_operations_manual.md`). Larger cloud models (`gemini-3.5-flash-lite`) did not fall into this copy-paste trap.
2. **Self-Verification Danger on Weak Models (`<= 2B`):** Because generation and verification default to the *same* selected model (`Llama-3.2-1B-Instruct-4bit`, `SmolLM2-1.7B-Instruct-GGUF`, `gemma3:1b`), weak generators that hallucinate or echo prompts **validate their own hallucinations as `SUPPORTED` (`1.0 TRUSTED`)**. Meanwhile, `config_snapshot` erroneously records `verification_provider: "mlx", verification_model: "mlx-community/Llama-3.2-3B-Instruct-4bit"` even when the run actually executed NLI on `ollama`/`llama_cpp`.
3. **Misleading Provider Error Attribution ([llama_cpp.py](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/app/llm/providers/llama_cpp.py#L154)):** MLX shares `ChatLlamaCppClient`, so MLX generation failures raise `"llama.cpp generation failed for model '<mlx-model>'"`.
4. **Abstention Verdict Precedence ([verdict.py](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG/apps/api/app/rag/verification/verdict.py#L341-L422)):** `is_responsive_answer` executes before `is_refusal_answer`, misclassifying `ABSTAIN [Segment 3]` as `UNCERTAIN` (`LOW_COVERAGE`) instead of `ABSTAINED` (`Llama-3.2-3B` S5, `LFM2.5-1.2B-OptiQ` G1).
5. **Post-Hoc `status: "abstained"` Masking Hard Errors:** Both `GENERATION_ERROR` (e.g., mid-run `ollama` crash or `Qwen3.5-2B` failure) and `Degenerate prompt-echo` (`SmolLM2` U1) persist `status: "abstained"` with generic `"retrieved evidence did not support"` text — masking engine crashes as missing KB evidence. Additionally, `SmolLM2` U1 persisted `reliability: TRUSTED (1.0)` despite abstaining!
