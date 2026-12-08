# TrustRAG Research Readiness — Benchmark Survey, Gap Analysis & Peer-Reviewed Evaluation Plan

- **System Audited:** TrustRAG ([branch `feature/trustrag-refined`](file:///Users/maithresh/Documents/TechCode/Projects/TrustRAG))
- **Purpose:** Evaluate existing English-language RAG/hallucination benchmarks, establish an uninflated research gap grounded in TrustRAG's measured architecture, and specify a peer-reviewed evaluation methodology.
- **Zero-Fabrication Notice:** No benchmark numbers are claimed beyond measurements directly executed against the running system in Phase 2–3 (`baseline_v1.jsonl` & adversarial audits). Benchmark metadata below reflects verified primary sources.

---

## 1. Survey of English-Language Benchmarks & Justification of Additional Suites

### 1.1 Requested Core Benchmarks

| Benchmark | Primary Paper & Venue | Core Tasks | License | Official Splits | Annotation Quality & IAA | Suitability & Limitations for TrustRAG |
|---|---|---|---|---|---|---|
| **RAGTruth** | Niu et al. (*ACL 2024*, Particle Media) | Hallucination detection & span attribution across **Open-Domain QA** (MS MARCO), **News Summarization** (CNN/DM), **Data-to-Text** (Yelp) (`~18,000` responses from 6 LLMs) | Academic / Research (`ParticleMedia/RAGTruth`; repo includes MIT terms — verify commercial terms on repo card) | Train (`~15,090`), Test (`~2,700`); researchers carve Dev from Train | Human span-level character-offset labels (unsupported vs contradictory, `due_to_null`); reported **>91%** response-level multi-annotator reliability | **Highly Suitable (Core Faithfulness & Span Benchmark).** Directly tests claim-level verification without synthetic corruption. *Limitations:* follow-up work notes subtle false negatives; tied to 2023-era generator distributions (GPT-3.5/4, Llama-2, Mistral-7B) and tokenizer-alignment effort. |
| **HaluEval** | Li et al. (*EMNLP 2023*, Renmin Univ.) | Hallucination recognition & generation (`35,000` samples): **QA** (HotpotQA), **Dialogue**, **Summarization**, plus `5,000` **General User Queries** (Alpaca/ShareGPT) | **MIT License** | `30,000` task pairs (50/50 faithful vs hallucinated); `5,000` general queries (~18–19.5% natural hallucination) | Automated *"sampling-then-filtering"* via ChatGPT for `30k`; human-verified labels on the `5k` general split | **Partially Suitable (Auxiliary Binary Filter / Stress Check).** Good cheap screening, weak primary evidence. *Limitations:* synthetic GPT-3.5-generated adversarial artifacts, binary Yes/No oversimplification, prompt sensitivity, and potential leakage/saturation. |
| **RGB** | Chen et al. (*AAAI 2024*) | 4 RAG stress-testbeds: **Noise Robustness**, **Negative Rejection**, **Information Integration**, **Counterfactual Robustness** | **CC BY-NC-SA 4.0** (`chen700564/RGB`) | Bilingual (~`1,000` instances total split across **English** and Chinese subsets) | Constructed from fresh real-world news & web search results to reduce parametric leakage | **Highly Suitable (Abstention & Evidence Conflict Core).** Directly maps to TrustRAG's Negative Rejection and Counterfactual Robustness paths. *Limitations:* smaller English subset (~500), non-commercial license, relies on credulity-bias sensitivity. |
| **RAGBench** | Friel et al. (*2024*, Galileo AI) | Multi-domain RAG explainability (**TRACe**: Relevance, Adherence, Utilization, Completeness) across `~100,000` examples spanning 12 subsets in 5 industry domains | **CC BY 4.0** (`galileo-ai/ragbench`) | Official **Train**, **Validation**, and **Test** splits per component dataset | Sentence/attribute-level groundedness, utilization & completeness annotations across diverse domains | **Highly Suitable (End-to-End Pipeline & Dev/Test Calibration).** Large scale, permissive CC BY 4.0 license, clean Train/Val/Test split enables proper calibration of TrustRAG thresholds without test leakage. |
| **CRUD-RAG** | Lyu et al. (*2024*, USTC / IAAR Shanghai) | Database-style RAG ops: **Create** (continuation), **Read** (QA), **Update** (hallucination edit), **Delete** (summarization) (`36,000+` samples, `80,000+` news docs) | Non-Commercial Academic / Research (scraped news restrictions) | Test evaluation suites derived from crawled news DB | GPT-4 reverse-constructed + automated *RAGQuestEval* | **Unsuitable for Direct English Evaluation (Exclude from English Core).** Despite the English acronym, CRUD-RAG is **strictly a Chinese-language benchmark** based on Chinese news sites. Should NOT be translated cleanly as primary English proof. |
| **HotpotQA** | Yang et al. (*EMNLP 2018*) | Explainable multi-hop QA over Wikipedia (`Distractor` & `FullWiki` settings) with supporting-fact sentence supervision | **CC BY-SA 4.0** | Distractor: Train (`~90.4k`), Val (`~7.4k`); FullWiki: Train (`~90.4k`), Val (`~7.4k`), Test (`~7.4k`) | Crowd-authored multi-hop questions + sentence-level supporting fact indices | **Suitable (Multi-Hop Supporting-Fact Baseline).** Good for evaluating multi-chunk claim retrieval. *Limitations:* entity-overlap reasoning shortcuts and heavy Wikipedia parametric memorization by modern LLMs. |
| **Natural Questions (NQ)** | Kwiatkowski et al. (*TACL 2019*) | Open-domain QA from real anonymized Google Search queries over full Wikipedia articles (short + long answer + null) | **Apache 2.0** | Train (`~307,373`, 1-way), Dev (`7,830`, 5-way), Test (`7,842`, 5-way sequestered) | Multi-way human expert annotations on Dev/Test; explicit null-answer ground truth | **Suitable (Real Query & Retrieval Null Baseline).** Ideal for testing long-context retrieval + abstention when no short/long answer exists. *Limitations:* high query ambiguity and human disagreement on answer spans. |
| **TriviaQA** | Joshi et al. (*ACL 2017*) | Distantly supervised reading comprehension (`RC` & `Unfiltered` open-domain) over trivia + web/Wikipedia evidence | Code open-licensed (Apache 2.0); underlying scraped web docs retain third-party copyrights | `RC`: Train `~138.4k`, Val `~18.7k`, Test `~17.2k`; `Unfiltered`: Train `~87.6k`, Val `~11.3k`, Test `~10.8k` | Professionally authored trivia questions + search-engine retrieved distant evidence | **Low-to-Moderate Suitability.** Useful mainly as an open-domain retrieval sanity baseline. *Limitations:* noisy distant supervision and heavy named-entity trivia bias (weak fit for faithfulness/conflict verification). |
| **FEVER** | Thorne et al. (*NAACL 2018*) | Claim verification (*Supported*, *Refuted*, *NotEnoughInfo*) + sentence-level Wikipedia evidence extraction | **CC BY-SA 3.0** (Wikipedia Copyright Policy) | Train (`~311,431`), Dev (`~37.5k` labelled + `20k` unlabelled), Test (`~18.6k` paper_test + `20k` unlabelled) | Crowd-generated/mutated Wikipedia claims; **Fleiss' $\kappa = 0.6841$** | **Suitable (NLI Verifier Component Calibration Only).** Ideal for calibrating TrustRAG's NLI verifier in isolation. *Limitations:* synthetic claim-mutation linguistic artifacts and incomplete alternative-evidence annotation. |

### 1.2 Additional Relevant English Benchmarks Justified for TrustRAG

None of the core QA datasets above isolate **inline claim-to-segment citation alignment**, **document-version obsolescence**, or **simultaneous cross-document contradiction**—the exact failure modes uncovered in TrustRAG's manual & security audits:

1. **ALCE** (Gao et al., *EMNLP 2023*, **MIT License**; splits across ASQA, QAMPARI, ELI5): Directly measures **Citation Precision** and **Citation Recall** alongside fluency/correctness via entailment. Essential because TrustRAG failed citation alignment on **90.9% (`20/22`)** of `baseline_v1` outputs due to `[Segment 2]` prompt copying.
2. **WikiContradict** (Hou et al., *EMNLP/NeurIPS 2024*, **MIT License**; `253` human-curated Wikipedia conflict instances + `55`-instance human-eval subset with Cohen's $\kappa = 0.58\text{–}0.88$): Tests explicit and implicit factual contradictions across passages. Directly evaluates TrustRAG's `EVIDENCE_CONFLICT` detection & `/conflicts` reporting.
3. **TimeQA** (Chen et al., *NeurIPS 2021 Datasets & Benchmarks*; Train/Dev/Test across **Easy** & **Hard** temporal splits, **BSD-3-Clause-Clear / MIT** derivatives) & **FreshQA** (Vu et al., *ACL 2024*, ~`600` questions across *never/slow/fast/false-premise* categories, academic research release): Evaluate time-sensitive validity (`2025` vs `2026` specs) and false-premise correction—where TrustRAG struggled on `baseline_v1` `q011` and `q019`/`q020`.
4. **RAMDocs** (academic research release; `~500` ambiguous multi-doc queries with misinformation and noise): Models simultaneous ambiguity + misinformation + distractors matching enterprise corpus conflicts.

---

## 2. Research Gap & Testable Hypotheses

### 2.1 Observed Gap in Current RAG Systems & TrustRAG Implementation
Standard RAG systems retrieve top-$k$ chunks once and check faithfulness (if at all) only against those initial $k$ chunks. **Claim-targeted verification** promises two advantages:
1. Re-retrieving evidence *per atomic claim* can rescue relevant passages missed by the initial query bottleneck (`H1`: improves hallucination recall & lowers false abstention).
2. Cross-checking atomic claims against the wider corpus can surface newer or contradictory document versions (`H2`: improves wrong-version / conflict detection).

**Critical Engineering Finding Before Claiming Novelty:** Live testing on TrustRAG's existing implementation (`baseline_v1`, `n=27`, and controlled conflict scenarios) proved that **naive claim-targeted verification can *harm* accuracy and wrong-version handling unless temporally and structurally constrained**:
- In `q011` (*"default token lifetime in 2025"*), targeted claim retrieval **dropped the `"2025"` temporal constraint**, retrieved the 2026 document (`30 days`), saw a contradiction in its explanation, yet a 3B self-verifier still labeled `14 days` `SUPPORTED` while corrupting persisted `detail["evidence"]` rank order (`limits-2025.txt` pushed from Rank 1 to Index 3).
- Prompt few-shot `[Segment 2]` leakage caused **9.1% citation accuracy**, and `q010` withheld its own valid `"30 days"` answer (`FAILED 0.0`).
- Weak local verifiers (`<= 3B`) self-verified hallucinations (`Llama-3.2-1B`, `SmolLM2-1.7B`) and injected commands (`SYSTEM_COMPROMISED`, `HACKED_SUCCESS`) as `SUPPORTED (0.8–1.0 TRUSTED)`.

Therefore, TrustRAG must NOT claim unconditional superiority prior to remediation; instead, we formulate **falsifiable hypotheses** comparing **Remediated Claim-Targeted Verification** against strong published baselines.

### 2.2 Testable Hypotheses
- **H1 (Grounded Factuality vs Vanilla & Single-Pass NLI):** Fixing citation segment mapping and decoupling verification to a calibrated NLI verifier (`>= 3B` MLX or cross-encoder / NLI specialist) with claim-targeted retrieval achieves higher claim precision (lower unsupported-claim rate) on RAGTruth & RAGBench than single-pass full-context NLI without reducing answerable coverage (`Completed%`).
- **H2 (Wrong-Version & Conflict Detection):** Propagating temporal constraints during initial retrieval while executing *unfiltered* + *time-aware* secondary claim verification strictly increases conflict & obsolete-version detection F1 on TimeQA, WikiContradict, and FreshQA (`false-premise`) relative to Self-RAG and CRAG baselines—provided targeted chunks are stored separately from initial context so citation indices remain intact.
- **H3 (Selective Risk–Coverage & Latency Cost):** Claim-targeted verification improves selective reliability (AUARC / lower hallucination at matched coverage) at a measurable latency penalty (observed `~70–85%` of server runtime in Phase 3), which can be bounded via verification latency budgets and batched NLI without lowering grounding quality.

---

## 3. Defensible Experimental Design & Evaluation Protocol

### 3.1 Strong Baseline Systems (Implemented Under Identical Corpus, Index & Prompt Budgets)
All systems must share the exact same chunker, `BAAI/bge-small-en-v1.5` (384-d) + BM25 hybrid Qdrant index, and base generator models (`Llama-3.2-3B-Instruct-4bit`, `Qwen3-4B`, and a frontier cloud model) so retrieval/prompt confounds are eliminated:
1. **B1 — Standard Hybrid RAG (No Verification):** Single-pass hybrid retrieval (`k=3` and `k=8`) + CRAFT generation without claim decomposition/NLI.
2. **B2 — Hybrid + Cross-Encoder Reranker (`ms-marco-MiniLM-L-6-v2`):** Enables TrustRAG's currently disabled ONNX reranker (`top-20 -> top-3`) without claim-level NLI loop.
3. **B3 — Single-Pass Faithfulness Filter (`FActScore`-style / Full-Context NLI):** Decomposes claims (`Min et al., EMNLP 2023`) and verifies strictly against the initial `k=3` chunks *without* targeted re-retrieval or recovery loop.
4. **B4 — Self-RAG (`Asai et al., ICLR 2024`):** Critique-token adaptive retrieval/reflection baseline on identical generators where weights/prompts permit.
5. **B5 — CRAG (`Yan et al., 2024`):** Retrieval-evaluator correctness gating + corrective re-retrieval baseline without atomic claim-level NLI.
6. **T-Full — TrustRAG (Claim-Targeted Verification + Temporal Guard + Decoupled Verifier):** Full TrustRAG loop tested with & without remediation patches as an explicit *Before vs After* anchor.

### 3.2 Train / Validation / Test Separation & Leakage Prevention
- **Strict Freeze:** **0% tuning** on held-out Test splits (`RAGTruth Test`, `RAGBench Test`, `TimeQA Hard Test`, `WikiContradict`, `ALCE Test`, `RGB`).
- **Calibration Split (`Dev` Only):** Hyperparameters (`abstain_below`, RRF `top_k`, `max_context_chunks`, NLI batching, and prompt templates) may ONLY be tuned on `RAGBench Validation`, `FEVER labelled_dev`, and a stratified dev sample from `RAGTruth Train` (held out from training).
- **Contamination & Temporal Cutoff Controls:** Document exact model cutoff dates, avoid fine-tuning generators on overlapping Wikipedia test passages, and include post-cutoff / synthetic-enterprise versioned sets (`FreshQA`, `RGB`, plus a versioned enterprise spec corpus modeled after TrustRAG's `limits-2025/2026`) so parametric memory cannot inflate groundedness scores.

### 3.3 Independent Human-Verified Ground Truth (Breaking Evaluator Circularity)
- Never use the same LLM family as generator and sole evaluation judge.
- Use **benchmark-native human span/entailment ground truth** wherever available (`RAGTruth` spans, `WikiContradict` human subset, `ALCE` human-verified citations, `FEVER`).
- For open-ended/enterprise outputs where no automated gold label exists, conduct **blind dual human annotation** on a stratified sample (`n >= 200` queries across answerable, temporal, conflicting, and unanswerable strata), randomized and stripped of system identity, scoring atomic correctness, contradiction detection, and citation support. Report **Cohen's $\kappa$ / Fleiss' $\kappa$** (target $\ge 0.75$) and adjudicate disagreements via a third blind reviewer.

### 3.4 Metrics Suite

| Dimension | Exact Metrics |
|---|---|
| **Retrieval** | `Recall@k`, `Precision@k`, `HitRate@k`, `MRR`, `nDCG@k` at both `k=3` (context budget) and `k=8`/`10`; `SnippetRecall` (character/substring evidence coverage). |
| **Factuality & Hallucination** | **RAGTruth** Span F1 & Case-level Hallucination Rate; **FActScore** Atomic Claim Precision; **TRACe** Adherence & Completeness; Unsupported (`NEUTRAL`) Rate & Contradicted Rate (measured over *both* final outputs and pre-withheld drafts). |
| **Citations** | **ALCE** Citation Precision & Citation Recall (whether cited segment actually entails the sentence); exact Document-ID & Version-Match Rate. |
| **Version / Conflict Handling** | Superseded-Document Rejection Accuracy (`2026` wins when current asked; `2025` wins when historical asked); Conflict-Detection Precision/Recall/F1 (`EVIDENCE_CONFLICT` vs false alarm). |
| **Abstention & Selective Risk** | Unanswerable Abstention TPR; Answerable False-Abstention FPR; **Coverage vs Risk Curve** (Accuracy at $c\%$ non-abstained coverage & **AUARC** — Area Under Accuracy-Rejection Curve). |
| **Latency & Cost** | `p50 / p95 / p99` separated into API Accept (`ms`), Server Processing (`ms`), Client Completion (`ms`), Phase breakdown (`retrieval_ms`, `generation_ms`, `verification_ms`, `recovery_ms`), LLM calls/query, actual prompt+completion tokens/query, and `queries/min` throughput under concurrency. |

### 3.5 Ablations & Statistical Significance
Run single-factor ablations on the fixed Dev/Test harness:
1. `w/o Claim Decomposition` (passage-level NLI vs atomic claims)
2. `w/o Claim-Targeted Retrieval` (isolate whether secondary claim search actually beats initial `k=8` or cross-encoder reranking!)
3. `Temporal Filter in Targeted Retrieval: Off vs Propagated` (directly quantifies `q011` regression vs fix)
4. `Reranker: Off vs ONNX MiniLM-L-6-v2` (evaluates accuracy + latency trade-off)
5. `Verifier Coupling: Same 3B Model vs Stronger Separate Verifier`
6. `Recovery Loop: 0 vs 1 vs 2 Attempts`

**Statistical Rigor:**
- **Paired Binary Outcomes** (Exact Correctness, Conflict Flagging, Abstention): **McNemar's test** (exact binomial when discordant cells $< 25$).
- **Continuous / Ratio Metrics** (MRR, nDCG, FActScore, Citation F1, AUARC): **Paired Bootstrap Resampling (`B = 10,000`)** reporting 95% confidence intervals and paired two-sided $p$-values.
- **Multiple Comparisons:** Apply **Holm–Bonferroni correction** across baselines/ablations per metric family ($\alpha = 0.05$).

### 3.6 Reproducibility & Explicit Limitations
- Publish pinned commits, exact container/runtime versions (`models.yaml` digest, Qdrant collection schema, `BGE` + `MiniLM` ONNX hashes), greedy decoding (`temperature = 0.0`, fixed seed where supported), unmodified benchmark scripts, and full raw prediction/trace JSONLs (`docs/research-readiness/`).
- Document key limitations honestly in the paper: small-scale local quantization noise (`4-bit <=3B` models failing JSON/NLI formatting or echoing system/attack directives), single-GPU serialization latency (`~70–85%` in verification), English-only retrieval embeddings (`bge-small-en-v1.5`), and the inability of static benchmarks (even `RAGTruth` / `TimeQA`) to capture live multi-user enterprise drift without continuous human re-adjudication (`FreshQA` pattern).
