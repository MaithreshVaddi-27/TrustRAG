# TrustRAG model and provider evaluation

**2026-12-01 · Historical provider evaluation**

The [shipped provider policy](../../README.md#supported-llm-providers) now selects MLX Llama 3.2 3B on native Apple Silicon macOS and llama.cpp LFM2.5 1.2B elsewhere for both stages. Ollama is opt-in. The tables and recommendations below describe the earlier configuration, not end-to-end acceptance of the shipped defaults.

The evaluation described here did not execute live inference. Loopback probes for Ollama (11434), llama.cpp (9931) and MLX (8080) returned connection refused. Installed CLIs are not serving endpoints. The November catalogs and cache inventory below are historical; the December probes did not revalidate weights, API admission or model execution. Gemini was not called.

Configured means the repository names a provider or model. Installed/discovered means a local catalog or cache contains it. Reachable means the configured endpoint responded. Admitted means the API accepted the requested provider/model and mode. Callable means the intended runtime actually returned an inference result. Benchmarked means the result came from a documented workload. These are separate checks; `/models` and storage readiness do not prove inference.

## Dispatch and current evidence

| Provider or adapter | Role and configured defaults | Historical local inventory and probes | Admission and compatibility |
|---|---|---|---|
| Ollama | Generation and verification, both `gemma3:1b` by default; native Ollama HTTP API | `/api/tags` returned 200. `ollama list` contained `gemma3:1b` (815 MB) and `qwen3:1.7b` (1.4 GB). These are model file sizes, not RAM. | Gemma is the shipped interactive model; Qwen3 is gated behind the optional deep-reasoning mode. The prior catalog response did not establish successful inference. In December, a mocked 404 verified that the adapter reports a missing exact tag rather than substituting another model; this is not a live execution or end-to-end provenance check. |
| llama.cpp | Generation and verification; OpenAI-compatible HTTP transport; configured default `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` | Runtime and weights discovered locally; configured endpoint on port 9931 did not respond. | Server must actually serve the selected identifier/alias. Status now handles bare origins and `/v1` suffixes; it is not an inference check. |
| MLX | Generation and verification; external OpenAI-compatible `mlx_lm.server` on Apple Silicon; configured default `mlx-community/Llama-3.2-1B-Instruct-4bit` | Runtime and weights discovered locally; configured endpoint on port 8080 did not respond. | Cache presence does not select a served model. The status scan can report a neighboring port as connected even when inference still targets the configured origin. |
| Gemini | Cloud generation and verification, subject to configuration; generation default `gemini-3.5-flash-lite` | Not contacted; no credential, availability, quota, price, or inference check. | Application allowlist is not a provider availability check. Cloud inference expands the data boundary; require approved egress, retention, and cost controls before activation. |
| ONNX Runtime | Embedding: `BAAI/bge-small-en-v1.5`, 384 dimensions, CPU by default | Local model artifacts present; no new comparative embedding benchmark. | Shared by ingestion and retrieval. Treat encoder or dimension changes as an index compatibility change. |
| ONNX cross-encoder / explicit PyTorch alternative | Reranking: `cross-encoder/ms-marco-MiniLM-L-6-v2`; disabled by default | Local ONNX artifact present; neither reranker backend measured in this audit. | ONNX uses fused retrieval order when the artifact is unavailable. PyTorch is an explicit opt-in, not an automatic fallback. |

Source: [`models.yaml`](../../apps/api/config/models.yaml), [model registry](../../apps/api/app/llm/model_registry.py), and [provider probes](../../apps/api/app/llm/providers/health.py). No active NVIDIA NIM dispatch was found. Optional web search is a separate data flow, not an inference provider; the current evaluator explicitly turns it off.

### Model inventory beyond the provider defaults

- **Ollama:** `Impulse2000/smollm3:3b-q4_K_M` and `granite4.2:3b-q4_K_M` are named in YAML comments, but were not in the live Ollama catalog.
- **llama.cpp:** the previous disk inventory found LFM2.5 1.2B Instruct Q4_K_M, `ggml-org/SmolLM3-3B-GGUF`, `second-state/SmolLM2-1.7B-Instruct-GGUF`, `bartowski/Qwen_Qwen3-1.7B-GGUF`, and LFM2.5-VL 1.6B with projection weights. Only the text LFM2.5 1.2B has a saved quality run. The YAML comments also name Granite 4.2 3B, EXAONE 3.5 2.4B and Granite 4.0 H 1B; the previous inventory did not find those weights. Cached vision weights do not demonstrate multimodal app support.
- **MLX:** the previous disk inventory found the two Llama 3.2 Instruct 4-bit variants below, `mlx-community/SmolLM3-3B-4bit`, `mlx-community/LFM2.5-1.2B-Instruct-OptiQ-4bit`, `mlx-community/Qwen3.5-2B-MLX-4bit`, `mlx-community/Qwen3-4B-Instruct-2507-4bit`, `mlx-community/gemma-3-4b-it-4bit`, and `lmstudio-community/LFM2.5-2.6B-MLX-4bit`. Only the Llama variants have saved runs. The commented non-OptiQ LFM2.5 1.2B 4-bit and Qwen3 1.7B 8-bit IDs were not found in that scan.
- **Gemini allowlist in this checkout:** `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-2.5-flash`, and `gemini-2.5-pro`. No assertion that these strings are available or current outside this repository.

Cache detail comes from the [historical inventory, section 4](rag-model-comparison.md). Current endpoint checks did not independently revalidate every cached model or its admission path.

## Historical comparison, not a fresh benchmark

One saved run per configuration on four synthetic documents, with 27 answerable and six unanswerable prompts. Per-run JSON records `provider: default` and `model: default`; attribution comes from filenames and the accompanying run notes, not execution metadata. Generation and verification were not independently isolated.

| Saved configuration | Expected answer substring | Correct abstention | Mean create-to-polled-result | Artifact |
|---|---:|---:|---:|---|
| Ollama `gemma3:1b` | 16/27 | **4/6** | 15.508 s | [JSON](evals/ollama/gemma3-1b.json) |
| llama.cpp LFM2.5 1.2B Instruct Q4_K_M | 21/27 | 1/6 | **5.016 s** | [JSON](evals/llama-cpp/lfm2.5-1.2b-instruct.json) |
| MLX `mlx-community/Llama-3.2-1B-Instruct-4bit` | 17/27 | 2/6 | 17.009 s | [JSON](evals/mlx/llama-3.2-1b-instruct-4bit.json) |
| MLX `mlx-community/Llama-3.2-3B-Instruct-4bit` | **25/27** | 3/6 | 7.461 s | [JSON](evals/mlx/llama-3.2-3b-instruct-4bit.json) |
| Ollama `qwen3:1.7b`, forced in interactive mode | Unscored: 33 HTTP 422 rejections | Unscored | No inference latency | [JSON](evals/ollama/qwen3-1.7b.json) |

The two Gemma JSON files are byte-identical, not independent repetitions. The four completed comparisons each had an evidence-text hit for 26/27 answerable probes; this is not gold-ID recall. Historical evidence position is response order, not pre-generation rank. The old precision proxy counted some nonmatches; the new evaluator counts actual matches and separates service failures from quality. Do not pool v1 and v2 scores. Neither evaluator independently proves groundedness, citation correctness, or safe handling of sensitive inputs.

## Task-specific recommendation

- **Interactive development:** keep Gemma generation and verification unchanged. It had the most correct abstentions in this small set, but still answered two of six unanswerable probes and missed eleven answerable probes. Not a production quality endorsement.
- **Higher answer coverage on Apple Silicon:** evaluate MLX Llama 3.2 3B first; its historical answer match count was highest. Require repeated grounding, abstention, context and memory measurements before promotion.
- **Latency-sensitive local serving:** evaluate llama.cpp LFM2.5 first when measuring speed, but do not promote it or use it as an automatic fallback on this evidence: five of six unanswerable probes received an answer.
- **Batch reasoning:** evaluate Qwen3 using the supported deep-reasoning mode, with generation and verification tested separately. The rejected interactive setup is neither a speed nor quality result. No verifier swap or automatic failover is justified.
- **Cloud, vision and optional reranking:** treat as unbenchmarked. Validate model and data-plane compatibility, permissions/egress, accuracy and accepted-request latency before exposing them. No paid call or download was needed for this report.

## Missing evidence and how to collect it

No comparable fresh TTFT, tokens/sec, peak RSS, concurrent-load stability, token usage/cost, or independent grounding result exists. Local serving avoids per-call cloud charges when no cloud provider is used, but hardware, memory and energy are not free. Run controlled warm/cold repeats on a disposable local stack with cached weights, then measure target staging separately. Pin corpus, retrieval settings, provider/runtime/model versions and exact server aliases. Record the generator/verifier and fallback path per run, pre-generation candidate IDs, claims and gold citation checks, request admissions and service failures. Measure first generated token at the provider stream, not first progress SSE; separately record queue time, terminal UI latency, accepted throughput, peak memory and admission behavior. Compare costs only after recording usage and actual pricing or local operating costs.
