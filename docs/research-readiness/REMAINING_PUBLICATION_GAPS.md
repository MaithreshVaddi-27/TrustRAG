# Remaining Publication Gaps — Ordered (2026-12-09 audit)

Ordered by dependency: each step unblocks the next. Effort/risk notes are auditor estimates, not commitments.
Companion: `FINAL_RESEARCH_AUDIT.md` (findings F1–F12), `EXPERIMENT_RESULTS_SUMMARY.md` (recalculated evidence).

## P0 — Finish or fix what is already running (days, no new infra)

1. **RAGTruth detection: terminate-or-complete decision.** The run has no checkpointing and wrapper throughput
   (~12 texts/s) implies hours more. Options: (a) let it finish untouched; (b) kill and rerun with a
   *pre-registered subsample* (e.g. test 900 = 300/task) + checkpointed per-response outputs; (c) increase embedding
   micro-batch via existing config knobs (implementation change — needs separate approval). Until one is chosen,
   Gate 5 factuality evidence does not exist.
2. **Save per-query raw rankings for RGB** and fix the EMB query-prefix handicap (`embed_query` for queries),
   then rerun RGB ranking (or explicitly retire RGB pool ranking as evidence — leakage F1 may make rerun moot;
   an open-corpus RGB variant would need re-pooling from a real index).
3. **Run RAGBench support detection** (`experiments/scripts/ragbench_support.py`, script ready) on sampled rows;
   record raw per-sentence scores like HaluEval.
4. **Regenerate freeze manifest on a clean tree** (current: `dirty:true` at `c39bfb0`); verify Qdrant collection
   schema is actually pinned by the manifest (unverified in audit).

## P1 — Data integrity (Gate 2 completion; no servers needed)

5. **WikiContradict sourcing:** contact authors / check paper supplementary links; until obtained, Gate 2 cannot
   complete and conflict-detection claims must exclude it explicitly.
6. **Mirror provenance audits:** TimeQA (`hugosousa`), FEVER (`copenlu`), HotpotQA (`lucadiliello`) — diff against
   official releases or replace with official sources; record licence texts for RAGBench (empty via API) and RGB ("Other").
7. **FreshQA canonical snapshot:** confirm which linked sheet is current, freeze a dated CSV with its answers/review
   dates; document version.
8. **Freeze full test splits** for RAGBench/ALCE/TimeQA-hard with hashes (manifest), and record the sampling frames
   (replace first-100 convenience samples with seeded random samples where claims will rest on them).
9. **Generator cutoff/leakage documentation** once generators are chosen (P2), before any FreshQA/RGB superiority claim.

## P2 — Generation stack + baselines (Gate 3; the critical path)

10. **Stand up identical-budget generation:** one local 3B–4B generator + one frontier/cloud generator, decoupled
    verifier (≥3B specialist or cross-encoder/NLI — not the generator), `temperature=0.0`, same chunker (512/64),
    same embedding/hybrid index. Verify live end-to-end first (all prior live claims are NOT VERIFIED, F12).
11. **Implement B1–B5 + T-Full** exactly as checklist specifies, including pre-fix T-Full ablation anchor.
    I-08 latency benchmark (reranker on/off at pipeline level) belongs here, with stage p50/p95 + token costs (I-09 fields exist).
12. **ALCE citation scoring** (generation + entailment judge that is not the generator family) and **wrong-version
    answering** evaluation (TimeQA-hard/FreshQA/RGB-counterfactual + versioned enterprise pairs).

## P3 — Human evaluation (Gate 4; needs people, start recruiting early)

13. **Blind dual annotation**, n≥200 stratified across factual/multi-hop, temporal/superseded, conflicting,
    unanswerable/false-premise; strip system identity, randomize order; atomic precision + citation entailment +
    wrong-version handling + abstention appropriateness.
14. **IAA reporting** (Cohen's/Fleiss' κ, target ≥0.75) with blind third-reviewer adjudication; publish rubric.

## P4 — Full metrics, ablations, statistics (Gate 5)

15. **Metric suite on system outputs:** retrieval Recall/Precision/HitRate/MRR at served k=3/k=8 (uncompressed ranks);
    RAGTruth Span F1 + FActScore precision on delivered *and* withheld drafts; ALCE citation P/R + version-match;
    selective risk (coverage, TPR/FPR, AUARC at matched coverage); systems cost/latency breakdown (I-08/I-09 fields exist).
16. **Remaining ablations:** w/o decomposition; w/o claim-targeted retrieval; temporal filter on/off in targeted
    retrieval; verifier coupling; recovery budget 0/1/2. (Reranker on/off done at proxy level only.)
17. **Statistics to spec:** bootstrap B=10,000 (currently B=2,000), Holm–Bonferroni across each comparison family
    (implemented, never applied), exact McNemar retained for discordant <25.

## P5 — Release package (Gate 6)

18. **Versioned raw release:** prediction JSONLs + traces + annotation rubrics under a release directory with the
    clean-tree freeze manifest; dataset licence verification completed (P1.6) before redistribution.
19. **Limitations section finalization** (quantization failures, verification-latency domination, English-only
    embeddings, static-vs-live domain shift, RGB leakage, HaluEval synthetic negatives, mirror provenance).

## Explicitly not gaps

- Engineering unit evidence is strong (991 + 112 tests independently reproduced). Gate 1 is complete.
- HaluEval negative result is recalculation-verified and publishable as a *component* finding (relevance ≠ entailment).
- CRUD-RAG exclusion and HaluEval limitations are correctly documented; no action needed beyond keeping them out of primary claims.
