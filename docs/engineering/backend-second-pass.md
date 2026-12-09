# TrustRAG — Backend Second-Pass Engineering Report

- **Branch inspected:** `feature/trustrag-refined` (base commit `49c0731` — *refactor(api): deep clean, harden type ceiling, and document engineering audits*; note: the branch name in the repo is `feature/trustrag-refined`, not `TrustRAG-refined`)
- **Backend scope:** `apps/api/` (note: codebase lives under `apps/api/`, not `app/api/`), backend services, RAG pipelines, agent graph, persistence, MCP server, and `apps/api/pyproject.toml`
- **Frontend:** Untouched (`apps/web/` has zero modifications)
- **Constraint check:** Preserved public API contracts, existing LangGraph/verification architecture, and ONNX-first lightweight embeddings (`BAAI/bge-small-en-v1.5`, 384d).

---

## 1. Executive Summary

An independent second-pass audit of the TrustRAG backend on commit `49c0731` uncovered **two functional/architectural regressions**, **six baseline test failures offline**, **several material inaccuracies in prior `docs/engineering/*` reports**, **multiple security hardening gaps** (rate-limit bucket explosion via rotating path IDs, missing MCP JWT revocation and KB scope enforcement, NLI/decomposition XML fence breakout, unrestricted payload lengths on internal verification endpoints, HTTP redirect following on the shared LLM `httpx.AsyncClient`, naive vs aware datetime comparison in account lockout), and **a sequential I/O bottleneck** during `NEUTRAL`-claim evidence retrieval.

All verified bugs and targeted security/performance improvements were implemented with regression tests, zero frontend modifications, `ruff` passing cleanly, `mypy` at `0` errors across `122` source files, and **`880 passed`** (`81.26%` coverage vs `78%` threshold).

---

## 2. Independent Verification & Corrections to Previous Reports

The prompt referenced `docs/engineering/final-project-audit.md`, `SECURITY_REPORT.md`, and `PRODUCTION_READINESS.md`. None of those filenames exist in `docs/engineering/`. The actual engineering reports present on `feature/trustrag-refined` are:
- `docs/engineering/project-audit.md`
- `docs/engineering/security-audit.md`
- `docs/engineering/performance-report.md`
- `docs/engineering/cleanup-report.md`
- `docs/engineering/validation-report.md`

Cross-checking those reports against source code and baseline execution on commit `49c0731` revealed the following inaccuracies:

| Report | Claimed in Report | Observed Reality on `49c0731` |
| --- | --- | --- |
| `VALIDATION_REPORT.md`, `PROJECT_AUDIT.md`, `CLEANUP_REPORT.md` | `870/870` tests passed (`80.68%` coverage) | Offline baseline (`cd apps/api && .venv/bin/python -m pytest -q --tb=short`) actually **failed 6 tests** (`6 failed, 864 passed`, `80.53%` coverage). `tiktoken.get_encoding("cl100k_base")` in `app/rag/generation/dynamic_ctx.py` attempted an uncached HTTPS fetch to `openaipublic.blob.core.windows.net`, breaking generation, agent flow, and context-window tests in offline/air-gapped environments. |
| `PROJECT_AUDIT.md` | References `app/core/config.py` and `fastembed` | Neither exists in the codebase: settings live in `app/config/settings.py` (and `app/config/model_config.py`), and embeddings use `onnxruntime` + `transformers.AutoTokenizer`, not `fastembed`. |
| `PERFORMANCE_REPORT.md` (§2.1) | Claims a "two-tier LRU + disk-backed embedding cache" | `app/rag/embedding/cache.py` implements **only an in-memory `OrderedDict` LRU** and explicitly states in its module docstring that no persistent SQLite/disk tier exists. (`app/llm/model_registry.py`'s `get_embedding_model()` docstring also previously said *"wrapped with persistent disk cache"*; corrected in this pass.) |
| `PERFORMANCE_REPORT.md` (§2.4) | Claims `tenant_id` / `knowledge_base_id` Qdrant payload pre-filtering | `app/persistence/qdrant/__init__.py` isolates data using per-KB collections (`kb_{kb_id}`) queried via unfiltered `query_points`, rather than shared collections with `tenant_id` payload filters. |
| `PERFORMANCE_REPORT.md` (§2.2) | Claims centralized HTTP connection pooling across providers | `app/llm/providers/base.py` provides `_shared_http_client`, while `probe_local_llm_server` (`app/llm/providers/health.py`) and `probe_cloud_llm` (`app/llm/providers/cloud_probe.py`) still instantiate per-call `httpx.AsyncClient` objects. |
| `SECURITY_AUDIT.md` | References `app/api/v1/dependencies.py` and `find_one({"_id": ObjectId(analysis_id), "user_id": user_id})` | Actual path is `app/api/deps.py`, and ownership checks query by `_id` first and raise `403` on mismatch rather than filtering by `{_id, user_id}` (`404`). |
| `SECURITY_AUDIT.md` | Claims complete security hardening across all endpoints/MCP | Missed: (1) unrevoked JWT check & missing `bound_kb_id` check in `app/mcp/server.py`, (2) unbounded path-bucket keys in `GlobalRateLimitMiddleware`, (3) unneutralized XML tags in NLI/decomposition prompts, (4) unbounded `claims` string items in MCP/`internal.py`, (5) `follow_redirects=True` default on shared LLM `httpx.AsyncClient`, and (6) naive `window_expires` bug in `auth_service.py`. |

---

## 3. Verified Findings & Implemented Changes

### 3.1 Functional & Architectural Regressions Fixed

1. **Offline-Safe & Provider-Aware `dynamic_ctx` (`apps/api/app/rag/generation/dynamic_ctx.py`)**
   - **Root cause:** Prior refactoring removed encoder caching, provider normalization, and provider clamping, and called `tiktoken.get_encoding(...)` unconditionally, causing 6 baseline test failures (`test_execute_agentic_rag_flow_produces_a_grounded_verdict`, `test_generation_strips_hallucinated_segment_refs`, `test_generation_keeps_valid_citations_untouched`, `test_generation_successful_call`, `test_cloud_aliases_are_not_clamped_to_the_local_window`, `test_local_aliases_also_resolve`) whenever `openaipublic.blob.core.windows.net` is unreachable.
   - **Fix:** Added thread-safe `_ENCODER_CACHE` + `_TIKTOKEN_OFFLINE` guard with deterministic ~4-char fallback in `encode_tokens`, and restored provider-aware `calculate_dynamic_num_ctx` (`normalize_provider`, `"google_genai" -> "gemini"`, clamping local providers to `cfg.num_ctx_for(model, norm)` while preserving cloud `gemini` headroom up to `1_000_000`).

2. **Agent Retrieval Graph Regressions (`apps/api/app/rag/agent/graph/nodes/retrieval.py`, `apps/api/app/rag/agent/graph/__init__.py`)**
   - **Root cause:** `retrieval.py` had dropped live MCP web-search grounding (`web_search_enabled`), dropped `gen_cap = max_context_chunks` capping, misaligned `state["chunks"]` vs `state["evidence_ids"]` indices whenever `CORRUPTED`/`EXTERNAL_UNAUDITED` chunks were present, and compared potentially naive `_healed_at` datetimes against UTC-aware `datetime.now(UTC)`.
   - **Fix:** Restored `if state.get("web_search_enabled")` grounding via `_graph_mod.execute_mcp_tool("tavily_search", ...)` + `sanitize_url` + `EXTERNAL_UNAUDITED` tagging (re-exporting `execute_mcp_tool` and `sanitize_url` in `graph/__init__.py`), aligned `evidence_ids` with filtered verified chunks, restored `gen_cap` capping, normalized `_healed_at` to UTC, and added a per-KB `_SELF_HEAL_LOCKS` (`WeakValueDictionary[str, asyncio.Lock]`) critical section so concurrent empty-Qdrant queries serialize self-heal instead of duplicating embedding/upsert work and retrieve newly healed points cleanly.
3. **Snapshot Rollback OCR Image Cleanup (`apps/api/app/services/kb_service.py`)**
   - Added `page_images_mod.delete_kb_page_images(kb_id_str)` after deleting the live KB record in `rollback_kb_to_snapshot` (matching `delete_kb`), preventing orphaned OCR page images on disk.

### 3.2 Security Hardening Implemented

1. **Rate-Limit Bucket Normalization (`apps/api/app/api/rate_limiting.py`)**
   - Added `_OBJECTID_SEGMENT_RE`, `_INT_SEGMENT_RE`, and `_normalize_rate_limit_path()` in `GlobalRateLimitMiddleware.dispatch` so rotating 24-hex ObjectId or integer path parameters share a single client+route bucket instead of bypassing the `240/min` limit and growing `_hits` unboundedly.
2. **MCP Server Auth, Tenant Binding & Input Bounds (`apps/api/app/mcp/server.py`)**
   - Added `_check_service_token_not_revoked()` consulting `Collections.REVOKED_TOKENS` via `jti_key(payload)` when `mongodb_mod._database is not None`.
   - Enforced `bound_kb_id` filtering in `trustrag_list_kbs`.
   - Bounded `claims` elements to `[:2000]` in `trustrag_verify_claim`.
3. **Internal Verification Input Bounding (`apps/api/app/api/v1/internal.py`)**
   - Bounded `claims` in `internal_verify_claims` to `[str(c)[:2000] for c in claims[:20]]`.
4. **Verifier XML Prompt-Fence Sanitization (`apps/api/app/rag/verification/pipeline/nli.py`, `decomposition.py`, `prompts.py`)**
   - Applied `neutralize_prompt_fences()` to `claim`, `claims_list_str`, and `answer` across single NLI, batch NLI, fused decompose+verify, and claim decomposition paths.
   - Fixed the unclosed trailing `<craft>` closing tag typo in `NLI_PROMPT_TEMPLATE_SMALL` -> `</craft>`.
5. **SSRF Redirect Hardening (`apps/api/app/llm/providers/base.py`)**
   - Set `follow_redirects=False` on `_shared_http_client` so compromised/malicious provider endpoints cannot redirect backend requests into internal metadata/LAN targets.
6. **Account Lockout Hardening & Snapshot Query Bounds (`apps/api/app/services/auth_service.py`, `apps/api/app/api/v1/knowledge_bases.py`)**
   - Normalized naive `window_expires` to `UTC` before `< now_dt` comparisons in `_is_locked_out` (`auth_service.py`) and added an account-wide aggregate counter (`f"{email}|*"`, threshold `3 * login_max_attempts`) checked across IPs to defend against distributed credential stuffing while clearing all buckets on successful login.
   - Added `Query("1.0", min_length=1, max_length=32)` validation to `version` in `create_snapshot_endpoint` (`knowledge_bases.py`).

### 3.3 Performance Improvements Implemented

1. **Parallel Targeted Claim Retrieval (`apps/api/app/rag/verification/pipeline/orchestrator.py`)**
   - Replaced sequential `await retrieve_evidence_for_claim(...)` calls across `NEUTRAL` claims in `execute_claim_verification` with concurrent `asyncio.gather(*(_fetch_claim_chunks(pos) for pos in target_positions))` bounded by `caps["max_claim_retrievals"]`.
2. **Thread-Safe Tiktoken Encoder Cache (`apps/api/app/rag/generation/dynamic_ctx.py`)**
   - Cached encoding lookups in `_ENCODER_CACHE` alongside the offline fast path, turning repeated `calculate_dynamic_num_ctx` calls into sub-10us operations.

---

## 4. Unused Dependencies & Code Hygiene (Reported, Not Removed)

AST/import scanning across `apps/api/app/` confirmed five packages declared in `apps/api/pyproject.toml` `[project].dependencies` that are **never imported** in `apps/api/app/`:
- `langchain`
- `langchain-community`
- `langchain-qdrant`
- `mcp`
- `python-dateutil`

*(Note: `langchain-core` IS actively used, e.g., `langchain_core.embeddings.Embeddings`. The five unused dependencies were intentionally left in `pyproject.toml` / `uv.lock` during this offline pass because `apps/api/Dockerfile` runs `uv sync --locked` and regenerating `uv.lock` cleanly requires PyPI network access.)*

Updated `get_embedding_model()` docstring in `apps/api/app/llm/model_registry.py` from *"wrapped with persistent disk cache"* to *"wrapped with an in-memory LRU cache."* to match `ONNXBGEEmbeddingsWrapper`.

---

## 5. Benchmarks (Before vs. After)

Measured in `apps/api/` using `.venv/bin/python` with `.env.test` loaded on macOS (`darwin`, Python `3.11.15`):

| Benchmark | Baseline (`49c0731`) | Post-Edit | Notes / Delta |
| --- | --- | --- | --- |
| `get_settings()` x5000 | `200.03 ms` (`40.01 us/call`) | `206.92 ms` (`41.38 us/call`) | Unchanged hot path |
| `calculate_dynamic_num_ctx` cold (offline) | **Failed (`ConnectionError`)** | **`14.51 ms`** (`val=1251`, `offline=True`) | Eliminates offline crash (`_TIKTOKEN_OFFLINE` fallback) |
| `calculate_dynamic_num_ctx` x1000 | N/A (failed offline) | **`9.46 ms`** (`0.0095 ms/call`) | Cached offline fallback |
| `generate_sparse_vector` x1000 (`is_query=True`) | `53.48 ms` (`0.0535 ms/call`) | `30.15 ms` (`0.0302 ms/call`) | Both runs <0.06 ms/query |
| ONNX `bge-small-en-v1.5.onnx` load + cold query | `1260.79 ms` load / `25.16 ms` query | `1190.27 ms` load / `17.13 ms` query | ONNX Runtime CPU |
| ONNX LRU cache hit x1000 | `0.40 ms` (`0.0004 ms/hit`) | `0.45 ms` (`0.0005 ms/hit`) | In-memory `OrderedDict` LRU |
| ONNX 16-document batch | `34.72 ms` | `39.89 ms` | ONNX micro-batch inference |
| `_normalize_rate_limit_path` x10000 | N/A (new) | `4.98 ms` (`0.50 us/call`) | Negligible middleware overhead |
| `execute_claim_verification` (`4` `NEUTRAL` claims, `50 ms` simulated retrieval I/O each) | `~200 ms` (sequential) | **`52.87 ms`** | **`~3.8x` faster** via `asyncio.gather` |

---

## 6. Verification Results (Post-Final-Edit)

All checks below ran cleanly after the final code/test edit inside `apps/api/`:

1. **Lint (`ruff`):**
   - Command: `.venv/bin/ruff check .`
   - Result: `All checks passed!` (`0` errors)
2. **Typecheck Ratchet (`mypy`):**
   - Command: `../../scripts/checks/typecheck_ratchet.sh`
   - Result: `Success: no issues found in 122 source files` / `mypy errors: 0 (ceiling 0)` / `PASS: no new type errors.`
3. **Full Test Suite & Coverage (`pytest`):**
   - Command: `.venv/bin/python -m pytest -q --tb=short`
   - Result: **`880 passed, 10 warnings in 18.21s`** (up from baseline `6 failed, 864 passed`; includes 10 new regression tests across `tests/test_rate_limiting.py`, `tests/test_search_mcp.py`, `tests/test_redteam.py`, `tests/test_wave2_cloud_resilience.py`, `tests/test_agent.py`, `tests/test_lifecycle.py`, and `tests/test_auth.py`)
   - Coverage: **`81.26%`** (`8846` statements, `1658` missed; exceeds `78%` threshold).

---

## 7. Unresolved Risks & Operational Constraints

The following risks remain by design or require larger infrastructural decisions beyond a surgical backend pass:

1. **Client IP Rate-Limit Spoofing & Auth Limiter Inconsistency (`app/api/rate_limiting.py`, `app/api/v1/auth.py`):**
   - `client_key` trusts the leftmost `X-Forwarded-For` address (explicitly pinned by `test_the_client_key_prefers_the_forwarded_address`), so global rate limiting is spoofable unless a trusted reverse proxy strips/overwrites `X-Forwarded-For`. Meanwhile, `_auth_limiter` in `auth.py` uses `get_remote_address`, yielding inconsistent client keying behind proxies.
2. **Single-Worker Process-Local State (`FixedWindowLimiter`, `_SELF_HEAL_LOCKS`, SSE `_analysis_subscribers`, discovery caches):**
   - Rate-limit counters, `_SELF_HEAL_LOCKS`, SSE pub/sub queues (`app/services/sse.py`), and LLM discovery caches are process-local. Multi-worker deployments (`--workers > 1`) would bypass per-process serialization/rate limits and hit `409` on cross-worker SSE tickets (`apps/api/Dockerfile` currently enforces `--workers 1`).
3. **Non-Atomic Lockout Counter Increment Under Concurrency (`app/services/auth_service.py`):**
   - `_bump_failure_counter` performs `find_one` followed by `update_one` (preserved because `tests/test_auth.py` mocks those two methods without `find_one_and_update`), leaving concurrent login failures slightly non-atomic for window escalation.
4. **Background Ingestion Memory Under Queueing (`app/services/pipeline.py`):**
   - `_ingest_content` retains parsed chunks/PNGs in `BackgroundTasks` RAM while waiting on `Semaphore(1)`.
5. **Per-Call `httpx.AsyncClient` in Probe Helpers (`app/llm/providers/health.py`, `app/llm/providers/cloud_probe.py`):**
   - `probe_local_llm_server` and `probe_cloud_llm` still open ephemeral `httpx.AsyncClient` sessions instead of reusing `_shared_http_client` (left intact because `tests/test_local_llm.py` and `tests/test_cloud_probe.py` monkeypatch `httpx.AsyncClient` directly).
