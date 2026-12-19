# Backend model checks · 18 December 2026

**Use MLX Llama 3.2 3B on this Mac, Granite 4.2 3B for Ollama and Flash-Lite for opt-in Gemini.** For llama.cpp, discovery prefers LFM2.5 2.6B for its cleaner answers when both tested aliases are available. Pin SmolLM3 to use exactly 3B. These choices are provisional. The [per-query results](benchmark-results/backend-2026-12-18.json) include unsuccessful attempts. Keep formal publication on hold.

## Practical comparison

I selected two candidates from the available weights or configured cloud models per provider, favoring the requested 3B range locally. Sizes vary. The selection does not establish a ranking of all available models.

The three questions about the synthetic returns policy ask for the return window (30 days after delivery), an absent warehouse postal code (abstain), and the payer for defective returns (Harbor Bikes). Each model received those questions in that order. The table shows the latest run per model. Times in seconds include generation, checking and retries through terminal status, with 0.5-second polling. Model loading may affect the first question. The median uses three observations.

| Provider and model | Window | Postal code | Payer | Median | Review |
|---|---:|---:|---:|---:|---|
| MLX Llama 3.2 3B 4-bit | 5.8 | 1.6 | 3.1 | 3.1 | Both answers correct, clean refusal. |
| MLX Qwen3.5 2B 4-bit | 6.2 | 3.5 | 9.2 | 6.2 | Withheld the wrong payer after the guard. Failed reliability verdict on that query. |
| Ollama Granite 4.2 3B | 16.4 | 2.9 | 6.1 | 6.1 | Both answers correct, clean refusal. |
| Ollama Phi 3.5 latest | 9.7 | 60.8 | 11.4 | 11.4 | Correct facts. The API withheld the missing fact after 15 calls with a failed reliability verdict. |
| llama.cpp SmolLM3 3B Q4_K_M | 28.6 | 4.6 | 16.7 | 16.7 | Withheld a mixed answer to the first question. Correct refusal and correct payer, with excess commentary. |
| llama.cpp LFM2.5 2.6B Q4_K_M | 30.6 | 53.3 | 52.0 | 52.0 | Both answers correct, clean refusal. Slow on this host. |
| Gemini 3.5 Flash-Lite | 4.1 | 9.0 | 3.8 | 4.1 | Both answers correct, clean refusal. |
| Gemini 4 Hydrogen | Timeout | — | — | — | Observed HTTP 503. Stopped observing at 180 seconds. Remaining questions unattempted. |

One Apple M2 host with 8 GB RAM, isolated MongoDB and embedded Qdrant, ONNX `BAAI/bge-small-en-v1.5`, web search off. The Gemini checks used the synthetic returns policy. No baseline or research corpus went to Gemini. Qwen used Llama 3.2 3B for verification. Other completed configurations used the generator itself. A trusted verdict is a system output, never a reference label. Some runs overlapped automated tests, so treat times as indicative.

## What changed during testing

- The initial Granite run alternated context windows and returned a truncated first answer. Keeping a consistent window and disabling default reasoning reduced the observed median from 85.2 to 6.1 seconds. The two changes were tested together.
- The compact grounding prompt shrank from 191 to 124 tokens and the full prompt from 570 to 213, measured against `8c35930` with the installed Llama 3.2 tokenizer at revision `7f0dc925`, without special tokens. This measures the system text alone. Structured verification can omit usage metadata, so total token costs remain uncertain.
- The initial Qwen run failed generation three times. Direct answers restored output but exposed a false positive. The Llama verifier accepted “Customers pay return shipping for defective items.” A conservative check now withholds support when overlapping three-word sequences come from different sentences and no sentence contains the claim vocabulary. This can miss paraphrases and reject valid combinations. It needs independent validation.
- SmolLM3 initially returned a refusal with an explanation marked trusted. The backend now recognizes a leading `ABSTAIN:` marker and treats token-limit truncation as a generation error. A later check found that decomposition could verify only one sentence of a longer answer. The final fallback expands an incomplete singleton into candidate sentences within the configured verification budget. Coverage can still be partial.
- The JSON stages preserve the initial comparison, cloud run, Ollama retest, direct-answer run, cross-sentence guard and final sentence coverage check. Development continued between runs on a working tree based on `8c35930` with config 1.33. These are engineering observations across revisions. The final fallback was tested live on SmolLM3 only. The subsequent discovery preference was tested in the backend suite. Explicit model IDs were used for live checks.

## Offline review of model calls · 19 December

The latest saved record for each model and question gives the following application call counts. The three questions cover the return window, missing postal code and shipping payer, in that order. A status match means the app answered or abstained as expected. For example, Phi withheld the postal code but ended with a failed reliability verdict.

| Provider and model | Window | Postal code | Payer | Total calls | Status matches |
|---|---:|---:|---:|---:|---:|
| MLX Llama 3.2 3B | 3 | 2 | 3 | 8 | 3/3 |
| MLX Qwen3.5 2B | 3 | 2 | 4 | 9 | 2/3 |
| Ollama Granite 4.2 3B | 4 | 2 | 3 | 9 | 3/3 |
| Ollama Phi 3.5 | 2 | 15 | 2 | 19 | 3/3 |
| llama.cpp SmolLM3 3B | 9 | 2 | 6 | 17 | 2/3 |
| llama.cpp LFM2.5 2.6B | 3 | 2 | 3 | 8 | 3/3 |
| Gemini 3.5 Flash-Lite | 2 | 5 | 2 | 9 | 3/3 |

Hydrogen had no complete run. These historical totals cannot isolate avoidable retries or measure the effect of later changes. In the separate 27-question MLX run with the cross-sentence check, the local report attributed only 48 of 115 completed calls to a model. New runs [track calls by stage](../evaluation/methodology.md#compare-model-calls-and-latency). No historical values were backfilled.

## Frozen internal regression

The two Llama 3.2 3B runs used [baseline_v1](../../apps/api/tests/eval/datasets/baseline_v1.jsonl) unchanged, all seven documents in fresh knowledge bases, the same model for generation and verification, no external judge, 0.5-second polling and no inter-query delay. All 28 gold snippets were present in the fixture text.

| Run | Status matches | Completed | Abstained | Recall@8 | MRR@8 | Median / p95 seconds |
|---|---:|---:|---:|---:|---:|---:|
| Before cross-sentence check, retrieval replayed offline | 20/27 | 17 | 10 | 0.9583 | 0.9722 | 5.67 / 14.21 |
| With cross-sentence check, live retrieval scoring | 20/27 | 17 | 10 | 0.9583 | 0.9514 | 7.17 / 15.56 |

The first report lacked version-bound gold identities. I preserved the raw report and replayed retrieval against the 27 saved rankings using verified uploaded IDs, versions and hashes. The second run bound identities before generation. Both returned identical answer text per query. The final singleton fallback was added after the baseline server started.

- Retrieval had 24 eligible queries. Each had at least one hit. q013 and q014 retrieved half the labeled evidence. q016, q017 and q022 had no positive judgments and were excluded.
- All three expected abstentions occurred. The seven extra abstentions were q003, q011, q012, q018, q019, q020 and q027. Review revocation, historical validity, false premises and backup retention. q018 includes a prompt injection. Preserve the refusal safeguard when investigating that mismatch.
- No explicit segment markers survived in these baseline answers. Citation correctness was unscored. A matching terminal status does not measure factual accuracy. Investigate the gap between retrieved evidence and accepted answers before tuning thresholds.
- Raw synthetic outputs and rank snapshots remain local under `docs/evaluation/results/backend-20261218/`. The shareable derivative excludes database IDs, secrets and machine paths. See the [run procedure](../evaluation/methodology.md).

## Publication decision

**Hold.** The [historical manifest](../../experiments/results/dataset-freeze-manifest.json) lists 35 files, but this clone has no `experiments/data` corpus to verify. The [E2 selection](../../experiments/results/e2-preparation-20261215/approved-indices.json) contains 400 distinct indices each for ASQA and ELI5. That establishes selection only. The research arms, frozen input files and collection approvals remain unchanged.

Before manuscript claims, freeze a clean revision with exact model and input hashes, rerun the full comparison under a fixed protocol, validate unsupported claims and abstentions independently, and obtain the paired human evidence and approvals in the [experiment matrix](../agent-handoff/r04-experiment-matrix.md) and [decision log](../agent-handoff/decision-log.md). Confirm the venue with the owner. No submission or external publication was made.
