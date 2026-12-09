# Contributing to TRUSTRAG

## Development Loop

```
READ → PLAN → BUILD → VERIFY → FIX → DOCUMENT → NEXT
```

Never continue with known failures. Do not generate the whole project blindly.

## Before Contributing

1. Read `docs/architecture/specifications.md` — it is the source of truth
2. Review open ADRs in `docs/architecture/decision-log.md`
3. Check the threat model before touching security-sensitive code

## Rules

- **No model IDs in code.** All model identifiers go in `apps/api/config/models.yaml`
- **No secrets in code or YAML.** Secrets go in the single repo-root `.env` only —
  do not create `apps/api/.env` or another env file: a second file shadows the
  first (pydantic-settings gives later files precedence) and empty duplicates
  silently erase real keys
- **No invented requirements.** Only implement what the spec mandates
- **No scope creep.** See spec §34 for explicit out-of-scope items

## Repository layout & naming

```
apps/api/     FastAPI backend, models.yaml, tests, bench/eval/verify scripts
apps/web/     React frontend, e2e tests, public assets
assets/brand/        Brand kit and exported logo set (source of truth for icons)
config/       ports.yaml (single source of truth for ports)
docs/         Spec, ADRs, living engineering logs, design system
scripts/      Cross-cutting checks, setup, eval runners, server launchers
load-test/    k6 load profiles
```

- Python packages and modules: `snake_case`; React components: `PascalCase`
  filenames; everything else (scripts, docs, CSS, assets): `kebab-case`.
- One concern per directory. A test lives beside the module it covers
  (`*.test.jsx` / `test_*.py`), not in a separate top-level test tree.
- Generated output (`dist/`, `test-results/`, `__pycache__/`, caches) stays
  gitignored and out of the working tree; never commit a generated artefact.

## Setup

Follow the [README setup for your OS](README.md#installation). It creates `apps/api/.venv`, installs the pinned web dependencies, and prepares the ONNX assets. Run `doctor` from the repo root using the command under [Stack launcher and shutdown](README.md#stack-launcher-and-shutdown).

`doctor` verifies the port registry, the single repo-root `.env`, the backend
interpreter, npm and frontend dependencies, the ONNX weights and the local
service binaries. It also fails when `apps/web/.env` sets `VITE_API_URL` to a
remote origin, which bypasses the Vite dev proxy and causes CORS errors.

## Running the stack

Follow the [platform setup](README.md#installation), then start the API and web app with the [stack launcher](README.md#stack-launcher-and-shutdown) or the manual commands. The launcher can start MongoDB and opt-in Ollama. Start MLX or llama.cpp separately.

## Commands you will actually use

<!-- AUTO-GENERATED: contributing-commands -->
> Short version. The full reference with every flag lives in
> [`scripts/README.md`](scripts/README.md).

| I want to… | Run |
|---|---|
| Check that my machine is ready | `python scripts/serve.py doctor` |
| Start everything | `python scripts/serve.py serve` |
| See what is running | `python scripts/serve.py status` |
| Stop what the launcher started | `python scripts/serve.py stop` |
| Start the local model server (not Apple Silicon) | `bash scripts/servers/start_local_llm.sh` |
| Start the local model server (Apple Silicon) | `bash scripts/servers/start_mlx_server.sh` |
| Fetch the ONNX weights | `python scripts/setup/bootstrap.py` |
| Run the backend tests | `cd apps/api && .venv/bin/python -m pytest -v` |
| Run the frontend tests | `cd apps/web && npm test` |
| Lint the frontend | `cd apps/web && npm run lint` |
| Check for port drift | `python scripts/checks/apply_ports.py --check` |
| Check for new type errors | `bash scripts/checks/typecheck_ratchet.sh` |
| Run the browser smoke test | `bash scripts/checks/e2e_manual_verify.sh` |
<!-- /AUTO-GENERATED: contributing-commands -->

## Running Tests

Run backend unit tests from the repo root. They do not need a live stack.

```bash
cd apps/api
source .venv/bin/activate
python -m pytest -v
```

In PowerShell, start at the repo root:

```powershell
cd apps\api
.\.venv\Scripts\python.exe -m pytest -v
```

For frontend checks, open a new terminal at the repo root:

```bash
cd apps/web
npm test
npm run lint
npm run check:tokens
npm run build
```

Use `npm.cmd` in PowerShell if script execution is blocked. Run `npm run test:e2e` from `apps/web` with the API up; Playwright starts its own web preview.

Launcher and resilience harness tests live under `apps/api/tests/` because
that is this repository's pytest root; they cover repository-root scripts that
cannot be collected from their own directory.

## Code Style

- Python: `ruff` for linting and formatting (`ruff check app/` and `ruff format app/`)
- JavaScript: ESLint (`npm run lint`)
- Commit messages: conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`)

## Security

- All security issues → see [SECURITY.md](SECURITY.md)
- Never commit `.env`
- Run `pip-audit` before adding new Python dependencies
