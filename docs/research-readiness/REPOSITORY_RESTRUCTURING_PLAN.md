# TrustRAG Repository Restructuring Plan

> **Status:** PROPOSAL ONLY. Nothing in this document has been executed.
> No file has been moved, renamed, deleted or edited to produce it; the only
> write is this document itself. Every change below waits for explicit owner
> approval and runs phase by phase with a verification gate.

---

## 0. Decision summary

| Question | Verdict |
|---|---|
| Rename `apps/` to `app/`? | **Rejected.** It would create `app/api/app/main.py`, collide with the Python package named `app`, and touch 93 tracked files for zero functional gain. `apps/` is a correct monorepo convention for one backend + one frontend. |
| Rename `apps/api` / `apps/web`? | **Keep.** They are accurate and already referenced by Docker, Compose, CI, scripts and 52 documents. |
| Restructure the backend package layout? | **No wholesale move.** `app/{api,rag,llm,services,persistence,observability,security,core}` is already a sound layered layout. The work is *file-level decomposition*, not folder shuffling. |
| Reorganize tests? | **Yes.** 77 test modules sit flat in one directory; grouping them to mirror the package is low risk and high value. |
| Reorganize docs? | **Partly.** `docs/engineering/` mixes one living log with twelve one-shot reports. Add an index first; move reports into `reports/` only if approved. |
| Merge duplicate result stores? | **No.** `experiments/results/`, `docs/engineering/benchmark-results/` and `docs/engineering/evals/` have different lifecycles. Document the taxonomy; do not merge. |
| Delete anything? | **Only one stray untracked file**, with approval (see §2.4). |

Guiding principle: TrustRAG is a working, tested, research-grade application.
This plan preserves behaviour, imports, Git history and research artifacts, and
spends effort where it buys maintainability.

---

## 1. Method and evidence base

The repository was inspected read-only (tracked files via `git ls-files`, line
counts, import graphs via `git grep`, workflow, Docker and Compose definitions,
README/CONTRIBUTING/docs indexes). Measured facts quoted below come from that
inspection at commit `d0b5080`.

- **631 tracked files**, ~120,600 tracked lines.
- Languages: 226 `.py`, 108 `.jsx`, 49 `.js`, 74 `.md`, 31 `.css`, 34 `.json`.
- Maximum path depth: 8 components, only for the five LangGraph node modules
  (`apps/api/app/rag/agent/graph/nodes/*.py`). No pathological nesting.
- Tree is clean except one untracked file (§2.4).

---

## 2. Current structure assessment

### 2.1 What is already good (do not change)

1. **Two-application monorepo.** `apps/api` (FastAPI) and `apps/web` (React +
   Vite) are cleanly separated, each with its own dependency manifest, lockfile,
   tests and tooling.
2. **Layered backend.** `api` (HTTP) → `services` (orchestration) → `rag`
   (domain) → `persistence` / `llm` / `observability` / `security`. Dependencies
   point inward; routers do not reach into providers.
3. **RAG subsystem is decomposed by stage.** `ingestion`, `embedding`,
   `retrieval`, `generation`, `verification`, `agent` are real stages, not
   invented abstractions. The verification pipeline is already split into
   `decomposition`, `nli`, `retrieval`, `metrics`, `infra`, `orchestrator`.
4. **Config data is separated from config code.** `apps/api/config/*.yaml`
   (data, including the single model registry) vs `apps/api/app/config/*.py`
   (loader/settings). The split is confusing by name but correct by role, and
   is documented in README and CONTRIBUTING.
5. **Single source of truth for ports** (`config/ports.yaml`) and a drift check.
6. **Script split is deliberate and documented**: repository tooling in root
   `scripts/`, backend harnesses in `apps/api/scripts/`.
7. **Research artifacts are preserved and indexed**: `experiments/` (datasets,
   scripts, raw results) and `docs/research/` (audit, planning, publication
   reports, archive).
8. **Dockerfile is production-grade**: multi-stage, non-root, locked `uv sync`,
   runtime-only image.
9. **The ONNX shim `app/llm/onnx_embeddings.py` is a documented patch point.**
   Do not "clean it up".

### 2.2 What is genuinely weak

| # | Finding | Evidence |
|---|---|---|
| W1 | **Oversized modules.** 9 source modules exceed 500 lines, 27 exceed 250. | `services/pipeline.py` 1151, `config/model_config.py` 958, `ingestion/preprocessor.py` 796, `services/kb_service.py` 739, `main.py` 619, `agent/.../retrieval.py` 616, `verification/.../orchestrator.py` 614, `ingestion/parser.py` 598, `persistence/mongodb/__init__.py` 520, `llm/model_registry.py` 514. |
| W2 | **Business logic inside `__init__.py`.** The MongoDB and Qdrant packages are 520 and 263 lines of implementation with no submodules. | `persistence/mongodb/__init__.py`, `persistence/qdrant/__init__.py`. |
| W3 | **Oversized tests.** 3 test modules exceed 1200 lines, 8 exceed 500. | `test_verification.py` 1563, `test_agent.py` 1407, `test_analyses.py` 1270, `test_lifecycle.py` 721, `test_local_llm.py` 650, `test_wave2_cloud_resilience.py` 621, `test_retrieval.py` 512, `test_redteam.py` 503. |
| W4 | **Flat test directory.** 77 modules in `apps/api/tests/` next to `tests/eval/`; filenames encode subsystem only by prefix (`test_kb_*`, `test_onnx_*`). | `git ls-files apps/api/tests/*.py`. |
| W5 | **Vague frontend folder names.** `components/app/` and `components/common/` both mean "shared"; `lib/api.js` and `services/api.js` both end in `api`. | 14 shared components split across two folders; `lib/api.js` is the HTTP client, `services/api.js` is the domain layer. |
| W6 | **Mixed-purpose docs folder.** `docs/engineering/` holds the living log next to 12 point-in-time reports. | 39 files; 13 audits/reports plus benchmark JSON and eval snapshots. |
| W7 | **Naming drift in reports.** `project-audit.md` vs `final-project-audit.md`; `security-audit.md` vs `security-report.md`; two roadmaps (`docs/roadmap.md`, `docs/research/planning/implementation-roadmap.md`). | File list. |
| W8 | **One stray untracked artifact.** `apps/api/trustrag-brave-festival-guide.txt` (3 lines, a synthetic fixture-like text). | `git status`. |
| W9 | **Gap in the design system numbering.** `dark-luxury/` jumps 06 → 08 → 09. | Directory listing. |
| W10 | **Large single-file stylesheets.** `styles/app/surfaces.css` 1168, `shell.css` 699. | Line counts. |

### 2.3 Non-findings (checked and dismissed)

- **No duplicated modules.** `lib/api.js` vs `services/api.js` is a client /
  domain split, not duplication. `onnx_embeddings.py` vs `rag/embedding/` is a
  deliberate shim. `apps/api/scripts` vs root `scripts` are different harnesses.
- **No empty placeholder packages** beyond normal empty `__init__.py` markers
  (11 of them) which define Python packages and must stay.
- **No misplaced secrets.** `.env` is untracked; `.env.test` contains synthetic
  dummies by design; `.env.example` files are templates.
- **No deep-nesting problem.** Depth 8 is the graph node layer, which is
  justified.

### 2.4 Stray file

`apps/api/trustrag-brave-festival-guide.txt` is untracked, 3 lines, synthetic
("Cedar Hall Festival Guide"). Likely a leftover ingestion fixture. Proposal:
move to `apps/api/tests/eval/fixtures/corpus/` if it is used, otherwise delete
with owner approval. **Do not delete silently** (it may be the owner's work).

---

## 3. Proposed complete directory tree

Legend: `[K]` keep, `[N]` new, `[R]` renamed, `[M]` moved, `[*]` split into
several modules.

```
TrustRAG/
├── apps/                                  [K]  (rename to app/ rejected)
│   ├── api/
│   │   ├── app/
│   │   │   ├── main.py                    [K]  uvicorn target; shrinks to app factory
│   │   │   ├── application/               [N]  extracted from main.py
│   │   │   │   ├── __init__.py
│   │   │   │   ├── lifespan.py            [N]  startup/shutdown, model cache, indexes
│   │   │   │   ├── error_handlers.py      [N]  _error_response, handlers, rate limit
│   │   │   │   └── middleware.py          [N]  request_id
│   │   │   ├── api/                       [K]
│   │   │   │   ├── deps.py
│   │   │   │   ├── rate_limiting.py
│   │   │   │   ├── router.py
│   │   │   │   └── v1/                    [K]  routers + schemas/ unchanged
│   │   │   ├── config/                    [K]  code; documented vs ../config (data)
│   │   │   │   ├── loader.py
│   │   │   │   ├── model_config.py        [*]  P3: models/ package (optional)
│   │   │   │   └── settings.py
│   │   │   ├── core/system/               [K]  concurrency, hardware, memory
│   │   │   ├── llm/
│   │   │   │   ├── onnx_embeddings.py     [K]  documented patch point
│   │   │   │   ├── onnx_runtime.py        [K]
│   │   │   │   ├── llm_ledger.py          [K]
│   │   │   │   ├── llm_utils.py           [K]
│   │   │   │   ├── local_llm.py           [K]
│   │   │   │   ├── registry/              [N]  from model_registry.py
│   │   │   │   │   ├── __init__.py        re-export public API
│   │   │   │   │   ├── selection.py
│   │   │   │   │   ├── onnx.py
│   │   │   │   │   └── paths.py
│   │   │   │   └── providers/             [K]
│   │   │   ├── mcp/                       [K]
│   │   │   ├── observability/             [K]
│   │   │   ├── persistence/
│   │   │   │   ├── mongodb/
│   │   │   │   │   ├── __init__.py        [R]  re-exports only
│   │   │   │   │   ├── client.py          [N]
│   │   │   │   │   ├── collections.py     [N]
│   │   │   │   │   ├── indexes.py         [N]
│   │   │   │   │   └── health.py          [N]
│   │   │   │   └── qdrant/
│   │   │   │       ├── __init__.py        [R]  re-exports only
│   │   │   │       ├── client.py          [N]
│   │   │   │       ├── collections.py     [N]
│   │   │   │       └── health.py          [N]
│   │   │   ├── rag/
│   │   │   │   ├── agent/                 [K]  graph split stays
│   │   │   │   ├── embedding/             [K]
│   │   │   │   ├── generation/            [K]
│   │   │   │   ├── ingestion/
│   │   │   │   │   ├── parsers/           [N]  from parser.py
│   │   │   │   │   │   ├── __init__.py    re-export parse_document
│   │   │   │   │   │   ├── registry.py
│   │   │   │   │   │   ├── pdf.py
│   │   │   │   │   │   ├── office.py      docx / csv / json
│   │   │   │   │   │   ├── markup.py      html / md
│   │   │   │   │   │   └── plaintext.py
│   │   │   │   │   ├── text/              [N]  from preprocessor.py
│   │   │   │   │   │   ├── __init__.py    re-export public API
│   │   │   │   │   │   ├── normalize.py
│   │   │   │   │   │   ├── zones.py
│   │   │   │   │   │   ├── stopwords.py
│   │   │   │   │   │   ├── stemming.py
│   │   │   │   │   │   └── lexical.py
│   │   │   │   │   ├── chunker.py         [K]
│   │   │   │   │   ├── chunking_strategies.py [K]
│   │   │   │   │   ├── ocr.py             [K]
│   │   │   │   │   ├── page_images.py     [K]
│   │   │   │   │   ├── pipeline.py        [K]
│   │   │   │   │   └── sparse_vector.py   [K]
│   │   │   │   ├── retrieval/             [K]
│   │   │   │   └── verification/          [K]
│   │   │   ├── security/                  [K]
│   │   │   └── services/
│   │   │       ├── analysis/              [N]  from pipeline.py
│   │   │       │   ├── __init__.py        re-export public API
│   │       │       │   ├── runner.py
│   │   │       │   ├── queries.py
│   │   │       │   ├── serializers.py
│   │   │       │   └── trace.py
│   │   │       ├── knowledge_base/        [N]  from kb_service.py
│   │   │       │   ├── __init__.py        re-export public API
│   │   │       │   ├── lifecycle.py
│   │   │       │   ├── documents.py
│   │   │       │   ├── snapshots.py
│   │   │       │   └── serializers.py
│   │   │       ├── analytics.py           [K]
│   │   │       ├── auth_service.py        [K]
│   │   │       ├── claims_evidence.py     [K]
│   │   │       ├── search_service.py      [K]
│   │   │       └── sse.py                 [K]
│   │   ├── config/                        [K]  data: models.yaml + evaluation/
│   │   ├── scripts/                       [K]  bench, eval, verify, service starter
│   │   ├── tests/
│   │   │   ├── conftest.py                [K]  stays at the root
│   │   │   ├── unit/                      [N]  mirrors app/
│   │   │   │   ├── api/
│   │   │   │   ├── rag/
│   │   │   │   │   ├── agent/
│   │   │   │   │   ├── generation/
│   │   │   │   │   ├── ingestion/
│   │   │   │   │   ├── retrieval/
│   │   │   │   │   └── verification/
│   │   │   │   ├── llm/
│   │   │   │   ├── persistence/
│   │   │   │   ├── platform/
│   │   │   │   ├── security/
│   │   │   │   └── services/
│   │   │   ├── integration/              [N]
│   │   │   └── eval/                     [K]  datasets, fixtures, metrics, statistics
│   │   ├── Dockerfile                    [K]
│   │   ├── pyproject.toml                [K]
│   │   ├── uv.lock                       [K]
│   │   ├── .env.test                     [K]
│   │   └── mypy-error-ceiling.txt        [K]
│   └── web/
│       ├── e2e/                          [K]
│       ├── public/                       [K]
│       ├── scripts/                      [K]
│       ├── src/
│       │   ├── components/
│       │   │   ├── shared/                [R]  app/ + common/ merged
│       │   │   ├── charts/                [K]
│       │   │   ├── dashboard/             [K]
│       │   │   ├── kb/                    [K]
│       │   │   ├── landing/               [K]
│       │   │   ├── layout/                [K]
│       │   │   ├── playground/            [K]
│       │   │   ├── results/               [K]
│       │   │   ├── settings/              [K]
│       │   │   └── workbench/             [K]
│       │   ├── hooks/                     [K]
│       │   ├── layouts/                   [K]
│       │   ├── lib/
│       │   │   ├── httpClient.js         [R]  from api.js
│       │   │   ├── apiResponse.js         [K]
│       │   │   └── ...
│       │   ├── pages/                     [K]
│       │   ├── services/
│       │   │   ├── knowledgeBases.js     [N]  from api.js
│       │   │   ├── analyses.js           [N]  from api.js
│       │   │   ├── platform.js           [N]  from api.js (health, models)
│       │   │   └── auth.js               [K]
│       │   ├── store/                     [K]
│       │   └── styles/
│       │       ├── workspace/            [R]  from app/
│       │       │   ├── auth.css
│       │       │   ├── layers.css
│       │       │   ├── markdown.css
│       │       │   ├── shell.css         [*]  optional
│       │       │   └── surfaces/         [N]  from surfaces.css
│       │       │       ├── index.css     imports in the original order
│       │       │       ├── page-frame.css
│       │       │       ├── data-display.css
│       │       │       ├── controls.css
│       │       │       ├── workbench.css
│       │       │       └── records.css
│       │       ├── components/            [K]
│       │       ├── tokens/                [K]
│       │       └── ...                   [K]  base, animations, landing, loaders,
│       │                                      materials, utilities, index.css
│       ├── DESIGN.md                     [K]
│       ├── package.json                  [K]
│       └── vite.config.js                [K]
├── assets/brand/                         [K]  kit is the icon source of truth
├── config/ports.yaml                     [K]
├── docs/
│   ├── README.md                         [K]  index updated per phase
│   ├── roadmap.md                        [K]
│   ├── architecture/                     [K]
│   ├── deployment/                       [K]
│   ├── design/                            [K]  (07 gap documented, not renumbered)
│   ├── engineering/
│   │   ├── backend-changelog-and-recommendations.md [K] living log
│   │   ├── benchmark-results/            [K]  frozen evidence + new README
│   │   ├── evals/                        [K]  provider eval snapshots
│   │   └── reports/                      [N]  P2: one-shot audits (optional move)
│   ├── evaluation/                       [K]
│   ├── research/                         [K]
│   ├── research-readiness/              [N]  this plan; readiness records
│   └── security/                         [K]
├── experiments/                          [K]  data (ignored), scripts, results
├── load-test/                            [K]
├── scripts/                              [K]  serve, setup, servers, checks, eval
├── .github/workflows/                    [K]
├── docker-compose.yml                    [K]
├── .env.example                         [K]
└── ...                                   [K]  ruff.toml, CONTRIBUTING, LICENSE, etc.
```

---

## 4. Rename and relocation mapping

### 4.1 Backend module moves (all keep a compatibility shim)

| Current | Proposed | Public names that must survive | Importers |
|---|---|---|---|
| `app/persistence/mongodb/__init__.py` | `mongodb/{client,collections,indexes,health}.py` + re-export `__init__` | `Collections`, `get_collection`, `connect_db`, `disconnect_db`, `get_database`, `create_indexes`, `health_check` | 33 files |
| `app/persistence/qdrant/__init__.py` | `qdrant/{client,collections,health}.py` + re-export `__init__` | `get_qdrant_client`, `close_qdrant_client`, `get_collection_name`, `init_kb_collection`, `delete_kb_collection`, `health_check` | 10 files |
| `app/services/pipeline.py` | `app/services/analysis/{runner,queries,serializers,trace}.py` | every currently imported function (audit with `git grep 'from app.services.pipeline import'`) | low |
| `app/services/kb_service.py` | `app/services/knowledge_base/{lifecycle,documents,snapshots,serializers}.py` | every currently imported function | 10 files |
| `app/rag/ingestion/preprocessor.py` | `ingestion/text/{normalize,zones,stopwords,stemming,lexical}.py` | `normalize_text`, `ZoneType`, `detect_chunk_zone`, `get_stopwords`, `stem_word`, `extract_ngrams`, `lexical_analyze`, `PorterStemmer`, `_get_stemmer` | 8 files |
| `app/rag/ingestion/parser.py` | `ingestion/parsers/{registry,pdf,office,markup,plaintext}.py` | the public parse entry point(s) | audit first |
| `app/main.py` | `app/application/{lifespan,error_handlers,middleware}.py`; `main.py` keeps `create_app()` and `app` | `app` (uvicorn target), `create_app` | uvicorn, Docker CMD, Compose, Playwright config |
| `app/llm/model_registry.py` | `app/llm/registry/{selection,onnx,paths}.py` + re-export | every imported symbol | audit first |
| `app/config/model_config.py` | P3 only: `app/config/models/{...}` + facade | `ModelConfig`, `get_model_config`, `clear_model_config_cache`, `normalize_provider` | 4 + 71 via `app.config` |

Rules for every move:
- Use `git mv` for whole-file moves so history follows.
- Keep the old import path working for at least one release (re-export), then
  delete the shim in a separate commit.
- Never move a symbol that tests patch by dotted path without checking the
  patch target (`git grep 'monkeypatch.*<module>'`).

### 4.2 Frontend moves

| Current | Proposed | References to update |
|---|---|---|
| `src/components/app/*` + `src/components/common/*` | `src/components/shared/*` | ~15 imports across `App.jsx`, `main.jsx`, pages, `kb/DocumentTable.jsx` |
| `src/lib/api.js` | `src/lib/httpClient.js` | `services/*.js`, pages importing the client |
| `src/services/api.js` | `services/{knowledgeBases,analyses,platform}.js` | ~10 imports; keep named exports (`kbService`, `analysisService`, …) from the new files |
| `src/styles/app/` | `src/styles/workspace/` | `src/styles/index.css` import paths |
| `src/styles/app/surfaces.css` | `workspace/surfaces/*.css` | one import in `styles/index.css`; **preserve original rule order** |

No Vite config change is needed: `@/` already maps to `src/`.

### 4.3 Docs moves (optional, P2)

| Current | Proposed |
|---|---|
| `docs/engineering/{backend-second-pass,frontend-second-pass,project-audit,final-project-audit,security-audit,security-report,validation-report,performance-report,model-provider-evaluation,rag-model-comparison,optimization-changelog,cleanup-report}.md` | `docs/engineering/reports/` |
| `docs/engineering/backend-changelog-and-recommendations.md` | stays (living log) |
| `docs/engineering/{benchmark-results,evals}/` | stay (frozen evidence) |
| `docs/research/planning/implementation-roadmap.md` | rename to `research-implementation-plan.md` (disambiguate from `docs/roadmap.md`) |

Every moved doc needs its inbound relative links rewritten. Do this with a
link-check pass, not by hand.

---

## 5. Oversized-file decomposition plan

Target: no first-party source module above ~400 lines unless a single
cohesive class justifies it; no `__init__.py` above ~30 lines.

| File | Lines | Proposed modules | Notes / risk |
|---|---:|---|---|
| `app/services/pipeline.py` | 1151 | `analysis/serializers.py` (serialize_*), `analysis/runner.py` (`create_analysis`, `run_analysis_pipeline`), `analysis/queries.py` (get/list/fetch/detail/provenance), `analysis/trace.py` (`add_trace_event`, `sse_event_generator`) | Medium. Tests import private helpers (`_presentable_answer`, `_record_completed`, `_shim_or`, `_looks_like_scaffold_echo`). Keep them importable from the package `__init__`. |
| `app/config/model_config.py` | 958 | P3: `config/models/{base,llm,embedding,retrieval,verification,ingestion,runtime,validation}.py` + facade | High churn (71 importers of `app.config`). Defer; if done, `ModelConfig` must remain one importable class. |
| `app/rag/ingestion/preprocessor.py` | 796 | `ingestion/text/{normalize,zones,stopwords,stemming,lexical}.py` | Low-medium. Pure functions; `PorterStemmer` is self-contained. |
| `app/services/kb_service.py` | 739 | `knowledge_base/{lifecycle,documents,snapshots,serializers}.py` | Medium. Snapshot/rollback is the risky half; move it without edits in one commit. |
| `app/main.py` | 619 | `application/{lifespan,error_handlers,middleware}.py`; `main.py` keeps factory + `app` | Medium. `app` must stay in `app.main` for uvicorn and Docker. |
| `app/rag/agent/graph/nodes/retrieval.py` | 616 | `retrieval.py` (node), `retrieval_self_heal.py` (repair/upsert), `retrieval_evidence.py` (alignment) | Medium. Covered by `test_agent.py` self-heal tests. |
| `app/rag/verification/pipeline/orchestrator.py` | 614 | `orchestrator.py` (stage sequencing), `batch.py` (batch/retry/fallback), `fused.py` (fused path) | Medium. Heavily covered by `test_verification.py`. |
| `app/rag/ingestion/parser.py` | 598 | `ingestion/parsers/{registry,pdf,office,markup,plaintext}.py` | Low. Format dispatch is mechanical. |
| `app/persistence/mongodb/__init__.py` | 520 | `{client,collections,indexes,health}.py` | Low with re-exports. Do first as the pilot. |
| `app/llm/model_registry.py` | 514 | `llm/registry/{selection,onnx,paths}.py` | Medium. Patching of ONNX handles is common in tests. |
| `app/rag/verification/verdict.py` | 494 | `verdict.py` (canonical verdict), `refusal.py` (refusal gate) | P3. `test_verdict_module_is_the_canonical_refusal_gate` guards the boundary. |
| `app/rag/retrieval/retriever.py` | 477 | `retriever.py`, `fusion.py`, `audit.py` | P3. |
| `app/rag/generation/context.py` | 442 | `context.py`, `budget.py` | P3. |
| `app/mcp/server.py` | 408 | keep or split by tool group | P3. |
| `app/persistence/qdrant/__init__.py` | 263 | `{client,collections,health}.py` | Low. Pair with MongoDB pilot. |
| `tests/test_verification.py` | 1563 | `unit/rag/verification/{test_decomposition,test_nli,test_fused,test_batch_retry,test_verdict}.py` | Low. Pure test moves; no production change. |
| `tests/test_agent.py` | 1407 | `unit/rag/agent/{test_nodes,test_recovery,test_graph,test_self_heal}.py` | Low. |
| `tests/test_analyses.py` | 1270 | `unit/api/{test_analyses_api,test_analyses_finalize,test_analyses_streaming,test_analyses_persistence}.py` | Low. |
| `styles/app/surfaces.css` | 1168 | `workspace/surfaces/*.css` | Low, but cascade order must be byte-ordered as today. |

Decomposition rule: **move, do not rewrite.** Each split commit must be
provable as a move: the concatenated new modules equal the old file modulo
imports and `__init__` re-exports. Run the full test suite before and after.

---

## 6. Import and dependency migration plan

### 6.1 What breaks if `apps/` is renamed (why it is rejected)

93 tracked files contain `apps/`:

- **Runtime/tooling paths (18 `.py`, 7 `.sh`, 3 `.yml`, 2 `.toml`):**
  `scripts/serve.py`, `scripts/checks/*`, `scripts/eval/*`, `scripts/servers/*`,
  `scripts/setup/*`, `apps/api/app/config/settings.py`,
  `apps/api/app/llm/model_registry.py`, `apps/api/app/main.py`,
  `apps/api/app/rag/ingestion/page_images.py`, `apps/api/pyproject.toml`,
  `.github/workflows/{ci,security}.yml`, `ruff.toml`.
- **Containers:** `docker-compose.yml` build context, bind mounts and env;
  `apps/api/Dockerfile` copies `app/` and `config/`.
- **Ignore rules:** `.gitignore` has 22 `apps/` entries including the
  load-bearing negation `!apps/web/src/lib/`.
- **Docs:** 52 `.md` files, including README (45 occurrences), CONTRIBUTING and
  the research audit trail (historical documents that should not be rewritten).
- **Frontend:** `playwright.config.js` instructions, `public/llms.txt`, landing
  data.

Renaming would also make `apps/api/app` become `app/api/app`, which reads as
three nested "app" segments. **Verdict: do not do it.** If the owner later
insists, the only sane target is `services/` (or `backend/` + `frontend/`), done
as its own PR with every item above updated and history preserved via
`git mv apps services`.

### 6.2 Migration mechanics for the accepted moves

1. **Shims, not big-bang.** Old module path re-exports the new symbols. Delete
   the shim in a later PR after a release.
2. **Import graph audit per move:**
   `git grep -n 'from <old.module> import'` and
   `git grep -n '<old.module>\.'` (patch targets, attribute access).
3. **Monkeypatch targets.** Tests patch package attributes. If a symbol moves,
   the patch must move too, or the test silently patches a stale name. Grep
   `monkeypatch.setattr('app.<...>'`.
4. **No dependency changes.** `pyproject.toml`, `uv.lock`, `package.json` and
   `package-lock.json` are out of scope. This plan adds and removes no package.
5. **Generated/committed artifacts:** `apps/api/mypy-error-ceiling.txt` and
   coverage gate (`--cov-fail-under=78`) stay as they are; new files must not
   lower coverage.
6. **Docs link updates** are part of the same PR as the move that caused them.

---

## 7. Compatibility risks

| Risk | Area | Severity | Mitigation |
|---|---|---|---|
| `apps/` rename | Docker, Compose, CI, scripts, 93 files | **Critical** | Rejected. |
| `app.config` package rename | 71 importers | **High** | Defer to P3 or skip. |
| Circular imports after splitting `mongodb`/`qdrant` | persistence | Medium | Import only within functions where needed; keep `__init__` re-exports; run import smoke. |
| Monkeypatch targets break after a split | tests | Medium | Grep patch targets; keep names re-exported at the package root. |
| Pytest module-name collisions after adding test subfolders | tests | Medium | Add `__init__.py` to every new test subfolder (root already is a package). |
| CSS cascade changes when splitting `surfaces.css` | web | Medium | Preserve exact rule order in `surfaces/index.css`; screenshot diff key pages. |
| Docs relative links break | docs | Medium | Link-check pass in the same PR. |
| Docker build context assumptions | apps/api | Low (no apps rename) | No Dockerfile change needed. |
| Playwright/Vitest config paths | web | Low | Alias `@/` unchanged; only import strings move. |
| Frozen evidence JSON cited by hashes/paths | docs/engineering | Low | Do not move benchmark-results or evals. |
| Git history loss | all | Low | Always `git mv`; never delete + recreate. |
| Stray untracked file deleted by mistake | apps/api | Low | Only delete with explicit owner approval. |

---

## 8. Execution order and verification strategy

Each phase is a separate PR, one concern, revertible on its own.

### Phase 0 — Baseline (no changes)
Record and commit to the plan record: `git status`, full test counts and
coverage, frontend test/lint/build results, ruff/mypy/port checks, Docker build.
This baseline is what every later phase is compared against.

### Phase 1 — Documentation only
Land this plan; update `docs/README.md` to index `research-readiness/`.
Zero code risk.

### Phase 2 — Persistence pilot (lowest-risk real split)
Split `mongodb/__init__.py` and `qdrant/__init__.py` into submodules with
re-exporting `__init__` files.

Verify:
```
python -c "from app.persistence.mongodb import Collections, get_collection, connect_db, disconnect_db, create_indexes, health_check"
python -c "from app.persistence.qdrant import get_qdrant_client, init_kb_collection, delete_kb_collection, health_check"
cd apps/api && .venv/bin/python -m pytest -q
```
Plus the Docker build, because the Dockerfile copies `app/`.

### Phase 3 — Service splits
`pipeline.py` → `analysis/`; `kb_service.py` → `knowledge_base/`.
Verify the full backend suite, then targeted suites for analyses and KB.

### Phase 4 — Ingestion splits
`preprocessor.py` → `text/`; `parser.py` → `parsers/`.
Verify ingestion, OCR, chunking and preprocessor tests.

### Phase 5 — Application factory
Extract lifespan, handlers and middleware from `main.py`.
Verify `uvicorn app.main:app` still boots, plus startup/lifespan/production-mode
tests and the Compose smoke.

### Phase 6 — Test organization
Create `tests/unit/**`, `tests/integration/**`; move files with `git mv`;
split the three large modules. `testpaths = ["tests"]` and the root
`conftest.py` stay, so `pyproject.toml` does not change.

Verify collection parity: the same number of tests collected before and after
(`pytest --collect-only -q | tail -1`), then the full suite with coverage.

### Phase 7 — Frontend
Shared components, HTTP client rename, service split, stylesheet split.
Verify `npm test`, `npm run lint`, `npm run build`, `npm run check:tokens`, and
a visual pass on Dashboard, Playground, KB, Results and Settings.

### Phase 8 (optional) — Docs report consolidation
Move one-shot reports to `docs/engineering/reports/`, fix links, update the
index. No code impact.

### Phase 9 (optional, P3) — Model config and remaining large modules
Only if Phases 2–7 prove the pattern is cheap.

### Global acceptance gate (after every phase)
```
cd apps/api && .venv/bin/python -m pytest -v            # all pass, coverage >= 78
cd apps/web && npm test && npm run lint && npm run build
cd apps/web && npm run check:tokens
ruff check . && ruff format --check .
bash scripts/checks/typecheck_ratchet.sh
python scripts/checks/apply_ports.py --check
docker compose build && docker compose up -d --wait
```
Rollback: revert the phase PR. Because phases never rename `apps/` or change
dependencies, a revert is always a plain `git revert`.

---

## 9. Duplication register (remove only when proven safe)

| Candidate | Verdict |
|---|---|
| `lib/api.js` vs `services/api.js` | **Not duplication** (client vs domain). Rename, do not merge. |
| `onnx_embeddings.py` vs `rag/embedding/` | **Intentional shim.** Keep. |
| `apps/api/scripts/*` vs root `scripts/*` | Different harnesses. Keep; documented. |
| `experiments/results/` vs `docs/engineering/benchmark-results/` vs `docs/engineering/evals/` vs `docs/evaluation/results/` | Different lifecycles (raw research, frozen evidence, provider snapshots, live runs). Keep; add README indexes. |
| `docs/engineering/evals/ollama/gemma3-1b.json` vs `gemma3-1b.default-models-yaml.json` | **Verify with a diff first.** Same length (764); consolidate only if the diff is metadata-only. |
| `apps/web/public/icons/*` vs `assets/brand/kit/*` | Generated copies of the source-of-truth kit. Keep; verify sync, do not delete. |
| `apps/web/public/manifest.json` vs `assets/brand/kit/site.webmanifest` | Verify before touching; they may serve different deploy targets. |
| `tests/eval/fixtures/corpus/limits-2025.txt` vs `limits-2026.txt` | Intentional temporal pair. Keep. |
| `docs/engineering/project-audit.md` vs `final-project-audit.md` | Superseded report; archive or move to `reports/`, do not delete. |

---

## 10. Files and folders that should remain unchanged

- `apps/`, `apps/api/`, `apps/web/` names and nesting.
- `apps/api/config/models.yaml` and `apps/api/config/evaluation/*.yaml` (data).
- `apps/api/.env.test` (deliberate synthetic test config).
- `apps/api/pyproject.toml`, `uv.lock`, `apps/web/package.json`, `package-lock.json`
  (no dependency changes in this plan).
- `apps/api/app/llm/onnx_embeddings.py` (documented patch point).
- `apps/api/app/core/system/*` (few importers, clear role).
- `apps/api/mypy-error-ceiling.txt` (ratchet value).
- `apps/api/tests/eval/{datasets,fixtures,metrics.py,statistics.py}` (frozen eval data).
- `docs/engineering/benchmark-results/*.json`, `docs/engineering/evals/**`
  (frozen evidence snapshots).
- `experiments/results/**` (raw, never hand-edited), `experiments/scripts/**`
  (besides path references), `experiments/README.md`.
- `docs/research/archive/**` and all audit history (historical record).
- `docs/architecture/specifications.md` (source of truth; edit only for real
  architecture changes, not moves).
- `assets/brand/kit/**` and brand PNG/SVG exports (icon source of truth).
- `apps/web/public/**` static deploy assets (except a proven duplicate).
- `.github/workflows/*` (no path changes needed under this plan).
- `docker-compose.yml`, `apps/api/Dockerfile`, `config/ports.yaml`, `ruff.toml`,
  `.gitignore`, `.env.example`.
- `LICENSE`, `SECURITY.md`.

---

## 11. Open questions for the owner

1. Approve Phase 2–7 as separate PRs, or a smaller subset?
2. Should `docs/engineering/` reports be consolidated now or left with an index?
3. What is `apps/api/trustrag-brave-festival-guide.txt` — fixture to move, or
   leftover to delete?
4. Are the `docs/design/dark-luxury/07-*` file missing intentionally? (Document
   the gap rather than renumber, unless the owner prefers renumbering.)
5. Do you want the `app/config` Python package renamed (P3, 71 importers), or
   the code/data distinction documented instead (recommended)?

---

*Prepared as a read-only audit. No repository file was created, modified,
moved, renamed or deleted except this document.*
