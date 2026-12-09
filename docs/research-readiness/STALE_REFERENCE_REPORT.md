# Stale Reference Report

> **Date:** 2026-12-09
> **Purpose:** every place in the repository that still names a path which the
> restructuring moved or renamed. Each entry says whether it is a live doc that
> must be corrected or a point-in-time record that should keep its history.

## 1. Renames that created the drift

| Old path | New path | Moved by |
|---|---|---|
| `apps/web/src/lib/api.js` (+ `.test.js`) | `apps/web/src/lib/httpClient.js` (+ `.test.js`) | restructuring |
| `apps/web/src/components/app/*` and `components/common/*` | `apps/web/src/components/shared/*` | restructuring |
| `apps/web/src/styles/app/*` | `apps/web/src/styles/workspace/*` | restructuring |
| `brand/` | `assets/brand/` | earlier structure commit |
| `docs/TRUSTRAG_specs.md` | `docs/architecture/specifications.md` | earlier structure commit |

## 2. Source code

**Clean.** A search across `apps/web/src` and `apps/api/app` for
`components/app/`, `components/common/`, `lib/api` and `styles/app/` returns no
matches. All imports were rewritten by the restructuring. The backend
`preprocessor.py` shim still re-exports the old public names, and no importer
was changed.

## 3. Documentation references

| File | Lines | Nature | Action |
|---|---|---|---|
| `docs/architecture/project-guide.md` | 410, 514 | **Live architecture guide** | Should be updated to `lib/httpClient.js` |
| `docs/engineering/project-audit.md` | 31 | Point-in-time audit | Keep (historical) |
| `docs/engineering/final-project-audit.md` | 33, 51 | Point-in-time audit | Keep |
| `docs/engineering/security-report.md` | 21 | Point-in-time security report | Keep |
| `docs/engineering/frontend-second-pass.md` | 58, 85, 166 | Point-in-time review | Keep |
| `docs/engineering/optimization-changelog.md` | 71 | Changelog | Keep |
| `docs/design/dark-luxury/09-pages.md` | 338, 377, 428, 430, 487, 488, 645, 828 | Historical design notes | Keep |
| `docs/research/reports/frontend-audit.md` | 38, 173, 196, 199 | Historical audit | Keep |
| `docs/research-readiness/FINAL_PROJECT_STRUCTURE.md` | many | Describes the restructure itself | Keep (intentional) |
| `docs/research-readiness/RESTRUCTURING_REPORT.md` | many | Describes the restructure itself | Keep (intentional) |
| `docs/research-readiness/REPOSITORY_RESTRUCTURING_PLAN.md` | many | The plan | Keep (intentional) |

Recommendation: fix only the live guide; add a one-line "paths are as of the
date written" note to point-in-time reports rather than rewriting history.

## 4. Broken links (verified by existence check)

| Reference | Claimed target | Reality |
|---|---|---|
| `apps/web/src/components/landing/data/hero.js:25` (landing "View the evaluation results") | `docs/backend/eval_accuracy_gemma3_1b.json` | **Did not exist.** File is at `docs/engineering/benchmark-results/eval_accuracy_gemma3_1b.json`. **Fixed.** |

All other GitHub links emitted by the frontend
(`docs/evaluation/methodology.md`, `LICENSE`) resolve.

## 5. Contributor docs

`CONTRIBUTING.md` had already been corrected to
`docs/architecture/specifications.md` and `assets/brand/`. No stale paths remain
there.

## 6. Summary

- Source code: 0 stale references.
- Live documentation: 1 file to update (`docs/architecture/project-guide.md`).
- Historical records: 8 files that should keep their original paths.
- Broken user-facing links: 1 (fixed).
