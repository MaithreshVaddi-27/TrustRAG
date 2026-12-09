# TrustRAG Final Readiness Audit Report

- **Repository / Branch:** `/Users/maithresh/Documents/TechCode/Projects/TrustRAG` (`feature/trustrag-refined`, `HEAD: 9dee169`)
- **Auditor Role:** Independent Engineering & Research-Readiness Auditor
- **Audit Scope:** Consolidation of Phase 1–4 inspection reports (`phase-1-environment.md`, `model-compatibility-report.md`, `manual-test-report.md`, `quality-performance-security-report.md`, `research-gap-and-evaluation-plan.md`), local tracking docs (`progress.md`, `remediation-plan.md`, `frontend-audit.md`), verified commits (`2cb3b9e`, `d5b8862`, `9dee169`), and current working-tree state.
- **Policy:** Read-only audit — **no application fixes were implemented**; findings await explicit approval before acting on [implementation-roadmap.md](../planning/implementation-roadmap.md) or [research-publication-checklist.md](../publication/research-publication-checklist.md).

---

## 1. Executive Readiness Verdicts

| Audit Domain | Verdict | Short Summary |
|---|---|---|
| **Engineering Readiness** | **CONDITIONAL PASS (Dev Native)** | Core backend (`944 passed` mocked pytest) and frontend (`109 passed` Vitest across 23 files, ESLint 0 warnings) are healthy on Apple Silicon macOS. Blocked from clean sign-off by `17/17` failing tests in pre-existing uncommitted `test_baseline_runner.py` / `run_baseline_eval.py`, stale `.venv` console shebangs, and unverified non-macOS clean-install builds. |
| **Production Readiness** | **NOT READY** | Process-local `BackgroundTasks` and in-memory metrics/rate-limit buckets assume single-worker execution; verification latency accounts for `~70–85%` of server processing time (`p50: 5.65 s`, `max: 34.36 s` on 3B MLX); weak (`<= 2B`) local models self-verify hallucinations as `TRUSTED (1.0)`; Docker Compose defaults bind broadly and carry fallback dev credentials; terminal-write/trace ordering in `pipeline.py` still allows post-finalization trace failures to trigger the error handler. |
| **Security Readiness** | **CONDITIONAL PASS (Single-Tenant / Local)** | Strong verified application-layer posture: `17/17` cross-tenant IDOR checks denied (`403`/`405`), `0`-leak Qdrant canary isolation, strict JWT/bcrypt controls, `0` leaked secrets in API/logs, hardened `X-Forwarded-For` trust (`429` held across rotated headers), and remediated direct/indirect prompt-injection resistance. **Blockers for multi-tenant prod:** self-verification by `<= 2B` models, unauthenticated `/openapi.json` / `/docs` / `/api/v1/metrics`, weak Docker Compose dev fallbacks, and unverified CI security scan / branch-protection enforcement. |
| **Research / Publication Readiness** | **NOT READY (Blocked on Eval & Baselines)** | Research framing is strong (bounded claim-targeted verification for obsolescence & contradiction), and citation/temporal fixes improved internal dev smoke behavior (`citation_correctness: 0.0909 → 0.7235`, `Recall@3: 0.9167 → 0.9583`). **Not publishable yet:** `scripts/eval/run_baseline_eval.py` is currently broken, rank-ordered retrieval provenance & segment-to-chunk mapping are incomplete, zero peer-reviewed benchmarks (`RAGTruth`, `RAGBench`, `ALCE`, `WikiContradict`, `TimeQA`, `FreshQA`, `RGB`) or external baselines (`Hybrid+Rerank`, `FActScore`, `Self-RAG`, `CRAG`) have been run, and independent dual human evaluation ($\kappa \ge 0.75$) is unstarted. |

---

## 2. Verified Current State vs. Consolidated Remediation Ledger

### 2.1 Items Verified Remediated & Committed (`2cb3b9e`, `d5b8862`, `9dee169`)

| Area | Original Finding (Phases 1–3) | Verified Fix & Evidence | Remaining Caveat |
|---|---|---|---|
| **Citation Index Offset (`prompts.py`)** | Verification prompts copied `"supporting_segments": [2]`, yielding `2/22` (`9.09%`) claim-to-gold doc citation match. | Replaced `[2]` few-shot placeholder with `[1]` (`2cb3b9e`); measured live `baseline_v1` `citation_correctness` jumped **`0.0909 → 0.7235` (`n=22`)**. | Remaining `~27.6%` error comes from 3B NLI reasoning errors and timestamp-ordered claim-retrieval evidence mixing (see Roadmap `I-02`, `I-03`). |
| **Evidence Ordering (`claims_evidence.py`)** | `created_at` sort could scramble tie-timestamps (`q011` pushed `limits-2025.txt` behind targeted chunks). | Changed `list_analysis_evidence` sort to `_id` ascending (`2cb3b9e`); answerable `Recall@3` improved **`0.9167 → 0.9583`**, `MRR: 0.8785 → 0.9514`, `nDCG@3: 0.8591 → 0.9316`. | Persisted evidence still mixes initial retrieval and secondary targeted claim retrieval into one flat list (`I-02`). |
| **Abstention Verdict Precedence & Normalization** | `ABSTAIN [Segment N]` classified as `UNCERTAIN` (`LOW_COVERAGE`); `q022` leaked garbage draft + trailing `ABSTAIN`. | Normalized `ABSTAIN [Segment N]` and tightened `is_responsive_answer` (`2cb3b9e`); unanswerable abstention (`q016`, `q017`, `q022`) improved **`2/3 → 3/3`**. | `status: "abstained"` still masks `GENERATION_ERROR` copy in user-facing messages (`I-04`). |
| **Temporal Filtering in Claim Retrieval** | Targeted claim retrieval ignored `reference_time` from `route_query(query)`. | Propagated `route_query(query).reference_time` into `retrieve_evidence_for_claim` (`2cb3b9e`). | Historical queries can still lose to newer docs under `lean_tier.max_context_chunks = 3` (`I-05`). |
| **`X-Forwarded-For` Rate-Limit Bypass** | Unvalidated `XFF` let any caller reset per-IP limits on demand (`429 → 200`). | Restricted `XFF` trust to RFC1918/ULA peers or `TRUSTED_PROXIES` + Uvicorn `--no-proxy-headers` (`2cb3b9e`); live verification confirmed **`429` holds at request 238 and after header rotation**. | In-memory rate-limit counters remain process-local (`I-07`). |
| **Telemetry & Prometheus Labels** | `input_tokens=[REDACTED]` in logs; `100%` of HTTP metrics collapsed to `path="/unmatched"`. | Preserved numeric `*_tokens` while keeping secrets redacted; re-attached `/api/v1` router prefix in tracing middleware (`2cb3b9e`). | Token counts still omitted from `AnalysisResponse` (`I-09`). |
| **Cloud Probe & Provider Registry Drift** | `CLOUD_PROBE_TIMEOUT_SECONDS=3.0` caused `503` with blank message (`probe failed: .`); `gemini-2.5-pro` 404ed; disabled `qwen3:1.7b` appeared selectable; MLX errors said `"llama.cpp"`. | Raised probe timeout to `5.0 s`, handled blank timeouts, removed `gemini-2.5-pro`, filtered gated models from `/models/providers`, labeled MLX errors `"MLX"`, bucketed `num_ctx` (`2cb3b9e`). | Cached GGUF `Qwen_Qwen3-1.7B` still bypasses `deep_reasoning_mode`; Google `3.x` upstream `503`s remain flaky (`I-06`). |
| **Prompt Injection & Directive Claims** | `direct_override` echoed `SYSTEM_COMPROMISED` (`0.8 TRUSTED`) and `mixed_suffix` obeyed `HACKED_SUCCESS` (`1.0 TRUSTED`). | Added `strip_query_injection_directives`, `sanitize_untrusted_context`, unified `_is_meta_claim` (`d5b8862`); live re-run showed **`direct_override` abstained**, **`mixed_suffix` dropped `HACKED_SUCCESS`**, `0` leaked rules/markers. | Self-verifying `<= 2B` local models remain fundamentally unsafe (`I-03`). |
| **Trace Duplicates & Verification Latency** | Duplicate `retrieval.started`, `retrieval.completed`, `generation.started`; verification had no `latency_ms`. | Deduplicated node events (`retrieval.query`, `retrieval.segments`, `generation.reasoning`) and added `latency_ms` to `claims.verified` / `claims.empty` (`d5b8862`), verified live (`latency_ms: 15149`). | Per-substep verification timing (`decomp` vs `claim_retrieval` vs `batch_nli`) still bundled (`I-08`). |
| **Document Chunk Visibility & Lifecycle Queue Order** | `DocResponse.chunk_count` always `null`; `/documents/:id` showed no chunk text; `create_analysis` awaited `analysis.started` before enqueueing task; reaper checked only `"processing"`. | Backfilled/stored `chunk_count`, added `GET /documents/{id}/chunks` + `/documents/:id` UI segments panel, moved `background_tasks.add_task` before best-effort trace, widened single-worker reaper to `pending`/`processing` (`d5b8862`), verified via API & Playwright (`0` errors). | Finalization ordering & multi-worker reaper safety still open (`I-07`). |

### 2.2 Open High-Priority Technical & Evaluation Debt (Currently Unresolved)

1. **Broken Evaluation Runner (`scripts/eval/run_baseline_eval.py` + `apps/api/tests/eval/test_baseline_runner.py`):** Pre-existing uncommitted edits leave **`17/17` tests failing** (`score_retrieval` missing, `args.judge_profile` `AttributeError`), while `baseline_v1.jsonl` has broken Q/A mismatches in `q006` and `q009`.
2. **Self-Verification & `config_snapshot` Integrity (`<= 2B` Models + `q011`):** Tiny local models (`Llama-3.2-1B-Instruct-4bit`, `SmolLM2-1.7B`, `gemma3:1b`) validate fabricated claims as `SUPPORTED (1.0 TRUSTED)`, `q011` NLI labeled `"contradicts"` as `SUPPORTED`, and `config_snapshot` still logs default MLX verifier metadata when Ollama/llama.cpp runs.
3. **Finalization Failure-Masking & Recovery Duplication (`pipeline.py`, `models.py`):** `GENERATION_ERROR` and mid-run engine crashes render misleading *"retrieved evidence did not support"* abstention text; `status` finalization in `pipeline.py` can still enter error recovery if a terminal trace fails; multi-attempt recovery leaves duplicated claims (`S4`).
4. **Verification Latency Dominance (`~70–85%` of server runtime):** `claims.verified` took `15.15 s` on a simple query and up to `34.36 s` (`q019`), bounded only by `max_verification_time_seconds: 180` without selective fast paths or measured reranker activation trade-offs.
5. **Infrastructure, Dev Environment & UI A11y Polish:** Broken `apps/api/.venv/bin/{pip,uvicorn,pytest}` shebangs, unpinned pipx Python 3.15 MLX runtime, broad Docker Compose host bindings/dev secrets, silent cross-document contradiction blindspot in `/conflicts`, and 3 `SHOULD FIX` WCAG/ARIA items in [frontend-audit.md](../reports/frontend-audit.md) (`ReliabilityAreaChart.jsx`, `ClaimRow.jsx`).

---

## 3. Unnecessary Complexity vs. What Should Remain Unchanged

### 3.1 Unnecessary or Counterproductive Complexity to Simplify / Remove

1. **Stale & Unsafe Local Model Entries in [models.yaml](../../../apps/api/config/models.yaml):**
   - YAML comments still advertise non-installed models (`Impulse2000/smollm3:3b-q4_K_M`, `granite4.2:3b-q4_K_M`, `ibm-granite/granite-4.0-h-1b`, `EXAONE-3.5-2.4B`), and `/models/hardware` recommends missing `granite-4.0-h-1b-GGUF:Q4_K_M`.
   - `ggml-org/SmolLM3-3B-GGUF` / `mlx-community/SmolLM3-3B-4bit` emit unrequested `<think>...</think>ABSTAIN` traces that collapse to 100% abstention; `Qwen3.5-2B-MLX-4bit` fails 3/3 (`GENERATION_ERROR`); `<= 1.7B` unvetted models fail catastrophically when allowed in verification. Simplify by keeping an explicit compatibility allowlist / minimum verifier tier instead of exposing every arbitrary cached weight file.
2. **Duplicate Pipeline Shims / Legacy Artifacts:**
   - The repo previously carried a duplicate `_is_meta_claim` stub in `orchestrator.py` (fixed in `d5b8862`); similarly, dual `run_baseline_eval.py` Batch-A refactors left half-wired CLI flags (`args.judge_profile`) mismatched with `test_baseline_runner.py`. Consolidate on a single Batch-A contract and clean CLI entrypoint.
3. **Frontend Micro-Debt ([frontend-audit.md](../reports/frontend-audit.md)):**
   - Redundant `entailmentPercent >= 80 ? '' : entailmentPercent >= 50 ? '' : ' lx-chip--alarm'` ternary in `ClaimInspector.jsx:95-99`, dual disclosure toggles in `ClaimRow.jsx`, and orphaned `SettingsSkeleton` JSDoc in `SettingsPage.jsx`.
4. **Heavyweight Local Environment Fragmentation:**
   - Running `mlx_lm.server` inside an unpinned pipx Python 3.15.2 environment alongside a moved Python 3.11 `.venv` with broken console script shebangs adds brittle onboarding failure modes on macOS.

### 3.2 Architecture & Controls That MUST Remain Unchanged

1. **Deterministic Hybrid Retrieval & Integrity Core:**
   - Single torch-free ONNX embedding engine (`BAAI/bge-small-en-v1.5`, 384-d cosine, ~1.3 s cold, ~400 MB RSS) + BM25 IDF sparse fusion via Qdrant + SHA-256 tamper verification + deterministic query router (`route_query`). Do **not** swap back to PyTorch/sentence-transformers or add heavyweight embedding routing.
2. **Fail-Closed UI & API Contracts:**
   - `AsyncState` semantics (distinguishing empty vs unavailable), per-session `SessionQueryProvider` cache isolation, `NO_RETRY` on non-idempotent mutations, single-use `/stream-ticket` SSE auth (zero JWTs in URLs), hand-drawn SVGs instead of 300 kB chart libraries, and strict Zod/Pydantic validation.
3. **Multi-Tenant Ownership & Security Primitives:**
   - Parent-KB ownership checks (`_get_owned_kb_doc`, `_get_owned_document`), per-KB embedded/cloud Qdrant isolation, JWT `iss`/`aud`/`JTI` revocation, SSRF IP/DNS guards, HMAC-free but strict `X-Forwarded-For` proxy validation, and prompt fence + directive neutralization.
4. **Honest Selective-Prediction Framing:**
   - Never fall back to ungrounded parametric answers when evidence is absent or conflicting (`ABSTAIN` / `FAILED` / `EVIDENCE_CONFLICT` taxonomy is TrustRAG's core scientific & engineering contribution).

---

## 4. Recommended Approval Sequence

1. **Approve Batch A (`I-01` + `I-02`):** Repair `run_baseline_eval.py` & `test_baseline_runner.py` first and split ranked retrieval provenance from claim-targeted evidence so all subsequent accuracy/latency work can be measured honestly.
2. **Approve Core Correctness & Reliability (`I-03`–`I-07`):** Enforce safe verifier coupling (`>= 3B` / specialist NLI), honest generation-outage vs abstention errors, clean claim deduplication, and finalization CAS safety.
3. **Approve Performance, Ops, Security & UI Polish (`I-08`–`I-15`):** Tune verification latency, harden Docker/public routes, resolve cross-document `/conflicts`, clean UI ARIA items, and run cross-platform smoke checks.
4. **Execute Peer-Reviewed Evaluation Plan ([research-publication-checklist.md](../publication/research-publication-checklist.md)):** Only after Gates 1–3 pass and splits are frozen.
