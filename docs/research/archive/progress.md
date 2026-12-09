# TrustRAG remediation progress

**Reporting date:** 2026-12-08. **Checkpoint:** P0 evidence recorded; P1 evaluation and P2 analysis lifecycle proposed, not implemented. See [remediation-plan.md](../planning/remediation-plan.md).

## Source and environment

- P0 source inspection was on `feature/trustrag-refined` at `64f609746c864b610b35208d3b7f2dc0b0e1617c`, with existing tracked and untracked changes. The SHA-256 of `git diff --binary HEAD --` was `344a4308265cc1c057adb21b49b3389b1f918bb0eca8d689e394d38d3d55fe33`. This was collected **after** the P0 test runs and excludes untracked files; it is not a contemporaneous test-run fingerprint.
- The 14 reviewed tracked files were checkpointed in `cab82fb71abb56b12334e71c0f45d6d3b8518716`. The checkpoint covers snapshot completion and promotion guards, OCR raster limits and image references, inference concurrency override validation, verification/abstention reporting, stream-ticket documentation, and wrapping playground prompt labels. At the post-commit check there were no staged or unstaged tracked changes. The untracked text fixture and [historical frontend audit](../reports/frontend-audit.md) were preserved and not included. Nothing was pushed.
- Lockfile Git blob IDs (not raw SHA-256 checksums), rechecked at the checkpoint: `apps/api/uv.lock` → `f47828d7509e32e286f168fd93bb2938c78b48c8`; `apps/web/package-lock.json` → `390b8d38643f8e4f342ad408d20e1844de49cd24`.
- Host: macOS 27.2.1 (`26B131`), Darwin ARM64 (`27.2.0`), 8 GiB RAM. Node `v24.22.1`, npm `12.2.3`, uv `0.11.33`. Pytest reported Python `3.12.16` and pytest `9.1.1`.

## Recorded checks

Commands were run from `apps/web`. No dependency reinstall or environment repair was performed.

| Scope | Command | Observed result |
|---|---|---|
| P0 backend regression | `uv run --directory ../api --no-sync pytest -q -p no:cacheprovider` | 935 passed, 11 warnings, 70.80 s; 82.04% coverage against the configured 78% floor (`apps/api/pyproject.toml:128–134`). |
| P0 frontend regression | `npm test`; `npm run lint` | 108 tests across 23 files in 5.12 s; lint passed. |
| P0 browser discovery | `npm run test:e2e -- --list` | Four auth/layout tests listed; none executed in this check. |
| Pre-commit backend verification | `uv run --directory ../api --no-sync pytest -q -p no:cacheprovider tests/test_analyses.py tests/test_concurrency_loops.py tests/test_lifecycle.py tests/test_ocr.py tests/test_verification.py --no-cov` | 143 passed, 6 warnings, 3.61 s. Edge cases include unverified/incomplete snapshots, oversize OCR renders, invalid concurrency overrides, and unavailable verifier results. No coverage measurement for this run. |
| Pre-commit frontend verification | `npm test`; `npm run lint` | 108 tests across 23 files in 7.69 s; lint passed. |
| Tracked whitespace | `git diff --check HEAD` before commit; `git diff --check` after commit | No diagnostics. |

**Verification: PASS WITH CAVEATS.** Some early pytest invocations were blocked before execution and do not count as runs. The successful uv runs warned of a `.venv` interpreter mismatch (3.11.15 vs. 3.12.16), and pytest loaded some modules from Homebrew site-packages. The P0 suite reported deprecation and Qdrant-client warnings; those do not establish either successful real-store connectivity or a test failure. The pre-commit checks support the reviewed tracked changes in the installed environment; neither they nor the earlier, broader P0 run certify a clean installation from the lockfiles.

## Open verification gates

| Gate | What remains unverified |
|---|---|
| Reproducible release | Clean locked installs, immutable release inputs, and a fresh production web build. `apps/web/vite.config.js:27–38,62–65` resolves `dist/_headers` independently of a CLI `--outDir`; use an isolated checkout or verify every output path before building. No existing output was overwritten. |
| Runtime and recovery | Fresh browser execution; isolated ingest → retrieve → answer → verify through an actual provider; REST/SSE reconciliation; restart and KB snapshot recovery with real stores. API liveness, storage readiness, and provider inference are separate checks. Historical browser and bundle results in `frontend-audit.md` are not current evidence. |
| Security and deployment | Effective network exposure, current scans and advisory dispositions, enforced GitHub checks, and defensive tenant-isolation coverage. Source configuration observations are not observed exposure or security sign-off. |
| Performance and platforms | Cold/warm timing by stage and outcome, tail latency, concurrency and peak memory pressure; locked install, boot, and real workflow evidence per supported macOS, Linux, and Windows configuration. |
| Evaluation and research | No new live scores, unsupported-claim rates, measured speedups, novelty finding, or benchmark gains. The existing 27 fixtures are a regression aid, not validation for broad research claims. |

No engineering release, production, security, research-methodology, or publication readiness is signed off. The two planning documents are local; neither remediation batch is authorized by the checkpoint commit.
