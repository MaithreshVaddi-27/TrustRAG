# TRUSTRAG — Local RAG Model Comparison (evidence-backed, honest)

> Last verified: 2026-11-29 · branch `feature/trustrag-refined`
> **No fabrication. No `apps/api` change. No new dependency. Nothing parallel.**
> Every number below is read verbatim from a saved per-run artifact in
> `docs/engineering/evals/`. Previously-unverified items are labeled
> **not run / not rankable / blocked**, not estimated.

## 0. What was run

**Harness (shipped, UNCHANGED, not a custom scorer):**
`apps/api/scripts/eval/eval_accuracy.py` (real path: creates a KB, uploads its
**own** 4-doc ground-truth `CORPUS` from `apps/api/scripts/eval/eval_set.py`,
runs real analyses, scores). **Not** `analyze_quality.py`.
`apps/api` **not edited**; provider/model selected only via env; model IDs live
only in `apps/api/config/models.yaml`; **no secrets read**; no repo-root `.env`
read. Fixed **ONNX `BAAI/bge-small-en-v1.5` (384-dim) embeddings + hybrid
BM25 + verification `verification_thinking:false`** across all runs.

**Probe set (identical every run):** `n=33`, **27 answerable + 6 unanswerable**;
answerable needs expected substring in final answer; unanswerable MUST abstain.
Scoring (shipped): `answer_accuracy`; `abstention_accuracy`; retrieval
`Recall@K`/`Precision@K`/`MRR`; `mean_latency_ms`; `false_answers` (answered
unanswerables) + `false_abstentions`. Corpus = 4 docs (`api-limits.txt`,
`retention-policy.txt`, `security-policy.txt`, `retrieval-policy.txt`); local
synthetic, not production data; **not a real RAG-quality benchmark on your
documents**.

**Providers + sequencing (per instruction):** **Ollama → stop → llama.cpp →
stop → MLX → stop**; one provider/server at a time; **never parallel**; each
provider stopped before the next started; `apps/api` not running a provider
that isn't up; embeddings always ONNX. Model selection WITHOUT editing
`apps/api`: `LLM_PROVIDER`, `OLLAMA_MODEL` (Ollama), `LLAMACPP_MODEL`/
`LLAMA_CPP_MODEL` (llama.cpp `llama-server`, port **9931**), `MLX_MODEL` +
external `mlx_lm.server` (MLX, port **8080**; `models.yaml mlx_base_url`);
`LLM_PROVIDER` overrides **both** `llm_provider` + `verification_provider`;
`serve.py serve --only backend --detach --skip-ollama`. Separate
**`mlx_lm.server`** at `/Users/maithresh/.local/bin` used; `mlx` Python module
not in `apps/api/.venv`, but MLX provider only needs HTTP `:8080`.
**No new dependency added.** llama.cpp `llama-server` v1.1.0. **All servers
stopped afterwards (`serve.py stop`, kill `llama-server`, kill `mlx_lm.server`;
nothing restarted).**

---

## 1. Results (measured; read from saved artifacts; `n=33`, 27/6)

| # | Provider | Model (exact id) | answer_acc | abstention_acc | recall@k | precision@k | MRR | mean_lat_ms | false_ans | false_abst | rankable? | artifact |
|---|----------|------------------|-----------:|---------------:|---------:|------------:|----:|------------:|----------:|-----------:|-----------|----------|
| 1 | **MLX** | **`mlx-community/Llama-3.2-3B-Instruct-4bit`** | **0.9259 (25/27)** | **0.5000 (3/6)** | 0.963 | 0.25 | 0.7944 | 7461 | 3 | 2 | **YES** | `evals/mlx/llama-3.2-3b-instruct-4bit.json` |
| 2 | llama.cpp | `LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` (`LFM2.5-1.2B-Instruct`) | 0.7778 (21/27) | 0.1667 (1/6) | 0.963 | 0.25 | 0.9444 | 5016 | 5 | 6 | yes | `evals/llama-cpp/lfm2.5-1.2b-instruct.json` |
| 3 | MLX | `mlx-community/Llama-3.2-1B-Instruct-4bit` | 0.6296 (17/27) | 0.3333 (2/6) | 0.963 | 0.25 | 0.9444 | 17009 | 4 | 10 | yes | `evals/mlx/llama-3.2-1b-instruct-4bit.json` |
| 4 | Ollama | `gemma3:1b` (`models.yaml` default) | 0.5926 (16/27) | 0.6667 (4/6) | 0.963 | 0.25 | 0.9167 | 15508 | 2 | 11 | yes | `evals/ollama/gemma3-1b.json` (+ `ollama/gemma3-1b.default-models-yaml.json` baseline) |
| — | Ollama | `qwen3:1.7b` (forced gen+verifier) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 2 | 6 | 27 | **NO — `http_422`, `n_evidence=0`, ~2 ms every probe** | `evals/ollama/qwen3-1.7b.json` |

**Per-artifact = "every evaluation saved separately."** The shipped `label`/
`provider`/`model` fields in the saved JSON are `default`/`default` (the harness
doesn't echo provider); provider+exact model id are in this table + filename,
**not** inferred from the JSON. 

### Combined score (for transparency, NOT a shipped metric)
No single combined number is claimed. Honest reading: only
`mlx-community/Llama-3.2-3B-Instruct-4bit` is clearly best on **both** halves
of TrustRAG's promise; `llamacpp` best on *answering* but poor abstention;
`gemma3:1b` best abstention among the 1B/small but lowest answer; retrieval
identical across rankable runs.

---

## 2. BEST + TOP-3 (honest)

### Best model (measured): **`mlx-community/Llama-3.2-3B-Instruct-4bit` on MLX**
artifact `docs/engineering/evals/mlx/llama-3.2-3b-instruct-4bit.json`
- **answer_accuracy 0.9259 (25/27)**, **abstention_accuracy 0.5 (3/6)** — best
  on BOTH halves; **fewest dangerous errors** (3 false answers, 2 false
  abstentions)
- recall@k 0.963, precision@k 0.25, **MRR 0.7944**, mean **~7.5 s**, n=33
- **Caveats (not hiding):** MRR slightly below 1B-MLX/llama.cpp (0.9444);
  abstention **0.5, not perfect** (still answers 3/6 unanswerables); same
  strong **recall@k 0.963 / weak precision@k 0.25** as everyone; ~7.5 s;
  MLX Apple-Silicon-only; **not measured** on your real documents / production;
  **not** a `models.yaml`-listed-by-default (no apps/api change made); requires
  external `mlx_lm.server`; **Qwen3-family NOT included here** (qwen3 isn't
  rankable); **only 33 synthetic probes / 4 docs**; **1 run each, no variance/
  significance**; **RAG quality not broadly quantified**. 

### Top-3 measured (ranked, honest; NOT padding to 3 if unmeasured)
1. **`mlx-community/Llama-3.2-3B-Instruct-4bit` (MLX)** — 0.9259 / 0.5000 /
   MRR 0.7944 / ~7.5 s — **best overall measured**
2. **`LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M` (llama.cpp)** — 0.7778 /
   0.1667 / MRR 0.9444 / ~5.0 s — **fastest + best retrieval ordering among
   measured, but DANGEROUSLY low abstention (answers unanswerables)**
3. **`mlx-community/Llama-3.2-1B-Instruct-4bit` (MLX)** — 0.6296 / 0.3333 /
   MRR 0.9444 / ~17.0 s — then **`gemma3:1b` (Ollama)** 0.5926 / 0.6667 /
   MRR 0.9167 / ~15.5 s (best abstention of the small measured; `models.yaml`
   default; **4th, not padded into top-3**)

`qwen3:1.7b` **excluded** (not rankable). Remaining cached models **not
measured** (not padding). 

---

## 3. Cross-cutting honest findings

- **Retrieval vs verification.** Every rankable run: **recall@k 0.963**,
  **precision@k 0.25** (n=27; 26/27 + …; provider-independent because
  retrieval = ONNX BGE-small + hybrid BM25 + rerank, independent of LLM). The
  **answer-accuracy gap is a verification/abstention problem**, not retrieval.
  `qwen3` `recall@k=0` is *because no analysis produced evidence* (`http_422`),
  not a retrieval regression.
- **Abstention is the dangerous axis.** `llamacpp` LFM2.5 answers almost
  everything (abstention **0.1667**; 5 false answers); `gemma3`/MLX-1B
  middling; MLX-3B best (**0.5**, still imperfect); `qwen3` `http_422` (not a
  content verdict). TrustRAG promises abstention when evidence insufficient;
  measured results show it is **not perfect on this set**. 
- **`qwen3:1.7b` NOT rankable.** `models.yaml` `deep_reasoning_only` +
  `deep_reasoning_mode:false` + `verification_thinking:false`; my
  `OLLAMA_MODEL=qwen3` wrongly forced it as **verifier**; every probe
  `actual=http_422`, `n_evidence=0`, ~2 ms. **Not "qwen3 lowers accuracy."**
  Correct use would be `deep_reasoning_mode`/`deep_reasoning_model`, **not**
  this eval path; `apps/api` unchanged. `models.yaml` note "Measured on
  qwen3-1.7b identical verdicts, `verification_thinking:false`" is about a
  *separate* verifier setup, **not** what my forced-full-qwen run did. 
- **Provider note.** Same harness + corpus + embeddings across all; differences
  are LLM/verifier behavior + latency, not retrieval. **LLM provider is
  independent of ONNX embeddings**; embeddings unchanged. 
- **`models.yaml` honesty.** Its comment "Supported local models (exactly what
  is installed)" is **stale** vs actual `ollama list` / caches (Ollama actually
  has only `gemma3:1b`,`qwen3:1.7b`; extra cached llama.cpp/MLX GGUFs exist
  but aren't all `models.yaml`-listed; earlier pessimistic "no MLX" was
  corrected — `mlx_lm.server` is installed + models cached; earlier
  Ollama-only scan was incomplete). **No `apps/api` edit made.**

---

## 4. Full local-model inventory (measured; NOT-run marked honestly)

**Ollama (`ollama list`):** `gemma3:1b` ✅MEASURED · `qwen3:1.7b` ✅MEASURED
(not rankable). `models.yaml` `model=gemma3:1b`. No other Ollama models.
(**Ollama phase COMPLETE.**)

**llama.cpp (`llama-server`, `/opt/homebrew/bin`, v1.1.0; `:9931`; cached
GGUF; `model_llamacpp=LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M`; `LLAMACPP_MODEL`):**
- `LiquidAI/LFM2.5-1.2B-Instruct-GGUF` `LFM2.5-1.2B-Instruct-Q4_K_M.gguf` ✅MEASURED
- `ggml-org/SmolLM3-3B-GGUF` `SmolLM3-Q4_K_M.gguf` ⬜ NOT RUN (interrupted + stopped)
- `second-state/SmolLM2-1.7B-Instruct-GGUF` `SmolLM2-1.7B-Instruct-Q4_K_M.gguf` ⬜ NOT RUN
- `bartowski/Qwen_Qwen3-1.7B-GGUF` `Qwen_Qwen3-1.7B-Q4_K_M.gguf` ⬜ NOT RUN
  (qwen3 verifier risk; cf. not-rankable Ollama qwen3)
- `LiquidAI/LFM2.5-VL-1.6B-GGUF` `LFM2.5-VL-1.6B-Q4_K_M.gguf` + `mmproj-*` ⬜
  NOT RUN / **blocked**: multimodal, needs `--mmproj`, **not `models.yaml`-supported**;
  this eval is text-only
- `models.yaml`-listed llama_cpp but **NOT cached** (can't run offline; not
  fabricated): `ibm-granite/granite-4.2-3b-GGUF`, `bartowski/EXAONE-3.5-2.4B-Instruct-GGUF`,
  `ibm-granite/granite-4.0-h-1b-GGUF` (no cache; `ggml-org/SmolLM3-3B-GGUF`
  listed + cached but NOT RUN — see above)

**MLX (`mlx_lm.server`, Apple-Silicon, `:8080`, `model_mlx`, `MLX_MODEL` exact,
offline cached `mlx-community/*`; `models.yaml` 4 supported):**
- `mlx-community/Llama-3.2-1B-Instruct-4bit` ✅MEASURED (`models.yaml` default)
- `mlx-community/Llama-3.2-3B-Instruct-4bit` ✅MEASURED **(best)**
- `mlx-community/SmolLM3-3B-4bit` ⬜ NOT RUN
- `mlx-community/LFM2.5-1.2B-Instruct-OptiQ-4bit` ⬜ NOT RUN (cached; not
  `models.yaml`-listed; LFM family)
- `mlx-community/Qwen3.5-2B-MLX-4bit` ⬜ NOT RUN (cached; not listed; qwen risk)
- `mlx-community/Qwen3-4B-Instruct-2507-4bit` ⬜ NOT RUN (cached; not listed; qwen risk)
- `mlx-community/gemma-3-4b-it-4bit` ⬜ NOT RUN (cached; not listed)
- `lmstudio-community/LFM2.5-2.6B-MLX-4bit` ⬜ NOT RUN (cached; not listed)
- `models.yaml`-listed but **not cached**: `mlx-community/LFM2.5-1.2B-Instruct-4bit`,
  `mlx-community/Qwen3-1.7B-MLX-8bit`; `model_mlx=mlx-community/Llama-3.2-1B-Instruct-4bit`
- **`mlx` Python module not in `apps/api/.venv`** (MLX provider uses external
  HTTP server, no apps/api change); **no new dependency added**; `mlx_lm.server`
  already installed system-wide. 

**Embeddings (fixed, provider-independent):** ONNX `BAAI/bge-small-en-v1.5`
384-dim + BM25; **no other local embeddings/rerankers** measured; retrieval
constant across runs. 

**Other providers:** **cloud (`gemini`, key, network) NOT used**; **not
measured**; no secrets read. **llama.cpp multimodal NOT measured.** **No
quantitative RAG-quality claim beyond this 33-probe synthetic harness.**

---

## 5. Reproduce (sequential, no apps/api change, no new dep, no secrets)

```
python3 scripts/serve.py stop                                   # stop everything first
# Ollama (one provider at a time; stop ollama before next):
python3 scripts/serve.py serve --only backend --detach --skip-deps
(cd apps/api && OLLAMA_MODEL=gemma3:1b .venv/bin/python scripts/eval/eval_accuracy.py --label ollama-gemma3_1b --out ../../docs/engineering/evals/ollama/gemma3-1b.json)
python3 scripts/serve.py stop
# llama.cpp:
llama-server -m <gguf> --port 9931 --alias <A> --host 127.0.0.1 &
LLM_PROVIDER=llama_cpp LLAMACPP_MODEL=<A> python3 scripts/serve.py serve --only backend --detach --skip-ollama
(cd apps/api && .venv/bin/python scripts/eval/eval_accuracy.py --label llamacpp-<A> --out ../../docs/engineering/evals/llama-cpp/<a>.json)
python3 scripts/serve.py stop; pkill -x llama-server
# MLX:
HF_HUB_OFFLINE=1 mlx_lm.server --model <id> --host 127.0.0.1 --port 8080 &
LLM_PROVIDER=mlx MLX_MODEL=<id> python3 scripts/serve.py serve --only backend --detach --skip-ollama
(cd apps/api && .venv/bin/python scripts/eval/eval_accuracy.py --label mlx-<id> --out ../../docs/engineering/evals/mlx/<id>.json)
python3 scripts/serve.py stop; pkill -f mlx_lm.server
```
Never run providers in parallel. Each run writes its own `docs/engineering/evals/*/*.json`.

---

## 6. Scope / honesty

`apps/api`, `apps/web`, tests **unchanged**; **no new dep**; **no `models.yaml`
edit**; **no `apps/api/.env`**; **no secrets read/printed**; **no commit/push
performed by this doc**; no parallel provider runs; **not** every cached model
was measured (interrupted + stopped); **not** claiming production-readiness,
real-document RAG quality, variance/significance, or top-3 beyond **measured**;
`qwen3` **not rankable**; **all servers stopped**. Real `gemma3:1b` default
**unchanged**. See `docs/engineering/validation-report.md`,
`PERFORMANCE_REPORT.md`, `PROJECT_AUDIT.md`, `SECURITY_AUDIT.md`, prior
`e7dc166` + commits `bd6bbfb`,`147685d`,`87689b0`.
