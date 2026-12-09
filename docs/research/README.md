# Research Documentation

Independent audit, evaluation, and publication-readiness documentation for TrustRAG.
Experiments (datasets, per-dataset scripts, raw results) live outside `docs/` in repo-root
[`experiments/`](../../experiments/README.md) by design; this tree holds the reports about them.

| Directory | Contents |
|---|---|
| [`audit/`](audit/) | Independent audits and session/verification records |
| [`evaluation/`](evaluation/) | Experiment results summary and cross-dataset comparison |
| [`planning/`](planning/) | Roadmap, remediation plan, research-gap plan, remaining gaps |
| [`publication/`](publication/) | Peer-reviewed publication readiness checklist (Gate 1–6) |
| [`reports/`](reports/) | Phase 1–3 inspection reports (environment, models, manual, quality/security, frontend) |
| [`archive/`](archive/) | Superseded snapshots kept for history — do not cite as current state |

## Entry points (read in this order)

1. [`audit/final-research-audit.md`](audit/final-research-audit.md) — latest independent verdicts
   (Engineering PARTIAL · Contribution NOT VERIFIED · Experiments PARTIAL · Reproducibility PARTIAL · Publication FAIL-as-submission).
2. [`evaluation/experiment-results-summary.md`](evaluation/experiment-results-summary.md) — recalculated results per experiment.
3. [`evaluation/evaluation-comparison.md`](evaluation/evaluation-comparison.md) — cross-dataset comparison table.
4. [`publication/research-publication-checklist.md`](publication/research-publication-checklist.md) — Gate 1–6 checklist, evidence-ticked.
5. [`planning/remaining-publication-gaps.md`](planning/remaining-publication-gaps.md) — ordered remaining work (P0–P5).
6. [`planning/implementation-roadmap.md`](planning/implementation-roadmap.md) — engineering items I-01–I-15 (note: header overclaims; see audit).

## Conventions

- Filenames: `kebab-case.md` (repo convention for docs). One concern per directory.
- Raw data and machine-generated results are **not** stored here — see `experiments/data/` (gitignored)
  and `experiments/results/` (committed raw JSON/CSV).
- Superseded documents move to `archive/` rather than being deleted; cite the audit for current state.
