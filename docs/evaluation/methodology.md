# Application evaluation

Use this procedure to compare changes on the same small fixture. For results and failure cases see the [December 18 report](../engineering/backend-model-readiness-2026-12-18.md). The [33-probe harness](../../apps/api/scripts/eval/README.md) and [research experiments](../../experiments/README.md) use different inputs and scoring.

## Frozen baseline

Keep [baseline_v1.jsonl](../../apps/api/tests/eval/datasets/baseline_v1.jsonl) and its [seven source files](../../apps/api/tests/eval/fixtures/corpus/) unchanged. Add a new dataset version for changed questions. The set includes 14 factual, three temporal, three conflicting, two missing-evidence and five adversarial questions. Treat this as a regression check. It cannot establish general performance.

## Run procedure

1. Use a disposable account and an empty knowledge base. Upload all seven fixture files without editing them. Wait for indexing to complete. Confirm the provider and model can serve a request. A full run can incur inference costs.
2. From the repository root set `KB_ID`, `TOKEN`, `PROVIDER` and `MODEL` in the current shell. Use a short-lived token and a trusted machine. Command arguments may be visible to other processes. Keep credentials and raw outputs private.

   **macOS or Linux**

   ```bash
   apps/api/.venv/bin/python scripts/eval/run_baseline_eval.py --kb-id "$KB_ID" --token "$TOKEN" \
     --llm-provider "$PROVIDER" --llm-model "$MODEL"
   ```

   **PowerShell**

   ```powershell
   .\apps\api\.venv\Scripts\python.exe scripts\eval\run_baseline_eval.py --kb-id $env:KB_ID --token $env:TOKEN --llm-provider $env:PROVIDER --llm-model $env:MODEL
   ```

3. The [runner](../../scripts/eval/run_baseline_eval.py) checks filenames and byte hashes for the default fixture and binds judgments to uploaded document IDs and versions. Keep the knowledge base unchanged during the run.
4. Review the JSON under `docs/evaluation/results/`. Preserve failed runs. The runner exits with code 2 for incomplete query execution or mixed configuration versions. Omit `--post-experiment` because the [current router](../../apps/api/app/api/router.py) has no experiments endpoint.

## Compare model calls and latency

Use `token_usage.calls` for completed application calls and `by_model` for their model IDs. A structured verifier can hide the model ID, so CiteLatch reads it from the underlying client and uses `unknown` if unavailable. Token totals are best effort. A response with missing or malformed usage data can contribute zero tokens.

New runs include `token_usage.by_stage` for generation, query rewriting, decomposition and individual, batch or fused verification. Each stage reports completed `calls`, `failed_calls` (including cancellations) and cumulative `elapsed_ms` across both outcomes. Concurrent calls can overlap. Use terminal latency for the user’s wait time. An SDK may retry internally, so application counts cannot establish the number of billable requests.

For a cloud analysis, each dispatched call reserves a slot before it starts. A failed or cancelled call consumes that slot because the provider may have processed it. Calls blocked before dispatch do not count. Local analyses retain their existing recovery and verification limits.

Older reports lack stage timings and may have incomplete model attribution. Missing measurements are unknown. Compare retries only when the attempt history is available.

## Read the scores

- **Terminal status** compares the expected answer or abstention outcome with the observed status. A completed answer can still be factually wrong.
- **Retrieval** uses gold snippets and source identities. Report the cutoff, eligible query count and exclusions with recall and reciprocal rank. Queries without positive judgments cannot contribute positive retrieval labels.
- **Citation correctness** checks explicit segment references against served evidence, gold snippets and applicable document identities. Missing markers or unavailable judgments leave the metric unscored. A matching snippet alone cannot prove entailment.
- **Verification** reports model judgments. Record the generator and verifier separately, including shared weights. Review unsupported claims and extra abstentions by hand.
- **Latency** depends on the provider, load state and polling interval. Report timing definitions, service failures and exclusions. Keep model and input revisions fixed when comparing one setting.

See [metrics](../../apps/api/tests/eval/metrics.py), [dataset tests](../../apps/api/tests/eval/test_baseline_dataset.py) and [runner tests](../../apps/api/tests/eval/test_baseline_runner.py).

## Historical snapshot

The following table preserves September 19 values and the original broken run. Its scoring rules and eligible counts can differ from the current runner. Keep these rows separate from later results.

| Date | Config | Dataset | recall@k | hit_rate | MRR | nDCG | coverage | contra | citation | abstain | p50 | p95 |
|------|--------|---------|----------|----------|-----|------|----------|--------|----------|---------|-----|-----|
| 2026-09-19 | trustrag_full | baseline_v1 | 0.88 | 0.88 | 0.88 | 0.88 | 0.92 | 0.00 | 1.00 | 0.04 | 3624 | 13448 |
| 2026-09-19 | trustrag_norecovery | baseline_v1 | 0.88 | 0.88 | 0.88 | 0.88 | 0.68 | 0.14 | n/a¹ | 0.16 | 2892 | 9211 |
| 2026-09-19 | trustrag_denseonly (v2) | baseline_v1 | 0.88 | 0.88 | 0.88 | 0.88 | 0.92 | 0.00 | n/a¹ | 0.00 | 2022 | 11748 |
| 2026-09-19 | trustrag_rerank | baseline_v1 | 0.88 | 0.88 | 0.88 | 0.88 | 0.92 | 0.00 | 1.00 | 0.04 | 2940 | 11786 |
| 2026-09-19 | trustrag_denseonly (v1, broken) | baseline_v1 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | n/a¹ | 0.00 | 119 | 167 |

¹ The original citation check covered the existence of served segment references. The current scoring rule is described above.
