# Deep-Clean Candidates

> **Date:** 2026-12-09
> **Rule:** nothing here is deleted without approval. Every entry has evidence
> and a risk level. Generated, gitignored artifacts are listed separately from
> tracked files, because deleting a generated file is safe while deleting a
> tracked one is a repository change.

## 1. Generated / ignored artifacts (safe to delete, regenerated on demand)

| Path | Evidence | Risk |
|---|---|---|
| `apps/web/dist/` | build output, `.gitignore:125` | none |
| `apps/api/trustrag_api.egg-info/` | `pip install -e .` metadata, `.gitignore:39` | none |
| `.mypy_cache/`, `.ruff_cache/` | tool caches | none |
| `__pycache__/` (many) | bytecode | none |
| `apps/api/data/qdrant/` | local Qdrant storage (`.lock`, `meta.json`) | low — loses local vector data if any |
| `.DS_Store` (root removed; others under `experiments/`, `docs/`, `scripts/`, `.git/`, `.ruff_cache/`) | macOS metadata, `.gitignore:160` | none |

## 2. Untracked user file (owner decision required)

| Path | Evidence | Risk |
|---|---|---|
| `apps/api/trustrag-brave-festival-guide.txt` | 194 bytes, untracked, present since before the restructuring | **do not delete without the owner** — it may be intentional |

## 3. Tracked files worth a second look

| Path | Evidence | Recommendation |
|---|---|---|
| `docs/research-readiness/REPOSITORY_RESTRUCTURING_PLAN.md` | plan already executed (per `RESTRUCTURING_REPORT.md`) | keep as history, or move to `docs/research/archive/` |
| Duplicate onboarding docs (`docs/engineering/*-audit*.md`, multiple point-in-time reports) | 12 engineering reports with overlapping scope, noted in `RESTRUCTURING_REPORT.md` §5 | consolidate into an index first (deferred item), do not delete blind |

## 4. Dead / duplicate code

Not exhaustively proven this pass. The restructuring already removed the
`components/app/` and `components/common/` split, and `preprocessor.py` is now a
deliberate compatibility shim (keep until importers migrate). A dead-export scan
(`knip` for the frontend, `vulture` for Python) is recommended before deleting
anything; no dependency was removed without that evidence.

## 5. Dependencies

`npm audit --omit=dev` is clean after the react-router upgrade and
`uv pip check` reports all 167 Python packages compatible. No unused-dependency
removal was attempted (needs `knip`/`deptry` evidence).

## 6. Summary

- 11 generated/ignored items: safe to delete.
- 1 untracked file: owner decision.
- 2 tracked documentation groups: consolidate, don't delete.
- 0 code or dependency deletions proposed without evidence.
