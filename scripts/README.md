# CiteLatch tools

Run commands from the repository root after [installation](../README.md#installation). In the examples, `python` means `apps/api/.venv/bin/python` on macOS or Linux and `.\apps\api\.venv\Scripts\python.exe` in PowerShell. Bash scripts need a compatible shell.

## Start and stop

| Command | Behavior |
|---|---|
| `python scripts/serve.py doctor` | Check the environment, executables, model file count and ports. A stopped service can show as down before launch. |
| `python scripts/serve.py serve --skip-ollama --detach` | Launch the API and Vite in the background. The launcher can start an installed MongoDB. Omit `--skip-ollama` to allow it to start installed Ollama too. |
| `python scripts/serve.py status` | Probe services and check the processes recorded by the launcher. |
| `python scripts/serve.py stop` | Stop launcher-managed services. Stop separately launched inference servers in their own terminals. |

Use `--only backend` or `--only frontend` on `serve` to run one side. Use `--skip-deps` to leave both MongoDB and Ollama under your control. [serve.ps1](serve.ps1) forwards commands to the Python launcher on Windows.

## Models

- `python scripts/setup/bootstrap.py --verify` checks the local ONNX exports offline. For first use, `python scripts/setup/bootstrap.py --skip-discovery` prepares both weights without saving a provider snapshot. The first export needs the `local-models` dependencies and network access. `--force` rebuilds the exports.
- [ensure_onnx_models.py](setup/ensure_onnx_models.py) handles the model step. [export_bge_onnx.py](setup/export_bge_onnx.py) exports the embedding model. [setup.sh](setup/setup.sh) reports missing prerequisites.
- [Open Llama App](../README.md#open-llama-app) or [run standalone llama.cpp](../README.md#run-standalone-llamacpp) before starting the API. For multiple cached GGUF models, the [router script](servers/start_local_llm.sh) can run the standalone server. [MLX](servers/start_mlx_server.sh) is another option on Apple Silicon.

## Checks

| Command | Effect |
|---|---|
| `python scripts/checks/apply_ports.py --check` | Report drift from [ports.yaml](../config/ports.yaml). Omitting `--check` can rewrite files including the private root `.env`. |
| `python scripts/checks/check_token_drift.py` | Compare chart theme values with CSS tokens. |
| `bash scripts/checks/typecheck_ratchet.sh` | Check mypy errors against the [API ceiling](../apps/api/mypy-error-ceiling.txt). |
| `bash scripts/checks/e2e_manual_verify.sh` | Start a temporary API and Vite, then exercise the application over HTTP. Use disposable data and free ports. This can invoke the configured provider. |

For Playwright and unit tests see [Contributing](../CONTRIBUTING.md). The [CI workflow](../.github/workflows/ci.yml) defines the automated jobs.

## Evaluation and research

- [run_baseline_eval.py](eval/run_baseline_eval.py) uses a running API, a prepared knowledge base and authentication. Follow the [baseline procedure](../docs/evaluation/methodology.md). [eval_provider.sh](eval/eval_provider.sh) wraps that runner for a selected provider.
- [run_ragas_eval.py](eval/run_ragas_eval.py) is a separate judge workflow. Review its inputs, external calls and dependencies before running it.
- [freeze_manifest.py](eval/freeze_manifest.py) records revision, configuration and artifact information. Inspect generated manifests for local paths before sharing.
- [API harnesses](../apps/api/scripts/README.md) cover latency, evidence quality, answer probes, integration and resilience. Run them only against a disposable environment.
