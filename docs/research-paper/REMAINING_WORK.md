# CiteLatch: Claim-Level Verification and Selective Abstention in Local Retrieval-Augmented Generation

## Journal draft and evidence checklist

**December 18, 2026 · Author review required**

[Read the manuscript](CiteLatch_Research_Paper.pdf) or edit [main.tex](main.tex). The paper asks whether allowing more retries changed which questions received an answer. Its central comparison covers 27 questions on one local setup. It cannot establish factual superiority, equivalence or production readiness.

## Evidence behind the paper

| Part of the manuscript | Primary records | Limits |
|---|---|---|
| Retry experiment | [Analysis plan](../agent-handoff/p05-recovery-pilot.md), [three arms with traces](../../experiments/results/e6-fixture-v131-20261214/) and [paired summary](../../experiments/results/e6-fixture-v131-20261214/summary.json) | The earlier interrupted attempt is excluded. The completed configuration 1.31 pilot used the same generator and verifier weights and a fixed order. |
| ASQA delivery | [Paired counts](../../experiments/results/e2-local-p04-ec7311a/coverage.json) and [diagnosis review](../agent-handoff/p04-e2-diagnostics.md) | Neither eligibility criterion passed. Raw responses remain local. |
| WikiContradict | [Paired plan](../../experiments/results/e4-paired-local-20261214-continued/plan.json), [summary](../../experiments/results/e4-paired-local-20261214-continued/summary.json) and [interruption record](../agent-handoff/p04-e4-paired-pilot.md) | The question file contains 253 records. The earlier unpaired run used the same 30 questions. Its predictions are separate. The paired raw files remain local. |
| RAGTruth | [Source bootstrap](../../experiments/results/r05-ragtruth-20261216/), [interpretation](../agent-handoff/r05-experiment-report.md) and [earlier generation pilot](../research-readiness/EVAL_REPORT_PER_DATASET_2026-12-12.md) | The interval uses the original score direction. Original span offsets cannot label fresh responses. The completed-only proxy used a different, exploratory orientation. |
| Verifier diagnostic | [Label check](../agent-handoff/p04-verifier-diagnostic.md) and [summary](../../experiments/results/verifier-fever-local-20261214/summary.json) | The training mirror needs a provenance review. Agreement with 68 of 100 labels cannot justify using the verifier as a judge. |
| Later engineering checks | [Configuration 1.33 report](../engineering/backend-model-readiness-2026-12-18.md) | Model and software changes prevent a direct comparison with the recovery experiment. |

The earlier [engineering log](../engineering/backend-changelog-and-recommendations.md) and [research audits](../research-readiness/) retain additional results. The December 12 figures in [figs](figs/) belong to the previous manuscript. The current workflow diagram is typeset in the source.

## Before submission

1. **Confirm the target journal.** The venue remains undecided. Check the exact title, publisher, ISSN and current coverage in [Scopus Sources](https://www.scopus.com/sources). Review the journal’s article types, scope, length, review model, fees, template and research integrity policies. Prepare an anonymous version if required.
2. **Confirm the evaluation plan.** Follow the [decision log](../agent-handoff/decision-log.md) and [experiment matrix](../agent-handoff/r04-experiment-matrix.md). D-017 and D-028 keep formal collection on hold. The [input selection](../agent-handoff/p04-e2-input-freeze.md) records planned samples, without results.
3. **Resolve independent review.** Replace the single response slot in the historical annotation kit with separate blinded, randomized response slots. Define judgments for evidence adequacy, unsupported claims, contradictions and appropriate refusals. Confirm annotators, adjudication, consent and any institutional review before recruiting.
4. **Freeze the study.** Record a clean revision, input and model hashes, inference budgets, decoding settings, sampling and exclusion rules. Counterbalance execution order. Separate service failures from abstentions and archive rejected attempts. Verify dataset licensing and what reviewers can access before sharing evidence.
5. **Complete author review.** Confirm author order, contact details, affiliations, contributions, conflicts, funding and data availability. Disclose AI-assisted drafting and editing according to journal policy. Verify each source and quotation against the original. Use the institution’s approved similarity service only with authorization to upload the manuscript.
6. **Check the final files.** Adapt the references to the journal style. Inspect the title page, diagram, tables, equations and hyperlinks in the compiled PDF. Confirm that the final manuscript and any supplementary material use the same release.

## Build the PDF

From `docs/research-paper` with a TeX distribution that includes TikZ, tcolorbox and latexmk, run

```console
latexmk -norc -pdf -interaction=nonstopmode -halt-on-error -outdir=build main.tex
```

Inspect `build/main.pdf` and the build log. Replace `CiteLatch_Research_Paper.pdf` only after review. The build directory is ignored by Git.
