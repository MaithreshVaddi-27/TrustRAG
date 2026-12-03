# TRUSTRAG — repository tooling

Every script that operates on the repository as a whole lives here, grouped
by what it does.

| File / folder | What it does | Entry point |
|---|---|---|
| [`serve.py`](serve.py) | Start the whole local stack on macOS, Linux or Windows | `python scripts/serve.py serve` |
| [`serve.ps1`](serve.ps1) | Windows wrapper that finds Python and forwards to `serve.py` | `powershell -File scripts\serve.ps1 serve` |
| [`setup/`](setup/) | Prepare a machine: the ONNX bake, the export tools, the prerequisite check | `python scripts/setup/bootstrap.py` |
| [`servers/`](servers/) | Start the local inference servers | `bash scripts/servers/start_local_llm.sh` |
| [`checks/`](checks/) | Verify the repository itself: the port registry, the type ratchet, the end-to-end smoke | `python scripts/checks/apply_ports.py --check` |
| [`eval/`](eval/) | Score the models against a ground truth | `bash scripts/eval/eval_provider.sh llama_cpp` |

The backend's own harnesses — the API benchmark, the accuracy evaluation and
the integration/resilience checks — live next to the code they measure, in
[`apps/api/scripts/`](../apps/api/scripts/).

## Command reference

<!-- AUTO-GENERATED: script-reference -->
> Generated from the scripts in `scripts/` and `apps/api/scripts/`. When you add a
> flag to a script, update this table in the same commit.

### Stack and setup

| Command | What it does |
|---|---|
| `python scripts/serve.py doctor` | Check prerequisites and probe the local services. |
| `python scripts/serve.py status` | Show what the launcher is currently running. |
| `python scripts/serve.py serve` | Start the stack. `--only {all,backend,frontend}` picks a half, `--detach` runs it in the background, `--skip-deps` skips the install step, `--skip-ollama` leaves Ollama alone. |
| `python scripts/serve.py stop` | Stop only the services the launcher started. |
| `powershell -File scripts\serve.ps1 serve` | Same as `serve.py`, for a native Windows shell. |
| `python scripts/setup/bootstrap.py` | Fetch/export the ONNX weights and take a local-LLM discovery snapshot. `--verify` checks without downloading, `--force` re-exports, `--skip-discovery` skips the snapshot. |
| `python scripts/setup/ensure_onnx_models.py` | The ONNX step on its own. `--verify`, `--force`, `--docker`. |
| `python scripts/setup/export_bge_onnx.py` | Re-export the BGE embedding model to ONNX (needs the `local-models` extra, CPU only, network once). |
| `bash scripts/setup/setup.sh` | Print the copy-paste fixes for anything missing on this machine. Bash/WSL only. |

### Local inference servers

| Command | What it does |
|---|---|
| `bash scripts/servers/start_local_llm.sh` | Start llama.cpp in router mode with hardware-aware flags. `--max N` sets the max concurrent models, `--port PORT` overrides the port. |
| `bash scripts/servers/start_mlx_server.sh [MODEL]` | Start MLX on Apple Silicon. `--port PORT`, `--dry-run` prints the command, `--check` reports status only. |
| `bash apps/api/scripts/start_local_services.sh` | Backend-only path for Git Bash / WSL. Set `PYTHON=/path/to/python` to pick an interpreter. |

### Checks

| Command | What it does |
|---|---|
| `python scripts/checks/apply_ports.py --check` | Fail if the ports in the code drifted from `config/ports.yaml`. Without `--check` it syncs them. |
| `bash scripts/checks/typecheck_ratchet.sh [ceiling]` | Fail if mypy reports more errors than the ceiling in `apps/api/mypy-error-ceiling.txt`. |
| `python scripts/checks/check_token_drift.py` | Fail if the chart theme colours drifted from the CSS colour tokens. |
| `bash scripts/checks/e2e_manual_verify.sh` | Boot the API and web, walk the live flow, print PASS/FAIL per step, tear down. |

### Evaluation

| Command | What it does |
|---|---|
| `bash scripts/eval/eval_provider.sh <provider> [model] --email X --password Y --kb-id Z` | Score one provider (`ollama`, `llama_cpp`, `mlx`, `gemini`) against the frozen dataset. Each provider writes its own results file and records its own experiment. |
| `python scripts/eval/run_baseline_eval.py` | Run the frozen baseline experiment. `--kb-id` is required; also `--api-url`, `--token`, `--email`, `--password`, `--llm-model`, `--llm-provider`, `--dataset`, `--out-dir`, `--config-name`, `--judge-profile`, `--description`, `--top-k`, `--poll-interval`, `--poll-timeout`, `--delay-seconds`, `--post-experiment`. |
| `python scripts/eval/run_ragas_eval.py --out FILE` | Score with RAGAS. `--out` is required; also `--base-url`, `--model`, `--baseline-result`. |
| `bash apps/api/scripts/eval/run_matrix.sh [filter]` | Run the full accuracy matrix over every measured model configuration. Artifacts: `eval_accuracy_v2_<label>.json`. |

### Backend harnesses (`apps/api/scripts/`)

| Command | What it does |
|---|---|
| `python apps/api/scripts/bench/bench_api.py` | Measure API latency. `--base-url`, `--runs`, `--out`. |
| `python apps/api/scripts/bench/bench_pipeline.py` | Measure the full pipeline. `--runs`, `--kb-id`, `--seed`, `--user-id`, `--skip-api`. |
| `python apps/api/scripts/bench/bench_auth.py` | Shared benchmark account helper (register once, reuse, re-login when the JWT expires). |
| `python apps/api/scripts/bench/analyze_quality.py` | Score stored evidence: Recall@K, Precision@K, MRR, abstention breakdown. `--expect`, `--newest`, `--out`. |
| `python apps/api/scripts/eval/eval_accuracy.py` | Accuracy against the ground-truth probe set. `--base-url`, `--out`, `--kb-id`, `--label`, `--provider`, `--model`. |
| `python apps/api/scripts/verify/validate_integration.py` | Check that every frontend API call has a backend route and the user flow works. `--api-url`, `--frontend-url`, `--out`. |
| `python apps/api/scripts/verify/validate_resilience.py` | Exercise concurrency, rate limits and provider/database outages. `--base-url`, `--out`, `--concurrency`. |
<!-- /AUTO-GENERATED: script-reference -->

## First run

Follow the [installation guide](../README.md#installation) to create the API virtualenv, start MongoDB and inference, and export the ONNX assets. Both Bash inference launchers read config through the API virtualenv, so install it first.

The [stack launcher](../README.md#stack-launcher-and-shutdown) starts the API and Vite and can start installed MongoDB and Ollama services. It does not start or probe MLX or llama.cpp. Use `serve --skip-ollama` unless you chose local Ollama. The launcher reads ports from `config/ports.yaml` and records its processes and logs in the OS temp directory.

## The order CI goes in

```bash
python scripts/checks/apply_ports.py --check   # no port drift
bash scripts/checks/typecheck_ratchet.sh       # no new type errors
bash scripts/checks/e2e_manual_verify.sh       # browser-driven smoke
```
