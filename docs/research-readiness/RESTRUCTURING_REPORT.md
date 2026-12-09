# Restructuring Report

> **Date:** 2026-12-09
> **Source plan:** [`REPOSITORY_RESTRUCTURING_PLAN.md`](REPOSITORY_RESTRUCTURING_PLAN.md)
> **Status:** Incremental execution. Green on every verification gate below.
> **Not committed, not pushed.** All changes are in the working tree.

---

## 1. Outcome at a glance

| Phase | Plan item | Outcome |
|---|---|---|
| 2 | Split MongoDB persistence package | **DONE** |
| 2 | Split Qdrant persistence package | **REVERTED** (patch-target coupling; see §4) |
| 4 | Split `ingestion/preprocessor.py` | **DONE** |
| 7 | Frontend shared components, HTTP client, styles folder | **DONE** |
| 7 | Split `services/api.js`, `surfaces.css` | **DEFERRED** |
| 3 | Split `services/pipeline.py`, `kb_service.py` | **DEFERRED** |
| 5 | Extract `main.py` into `application/` | **DEFERRED** |
| 4 | Split `ingestion/parser.py` | **DEFERRED** |
| 6 | Reorganize and split tests | **DEFERRED** |
| 8 | Consolidate `docs/engineering` reports | **DEFERRED** |
| 9 | Split `model_config.py` and remaining modules | **DEFERRED** |
| - | Rename `apps/` to `app/` | **NOT DONE** (the approved plan rejects it; see §5) |

Every deferral has a measured reason in §5. Nothing was silently dropped.

---

## 2. Completed changes

### 2.1 MongoDB persistence package

`apps/api/app/persistence/mongodb/__init__.py` was 520 lines of implementation.
It is now a 30-line re-export surface over four focused modules:

| Module | Lines | Responsibility |
|---|---:|---|
| `client.py` | 202 | URI validation, retry/backoff, client singleton, `connect_db`, `disconnect_db`, `get_database`, `is_connected` |
| `collections.py` | 33 | `Collections` constants, `get_collection` |
| `indexes.py` | 283 | Idempotent index creation |
| `health.py` | 15 | Readiness probe |
| `__init__.py` | 30 | Public API re-export |

The public API is unchanged: `Collections`, `get_collection`, `connect_db`,
`disconnect_db`, `get_database`, `create_indexes`, `health_check`, plus the new
`is_connected` (see §4).

### 2.2 Text preprocessing

`apps/api/app/rag/ingestion/preprocessor.py` (796 lines) is now a 36-line
compatibility shim over `apps/api/app/rag/ingestion/text/`:

| Module | Lines | Responsibility |
|---|---:|---|
| `stopwords.py` | 233 | Contraction map, core and query-noise stopwords, `get_stopwords` |
| `zones.py` | 172 | `ZoneType`, zone weights, structural zone detection |
| `stemming.py` | 293 | Thread-local Porter stemmer |
| `normalize.py` | 41 | Unicode / PDF-artifact normalization |
| `lexical.py` | 63 | N-grams and `lexical_analyze` |
| `__init__.py` | 26 | Public API re-export |

All existing import paths (`from app.rag.ingestion.preprocessor import ...`)
keep working; no importer was changed.

### 2.3 Frontend

| Change | Detail |
|---|---|
| `components/app/` + `components/common/` → `components/shared/` | 7 components moved; 2 vague folders removed |
| `lib/api.js` → `lib/httpClient.js` | The module is the HTTP client, not a generic "api" |
| `lib/api.test.js` → `lib/httpClient.test.js` | Test mirrors its module |
| `styles/app/` → `styles/workspace/` | 5 stylesheets; import order in `styles/index.css` preserved |
| Import rewrites | 20 source files updated (aliases and relative imports) |

No component behaviour changed; only paths.

### 2.4 Tests updated because their patch target moved

The MongoDB split moved private state from the package to `client.py`. Tests
that patched the private attribute through the package were updated to the
owning module:

- `apps/api/tests/test_mongodb_connect.py` — import alias now
  `app.persistence.mongodb.client`.
- `apps/api/tests/test_verification.py` — 17 × `patch.object(mongodb.client, "_database", ...)`.
- `apps/api/tests/test_search_mcp.py` — `mongodb_mod.client._database`.

All public patch targets (`app.persistence.mongodb.connect_db`,
`create_indexes`, `health_check`, `get_qdrant_client`, …) still resolve through
the package re-exports and were not changed.

---

## 3. Diff against the approved plan

14 tracked renames (`git status` `R` entries), 33 modified tracked files
(including the renames' destination updates), and the new module files.

```
apps/api/app/persistence/mongodb/{__init__,client,collections,indexes,health}.py
apps/api/app/rag/ingestion/preprocessor.py                (shim)
apps/api/app/rag/ingestion/text/{__init__,stopwords,zones,stemming,normalize,lexical}.py
apps/web/src/components/shared/*                          (7 components)
apps/web/src/lib/httpClient.js + httpClient.test.js
apps/web/src/styles/workspace/*                            (5 stylesheets)
```

No dependency, lockfile, Dockerfile, workflow, `.gitignore` or `.env` file was
touched. No file was deleted.

The stray untracked file `apps/api/trustrag-brave-festival-guide.txt` was left
untouched, as required, pending an owner decision.

---

## 4. Failures encountered and how they were resolved

### 4.1 Qdrant split reverted

Splitting `app/persistence/qdrant/__init__.py` into `client.py` +
`collections.py` broke 5 tests: the suite patches
`app.persistence.qdrant.get_qdrant_client`, and functions in `collections.py`
would hold their own reference to the function object, so the patch no longer
reaches them. Preserving that single patch point would require a lazy
package-level lookup purely to satisfy the tests.

The module is 263 lines and cohesive (client + collection lifecycle). The split
was reverted byte-for-byte from the original, and the affected suites are green
again (39 passed). Recorded as a deliberate no-op, not a silent omission.

### 4.2 MongoDB split broke private-state patches

23 tests initially failed because they patch `mongodb._database`. Fixed by
pointing those patches at `mongodb.client._database` and by replacing one
production access to the private global in `app/mcp/server.py` with a public
`is_connected()` helper. Final suite: green.

---

## 5. Deferred items and why

| Item | Reason |
|---|---|
| **`apps/` → `app/`** | The approved plan explicitly rejects it: `apps/api/app` would become `app/api/app`, and 93 tracked files reference `apps/` (Docker, Compose, CI, scripts, `.gitignore`, 52 docs). The request message mentions it, but executing it would contradict the plan and is high-risk churn with no functional gain. Needs an explicit owner override before anyone does it. |
| `main.py` extraction | `tests/test_lifespan.py` patches 20+ names on `app.main` (`connect_db`, `configure_logging`, `get_model_config`, …). Moving the lifespan changes the module that owns those globals and silently defeats the patches unless the whole test module is rewritten. Needs its own PR. |
| `services/pipeline.py`, `kb_service.py` splits | Tests patch package attributes such as `kb_service.get_collection` and `get_qdrant_client`; the same owner-of-the-global problem as Qdrant. Doable, but requires rewriting those tests in the same change. |
| `parser.py`, `model_registry.py`, `verdict.py`, `retriever.py`, `context.py`, `model_config.py` | No behavioural need this round; each is a separate reviewable change. |
| Test reorganization and splitting | 12+ test modules compute repository paths with `Path(__file__).parents[N]`; adding a directory level breaks each one. 23 Markdown files also cite current test paths. Mechanical but broad; should be one dedicated PR with a collection-parity check. |
| `surfaces.css` split (1168 lines) | Cascade order must be verified visually with the running stack. Splitting without a visual pass would be unverified work. |
| `services/api.js` split (133 lines) | Cohesive and small; splitting into four files would add indirection without reducing real complexity. Rename of `lib/api.js` addressed the actual ambiguity. |
| `docs/engineering` reports move | 12 files with inbound links across 23 documents; an index first is cheaper and safer. |

---

## 6. Verification evidence

Every command was run after the final edits.

### Backend

```
cd apps/api && .venv/bin/python -m pytest -q
991 passed, 9 warnings in 23.98s
Coverage: 82.56% (gate 78%)
```

Targeted suites during each stage:

```
tests/test_mongodb_connect.py tests/test_qdrant.py tests/test_health.py   → 18 passed
tests/test_preprocessor.py tests/test_chunking_strategies.py
  tests/test_sparse_bm25.py tests/test_domain_agnosticism.py              → 56 passed
tests/test_mongodb_connect.py tests/test_preprocessor.py
  tests/test_verification.py tests/test_search_mcp.py                      → 99 passed
```

### Imports and startup

```
python -c "import app.main; assert app.main.app"          → app import + construction ok
from app.persistence.mongodb import Collections, get_collection, connect_db,
  disconnect_db, get_database, create_indexes, health_check, is_connected
from app.persistence.qdrant import get_qdrant_client, init_kb_collection, ...
from app.rag.ingestion.preprocessor import normalize_text, lexical_analyze, ...
                                                          → all resolve
```

### API and database connectivity

A temporary `mongod` on `127.0.0.1:27018` (isolated temp dbpath, removed
afterwards) was used to exercise the real database layer:

```
connect_db()        → connected on attempt 1
health_check()      → True
create_indexes()    → "MongoDB indexes created/verified"
collections         → 12 expected collections
disconnect_db()     → clean close
```

Qdrant was not exercised live; its split was reverted and its suite passes.

### Frontend

```
npm test          → 112 passed (23 files)
npm run lint      → clean, 0 warnings
npm run build     → built successfully
npm run check:tokens → 14 chart values match the token layer
```

### Repository checks

```
ruff check <changed backend paths>        → All checks passed
ruff format --check <changed paths>        → formatted
bash scripts/checks/typecheck_ratchet.sh   → 0 mypy errors (ceiling 0)
python scripts/checks/apply_ports.py --check → exit 0, no port drift
docker compose config --quiet             → valid
```

### Not verified

- **Docker image build and runtime.** The Docker daemon is not running in this
  environment (`docker.sock` absent); only Compose syntax was validated.
- **Live API startup against real services.** MongoDB was validated directly
  (above), but the full stack (API + Vite + inference server) was not started.
- **`scripts/serve.py` end-to-end.** Not run; it would start the whole stack.
- **Evaluation pipelines.** Not run; they need a live API, a KB and inference.
- **Visual QA.** No browser pass was made after the stylesheet folder rename.

---

## 7. Remaining risks

| Risk | Severity | Note |
|---|---|---|
| Public patch targets held only by re-exports | Medium | The package `__init__` files are now the compatibility contract. Deleting a re-export later silently breaks tests. Keep them until importers migrate. |
| Private-state ownership | Medium | `_database`/`_client` live in `client.py`; future code must patch there, not on the package. |
| Shim drift | Low | `preprocessor.py` duplicates the export list. A linter/`__all__` check should guard it. |
| Uncommitted work | Low | Everything is in the working tree; a bad `git checkout` loses it. Commit is intentionally the owner's call. |
| Stray file | Low | `trustrag-brave-festival-guide.txt` still sits untracked. |
| Frontend path churn | Low | Verified by tests, lint and build, but not by a browser session. |

---

## 8. Recommended next step

One PR per remaining phase, in this order: test organization (with path fixes
and collection parity), then `main.py`, then the service splits with their test
rewrites, then the optional docs consolidation. The `apps/` rename should stay
rejected unless the owner explicitly overrides the plan.
