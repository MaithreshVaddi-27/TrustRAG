# Measure and tune CiteLatch

Start with a supported question and a question the document cannot answer. Run both with web search off. Keep the same corpus, provider, model ID and settings while changing one thing at a time. Check evidence quality after each change.

## Find the slow stage

| Observation | First check |
|---|---|
| The first request is slow | Record model loading separately from warm requests. Confirm that the server kept the same model resident. |
| Indexing is slow | Separate parsing and OCR time from embedding and database writes. Verify the cached ONNX weights and check memory pressure before increasing batch size. |
| Retrieval is slow | Inspect dense and sparse timings, the active execution provider and whether reranking was enabled. Compare evidence recall as well as elapsed time. |
| Generation is fast but answers take longer | Review claim decomposition, verification, retries and recovery in the trace. An abstention can require multiple model calls. |
| Results differ across runs | Record the exact model ID, revision, decoding settings and document hashes. Check whether a provider loaded a different model. |

## Choose a starting configuration

- Follow [provider setup](../../README.md#2-configure-local-inference). On 8 GB hosts start with one API worker and one inference server. Limit local concurrency to one for a serial model server.
- BGE embeddings run locally through ONNX with every provider, including Gemini. [Verify the cached files](../../scripts/README.md#models) first. Reranking is a separate, optional pass. Measure its effect before enabling it.
- Check the [December 18 results](../engineering/backend-model-readiness-2026-12-18.md) for examples of provider errors and extra abstentions. A small synthetic check cannot rank models across machines.
- For repeatable runs follow the [baseline procedure](../evaluation/methodology.md). Record median and p95 latency, request failures, call counts, missed answers and unsupported answers. Keep the same scoring denominator when comparing runs.

<a id="8-concurrency--timeouts-free-correctness--speed"></a>

## Concurrency and timeouts

The API chooses defaults from the detected memory limit. On Linux it checks the standard cgroup v2 and v1 memory files at the mount root. A nested or nonstandard mount can still report host RAM. Check the hardware profile before running a large job.

| Memory | Local requests per event loop | Embedding batch | Max automatic ONNX threads |
| --- | ---: | ---: | ---: |
| Up to 8.5 GiB | 1 | 8 | 2 |
| Over 8.5 through 16.5 GiB | 2 | 32 | 4 |
| Over 16.5 GiB | 4 | 64 | 4 |

ONNX uses half the available logical CPUs, rounded down with a minimum of one, up to the cap above. Idle inference threads sleep. Explicit `ONNX_INTRA_OP_THREADS` takes priority over `OMP_NUM_THREADS`. For less load, set both to 1, `ONNX_EMBED_MICRO_BATCH=4` and `LOCAL_LLM_MAX_CONCURRENCY=1` before starting the API. Smaller batches and less parallelism can increase elapsed time.

The llama.cpp launcher allocates 4,096 context tokens per slot and uses the same automatic CPU thread budget unless you set `LLAMA_ARG_THREADS`. The MLX launcher keeps one prompt cache per server. Each additional model server still needs memory for its weights. Record the effective settings before a research run and start a fresh freeze if they change.

### GPU selection

On Apple Silicon, MLX uses Metal for generation. The llama.cpp launcher requests full layer offload on Apple Silicon and when the NVIDIA probe succeeds. Check the model server's logs to confirm how many layers it could offload.

For embeddings and reranking, `ONNX_PROVIDERS=auto` tries the first provider advertised by ONNX Runtime in this order — CUDA, MIGraphX, ROCm, DirectML. CPU handles unsupported operations and is the fallback if automatic GPU session initialization fails. A GPU requires a compatible runtime and driver. The default CPU package alone cannot enable CUDA.

On the M2, auto keeps the dynamic ONNX models on CPU. Core ML handled 295 of 606 BGE nodes in a local profile and increased elapsed time. To test a different runtime, set `ONNX_PROVIDERS` to a comma-separated list such as `CoreMLExecutionProvider,CPUExecutionProvider` and restart the API. Look for `ONNX session initialized` in the logs. The registered providers describe available execution paths. Use profiling to check where individual operations ran.

### Timeouts and pooling

The default retrieval fallback allows 45 seconds per branch and 60 seconds for the combined search. A timeout in either branch fails that hybrid search. When the router splits a question, successful subqueries can still contribute results. The analysis deadline is checked between stages. It cannot cancel every in-flight request.

Use [metrics access controls](../security/security-controls.md) when monitoring a deployed service. Increasing the rate limit cannot shorten model execution time.
