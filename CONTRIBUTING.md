# Contributing to CiteLatch

Start with the [installation guide](README.md#installation) for macOS, Linux or Windows. You can run the unit tests without starting a database, a model server or the web app. For a live change, [launch the stack](README.md#3-verify-and-launch) and try the [two example questions](README.md#via-the-playground-ui).

## Where to work

| Change | Implementation | Checks to run |
|---|---|---|
| API, retrieval or verification | [API source](apps/api/app/) | Add a regression in [API tests](apps/api/tests/). Run pytest, Ruff and the type check. |
| UI or dashboard | [Web source](apps/web/src/) | Put Vitest tests near the component. Check loading, missing data, errors and keyboard navigation. |
| Provider behavior | [Model policy](apps/api/config/models.yaml) and [provider clients](apps/api/app/llm/providers/) | Cover discovery, explicit selection and unavailable providers. Keep credentials out of fixtures. |
| Ports or startup | [Ports](config/ports.yaml) and [launchers](scripts/README.md) | Check port drift and the relevant platform commands. |
| Evaluation | [Methodology](docs/evaluation/methodology.md) and [harnesses](apps/api/scripts/README.md) | Check the input identity and scoring denominator. Preserve existing corpora and results. |

## Running tests

Use the [quality commands](README.md#testing--quality-gates) from the repository root. To run one regression, pass its path to pytest. For example, on macOS or Linux use

```bash
apps/api/.venv/bin/python -m pytest apps/api/tests/test_cookie_auth_csrf.py -q
```

On Windows PowerShell use

```powershell
.\apps\api\.venv\Scripts\python.exe -m pytest apps/api/tests/test_cookie_auth_csrf.py -q
```

For browser tests, use a disposable API and database. Run `npm --prefix apps/web run test:e2e` with the Playwright browser installed. Playwright can launch its own web preview. Use `npm.cmd` if PowerShell blocks the npm script.

## Before opening a pull request

- Explain the behavior you changed and include a small example that fails without the fix. List the checks you ran and any platform or live provider you could not test.
- Keep model defaults in the model policy and ports in the port registry. Update the relevant guide and templates alongside the change. Check the [CI workflow](.github/workflows/ci.yml) for the current jobs.
- Keep secrets in a private root `.env` or deployment environment. The checked-in API test environment contains synthetic values. Anything prefixed `VITE_` is visible to users.
- Inspect `git diff --cached` and run `git diff --cached --check`. Exclude logs, raw runs, local credentials, model files and user documents. Review any new benchmark publication separately.
- Use the [security policy](SECURITY.md) to report a vulnerability privately.
