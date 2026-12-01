# TrustRAG performance report

**2026-12-01 · `feature/trustrag-refined` · baseline `1e98f0c` plus working-tree fixes**

**No production capacity or speedup claim.** This pass measured local suites and a web build and reviewed historical workloads. There is no paired service-latency baseline for the December fixes. See the [integrated audit](FINAL_PROJECT_AUDIT.md), [security review](SECURITY_REPORT.md) and [release gates](PRODUCTION_READINESS.md). The November 29 report is preserved at `1e98f0c:docs/engineering/PERFORMANCE_REPORT.md`.

## December measurements and historical comparisons

| Check | Result | Scope |
|---|---|---|
| API: pytest | 892 passed, 10 warnings, 81.48% coverage (78% floor), 19.32 s | Python 3.11.15, pytest 9.2.0, Darwin. November: 889 passed, 81.31%, 23.64 s. Different test sets; these times are not service latency. |
| Web: lint, tokens and Vitest | Passed; 14 token values matched, 103 tests in 23 files, two workers, 14.95 s | Node 24.22.1, npm 12.2.3, Vitest 5.1.2. New progress and retry checks use mocked transport; no ingress or capacity result. |
| Web: `npm run build` | Vite 6.4.6, 2.46 s; November final build 2.50 s | Single samples, no demonstrated trend. |
| Browser status polling | November synthetic slow-read regression: five calls before versus one outstanding after | Bounds overlap, not production latency or throughput. December verifies display of a persisted snapshot after disconnect, not an improvement in browser runtime. |
| Ollama missing-tag path | Removes the extra catalog GET and substitute POST when the prior adapter could find a same-family tag | Source delta and mock-backed behavior only. No live latency or token-cost reduction measured. |
| Playwright, one worker | November: 4/4, then 3/4 and 2/4; failed cases stopped at registration HTTP 429 | No December rerun. Not an inference, streaming or load test. |
| Loopback API and provider | November storage-ready against MongoDB and in-memory Qdrant; Ollama catalog responded. December inference endpoint probes refused connections. | No fresh integrated run, end-to-end inference, Docker image boot, or target ingress test. |

Selected Vite outputs (raw/gzip kB as reported by the build):

| Chunk | November final | December |
|---|---:|---:|
| CSS | 102.29 / 16.65 | 102.29 / 16.65 |
| React vendor | 180.78 / 59.55 | 180.78 / 59.55 |
| FormattedAnswer | 158.86 / 48.15 | 158.86 / 48.15 |
| PlaygroundPage | 39.40 / 11.23 | 39.54 / 11.27 |
| LandingPage | 44.31 / 13.50 | 44.31 / 13.50 |

These are individual code-split files, not total route bytes or measured transfer. The session fix intentionally starts with a cold cache on an explicit authentication transition, not on normal navigation. No browser timing or cache hit-rate effect was measured. Measure route fetches and rendering before splitting the answer renderer further. Build output includes sourcemaps; check serving policy at the edge.

## Load and resource limits

`load-test/smoke.js` ramps to 10 VUs over roughly 35 seconds and targets five inexpensive reads. It gates on failures <1%, p95 <300 ms, p99 <500 ms and checks >98%. CI sets `RATE_LIMIT_PER_MINUTE=100000` for this smoke. There is no new k6 result, so the **current k6 gate is unverified**. This smoke does not exercise ingestion, embeddings, verification, streaming or OCR.

Historical default-limit runs reported roughly 27–34% failed requests with observed 429s and aggregate p95 around 11–12 ms; one setup attempt aborted. A fast p95 that includes rejected requests does not establish capacity. The script refinement improved error reporting without hiding 429s. Current `setup()` still POSTs registration with supplied credentials, so it is not a pure account-reuse path; setup responses affect global metrics. The `/analyses` custom check accepts 404 even though an authenticated successful list is HTTP 200; k6 itself still counts that 404 as a failed request. Correct both contracts before relying on per-endpoint diagnostics, without weakening thresholds or exempting protected routes. Failure of the historical default-limit runs does not prove failure of the elevated-limit CI job.

ONNX embedding results use a process-local LRU. Model artifacts on disk are not an embedding-result cache. API, web and Qdrant already have Compose memory, CPU and PID limits and log rotation; those caps don't establish peak RSS, parser memory, vector growth or SSE capacity. A prior claim-retrieval result of roughly 200 ms to 52.87 ms was measured with mocked 50 ms retrievals, not external Qdrant. Generation HTTP pooling and provider probe lifecycles are separate; do not assume the same connection behavior.

## RAG evidence and evaluator limitations

The following are **historical JSON results**, independently read but not rerun. Each file records 33 probes: 27 answerable and 6 unanswerable. Labels describe the artifact, not independently verified settings for each graph stage.

| Historical configuration | Answerable substring match | Correct abstention | Evidence hit rate / precision proxy / MRR | Mean create-to-polled-result |
|---|---:|---:|---:|---:|
| MLX Llama 3.2 3B | 25/27 | 3/6 | 0.963 / 0.2275 / 0.7944 | 7.461 s |
| llama.cpp LFM2.5 1.2B | 21/27 | 1/6 | 0.963 / 0.25 / 0.9444 | 5.016 s |
| MLX Llama 3.2 1B | 17/27 | 2/6 | 0.963 / 0.25 / 0.9444 | 17.009 s |
| Ollama Gemma 3 1B | 16/27 | 4/6 | 0.963 / 0.25 / 0.9167 | 15.508 s |
| Forced Qwen3 1.7B | Not comparable: 33 HTTP 422 responses | Not scored | Not comparable | About 0.002 s to rejection, not inference |

The two Gemma artifacts report identical aggregates; don't count them as independent repetitions. The MLX 3B precision proxy is **0.2275**, not 0.25 as in the older model comparison. LFM2.5 had the shortest mean among rankable runs; the MLX 3B configuration matched the most answerable prompts; Gemma abstained most often where expected. Six unanswerable examples and varying configurations do not justify changing the production default. Quality differences cannot be attributed solely to verification when generation and evidence rankings vary.

The saved artifacts predate [evaluator v2](../../apps/api/scripts/eval/README.md#reading-v2-results). V2 fixes substring precision, recognizes `outage`, and excludes non-quality outcomes from quality denominators while reporting their counts. Unavailable evidence is separate from a successful empty response. Mean latency includes polling overhead but not the separate evidence read; the scored-only mean excludes non-quality outcomes. Preserve the denominators and do not pool v1 and v2.

These are still substring measures, not entailment or citation correctness. “Recall” is an evidence-text hit rate, not gold chunk recall; MRR is the first matching position in served evidence, not retriever rank. API-recorded model and configuration fields do not independently prove execution or fallback. No fresh model matrix was run; see the [provider evaluation](MODEL_PROVIDER_EVALUATION.md).

Reuse `apps/api/tests/eval/metrics.py` for gold-ID, claim and citation scoring. Label pre-generation candidates and independently check citation support. Pin corpus, chunker, embedder, settings and hardware. Change generation and verification one at a time and repeat cold/warm runs. Include unanswerable, contradiction, temporal and OCR cases, and report infrastructure errors separately from quality misses. Do not send private data to an external judge.

## Measurements needed before sign-off

1. Run cheap-read CI smoke and staging admission tests separately. Isolate setup traffic and report accepted-request latency independently from 429s.
2. Run a realistic mixed upload/analysis workload using the intended storage and model settings. Report p50/p95/p99 for queue wait, retrieval, generation, verification and terminal delivery, plus peak RSS, event-loop delay, provider concurrency, disk growth and disconnects. Measure cold starts and graceful drain separately from warm steady state.
3. Measure real browser request volume and terminal latency with and without disconnects; the fixed single-flight polling behavior is only measured in a synthetic test. Evaluate embedding batching, HTTP client lifetime and Qdrant tuning only where the relevant stage dominates and quality stays in budget.
