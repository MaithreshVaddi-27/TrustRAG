# Final Project Structure

> **As of:** 2026-12-09, after the executed increment in
> [`RESTRUCTURING_REPORT.md`](RESTRUCTURING_REPORT.md).
> **Not committed.** This is the working-tree structure, described honestly:
> applied changes are marked, and everything still pending is listed at the end.

---

## 1. Top level

```
TrustRAG/
├── apps/                       # two applications (rename to app/ rejected)
│   ├── api/                    # FastAPI backend (Python 3.11-3.12)
│   └── web/                    # React + Vite frontend (Node 22+)
├── assets/brand/               # brand kit, icon source of truth
├── config/                     # ports.yaml, the canonical port registry
├── docs/                       # specification, architecture, research, design
├── experiments/                # research datasets (ignored), scripts, raw results
├── load-test/                  # k6 smoke profile
├── scripts/                    # repository-wide tooling (serve, setup, checks, eval)
├── .github/workflows/          # CI + security
├── docker-compose.yml          # api + web + optional qdrant
├── ruff.toml                   # shared lint rules
├── CONTRIBUTING.md
├── SECURITY.md
├── LICENSE
└── README.md
```

`apps/` was deliberately not renamed. `apps/api/app` is the Python package; an
`apps` → `app` rename would produce `app/api/app/main.py` and touch 93 tracked
files for no functional gain.

---

## 2. Backend (`apps/api`)

```
apps/api/
├── app/                                   # runtime package
│   ├── main.py                            # create_app() + `app` (uvicorn target)
│   ├── api/
│   │   ├── deps.py
│   │   ├── rate_limiting.py
│   │   ├── router.py
│   │   └── v1/                            # one router per resource
│   │       ├── analyses.py  auth.py  claims.py  conflicts.py
│   │       ├── documents.py  evidence.py  health.py  internal.py
│   │       ├── knowledge_bases.py  models.py
│   │       └── schemas/                  # request/response models
│   ├── config/                            # CODE: settings, loader, model config
│   ├── core/system/                       # concurrency, hardware, memory
│   ├── llm/
│   │   ├── providers/                     # ollama, llama_cpp, mlx, gemini, discovery
│   │   ├── model_registry.py              # PENDING split (see §6)
│   │   ├── onnx_embeddings.py             # documented patch point - do not change
│   │   ├── onnx_runtime.py
│   │   ├── llm_ledger.py
│   │   ├── llm_utils.py
│   │   └── local_llm.py
│   ├── mcp/                               # MCP server + client
│   ├── observability/                     # logging, metrics, tracing
│   ├── persistence/
│   │   ├── mongodb/                       # APPLIED: split by concern
│   │   │   ├── __init__.py                # 30 lines: re-exports only
│   │   │   ├── client.py                 # connection lifecycle + retry
│   │   │   ├── collections.py            # collection constants
│   │   │   ├── indexes.py                # startup indexes
│   │   │   └── health.py                 # readiness probe
│   │   └── qdrant/                        # single 263-line module (split reverted)
│   ├── rag/
│   │   ├── agent/                         # LangGraph loop
│   │   ├── embedding/                     # ONNX engine + cache
│   │   ├── generation/                    # grounded generation
│   │   ├── ingestion/
│   │   │   ├── text/                      # APPLIED: split from preprocessor.py
│   │   │   │   ├── __init__.py
│   │   │   │   ├── stopwords.py
│   │   │   │   ├── zones.py
│   │   │   │   ├── stemming.py
│   │   │   │   ├── normalize.py
│   │   │   │   └── lexical.py
│   │   │   ├── preprocessor.py            # 36-line compatibility shim
│   │   │   ├── chunker.py
│   │   │   ├── chunking_strategies.py
│   │   │   ├── ocr.py
│   │   │   ├── page_images.py
│   │   │   ├── parser.py                  # PENDING split
│   │   │   ├── pipeline.py
│   │   │   └── sparse_vector.py
│   │   ├── retrieval/                     # hybrid retrieval, reranker
│   │   └── verification/                  # decompose -> NLI -> verdict
│   ├── security/
│   └── services/                          # analysis, KB, auth, search, SSE
├── config/                                # DATA: models.yaml + evaluation profiles
├── scripts/                               # bench/, eval/, verify/, service starter
├── tests/                                 # 77 modules flat + eval/ (PENDING grouping)
├── Dockerfile
├── pyproject.toml
├── uv.lock
├── .env.test                              # synthetic test config, committed by design
└── mypy-error-ceiling.txt
```

Note on `config`: `apps/api/config/` is data (YAML); `apps/api/app/config/` is
code. The collision is documented, and a rename was rejected because 71 modules
import `app.config`.

---

## 3. Frontend (`apps/web`)

```
apps/web/
├── src/
│   ├── components/
│   │   ├── shared/                        # APPLIED: app/ + common/ merged
│   │   │   ├── AsyncState.jsx
│   │   │   ├── ErrorBoundary.jsx
│   │   │   ├── ExplainerList.jsx
│   │   │   ├── PageHeader.jsx
│   │   │   ├── SessionQueryProvider.jsx (+ test)
│   │   │   └── TrustRagLogo.jsx
│   │   ├── charts/  dashboard/  kb/  landing/  layout/
│   │   ├── playground/  results/  settings/  workbench/
│   ├── hooks/
│   ├── layouts/
│   ├── lib/
│   │   ├── httpClient.js                  # APPLIED: renamed from api.js
│   │   ├── apiResponse.js
│   │   └── ...                           # chartTheme, claimState, clipboard, ...
│   ├── pages/
│   ├── services/                          # domain API layer (api.js not yet split)
│   ├── store/
│   └── styles/
│       ├── workspace/                     # APPLIED: renamed from styles/app/
│       │   ├── auth.css  layers.css  markdown.css  shell.css
│       │   └── surfaces.css              # PENDING split (1168 lines)
│       ├── components/
│       ├── tokens/
│       └── base.css  animations.css  landing.css  loaders.css
│           materials.css  utilities.css  index.css
├── e2e/                                   # Playwright specs
├── public/
├── scripts/
├── DESIGN.md
├── package.json
└── vite.config.js
```

---

## 4. Documentation (`docs`)

```
docs/
├── README.md                              # index
├── roadmap.md
├── architecture/                          # specifications, ADRs, RAG deep dive
├── deployment/                            # guides, runbook, performance
├── design/                                # design system (dark-luxury)
├── engineering/                           # living log + benchmark evidence + reports
├── evaluation/                            # methodology, live results
├── research/                              # audit, evaluation, planning, publication, archive
├── research-readiness/                    # restructuring records (this plan + reports)
│   ├── REPOSITORY_RESTRUCTURING_PLAN.md
│   ├── RESTRUCTURING_REPORT.md
│   └── FINAL_PROJECT_STRUCTURE.md
└── security/                              # controls, threat model
```

Research and engineering evidence keep their existing paths:

- `experiments/results/` — raw research output, never hand-edited.
- `docs/engineering/benchmark-results/` and `docs/engineering/evals/` — frozen
  engineering evidence cited by the living log.
- `docs/evaluation/results/` — live eval runs, mostly local and ignored.

They are not merged: each has a different lifecycle.

---

## 5. Conventions in force

- **Python:** `snake_case`; plural packages for collections; one concern per
  module; no business logic in `__init__.py` (it re-exports).
- **Compatibility shims:** an old import path stays importable for a release
  and is deleted in a separate change.
- **Tests:** `test_<module>.py`, mirroring the module under test.
- **React:** `PascalCase.jsx` components, `useX` hooks, `camelCase.js` helpers,
  one folder per product area under `components/`.
- **Docs, CSS, scripts, assets:** `kebab-case`; point-in-time reports carry a
  date or live in an archive folder.
- **Monorepo paths:** `apps/api/app` is the Python package; `config/` is data.
- **No secrets in code or YAML.** One repository-root `.env`.

---

## 6. What is still pending (not applied)

Listed so this document never overstates the current state:

1. `apps/` → `app/` rename — rejected by the approved plan; needs an explicit
   owner override.
2. `main.py` extraction into `application/`.
3. Splits of `services/pipeline.py`, `services/kb_service.py`,
   `ingestion/parser.py`, `llm/model_registry.py`, `config/model_config.py`,
   `verification/verdict.py`, `retrieval/retriever.py`, `generation/context.py`.
4. Test reorganization into `tests/unit/**` and `tests/integration/**`, and the
   three 1200+ line test module splits.
5. `services/api.js` split and `styles/workspace/surfaces.css` split.
6. Consolidation of `docs/engineering` one-shot reports into `reports/`.

The detailed rationale, risks and execution order for each is in
[`REPOSITORY_RESTRUCTURING_PLAN.md`](REPOSITORY_RESTRUCTURING_PLAN.md).
