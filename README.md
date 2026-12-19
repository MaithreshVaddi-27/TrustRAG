# CiteLatch: Claim-Level Verification and Selective Abstention in Local Retrieval-Augmented Generation

Ask a question about your documents, then see which passages support each claim. CiteLatch retrieves evidence, checks the answer against it, and can retry or abstain when support is weak. The workbench shows the passages a model used, any citations it returned and the checks behind the verdict.

[Install locally](#installation) · [Choose a model](#supported-llm-providers) · [Try your first question](#usage) · [Review model checks](docs/engineering/backend-model-readiness-2026-12-18.md)

[MIT license](LICENSE) · Python 3.11 or 3.12 · Node.js 22+ · MongoDB 7+

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [OS Compatibility](#os-compatibility)
- [Installation](#installation)
  - [Prepare the project](#1-prepare-the-project)
  - [Configure local inference](#2-configure-local-inference)
  - [Verify and launch](#3-verify-and-launch)
  - [Docker Compose](#docker-compose)
- [Configuration](#configuration)
- [Supported LLM Providers](#supported-llm-providers)
- [Usage](#usage)
- [API Reference](#api-reference)
- [Testing & Quality Gates](#testing--quality-gates)
- [Security](#security)
- [Documentation](#documentation)

---

## Overview

A fluent answer can still misrepresent its sources. CiteLatch makes the evidence and the checks visible at each step.

```text
Query → Route → Retrieve (hybrid) → Generate (grounded) → Decompose
      → Verify (NLI) → Audit (SHA-256) → Recover or Answer / Abstain
```

For example, a leave policy may specify an annual allowance but say nothing about carrying it over. Ask about both. Compare the answer, the retrieved text and the individual claim checks. If support is missing, look for a refusal or an abstention. A confident answer can still be wrong.

Local inference, ONNX embeddings, embedded Qdrant and MongoDB run without cloud API keys. First-time setup needs network access for packages and models. Web search and cloud generation are optional.

**What the checks mean.** A matching hash shows the retrieved text matches the stored record. It cannot establish that the source is true. The default verifier can share the generator's model. Treat reliability scores as diagnostic signals and inspect the cited passages before relying on an answer.

---

## Features

- **Search your documents.** Upload PDF, DOCX, TXT, Markdown, CSV, JSON or HTML. The pipeline combines local ONNX embeddings and keyword search. You can enable a separate cross-encoder to reorder results.
- **Inspect a decision.** Follow the live trace, review evidence and see which claims the verifier marked supported, contradicted or neutral. Recovery can retry up to twice by default.
- **Compare runs.** Inspect provider and model settings, evidence and timing. Use a versioned fixture when comparing changes.
- **Integrate with other tools.** Use the [HTTP API](#api-reference) or the [MCP server over standard input and output](apps/api/app/mcp/server.py).

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Frontend** | React 18, Vite 6, Tailwind CSS 3, TanStack Query 5, React Router 7 |
| **Backend** | FastAPI, Python 3.11–3.12, Pydantic v2, LangGraph, LangChain |
| **LLM** | [Llama App](https://llama.app/) · [llama.cpp](#run-standalone-llamacpp) · MLX on Apple Silicon · Ollama · Gemini (`cloud` extra) |
| **Embeddings & Reranker** | `BAAI/bge-small-en-v1.5` & `ms-marco-MiniLM-L-6-v2` via ONNX Runtime (torch-free) |
| **Storage** | Qdrant (embedded `local` or server) + MongoDB 7+ (async `motor`) |
| **Quality Gates** | Ruff, mypy ratchet, pytest, ESLint, Vitest, Playwright, k6, token-drift & port-sync checks |

---

## Project Structure

| Where | What to look for |
|---|---|
| [API](apps/api/app/) | Request handlers, authentication, document ingestion, retrieval and verification |
| [Web](apps/web/src/) | Playground, knowledge bases, evidence views and dashboard |
| [Model settings](apps/api/config/models.yaml) and [ports](config/ports.yaml) | Provider defaults, recovery limits and service addresses |
| [Scripts](scripts/README.md) | Launchers, model setup and checks |
| [Evaluation](docs/evaluation/methodology.md) | Reproducible application fixtures and scoring rules |
| [Experiments](experiments/README.md) | Research protocols, scripts and retained results |
| [Documentation](docs/README.md) | Operating guides, design decisions and evidence |

ONNX exports live in `apps/api/.model_cache/`. Your inference server manages its own language models. Keep weights, secrets and private documents out of Git.

---

## OS Compatibility

| Environment | Shell | How to open Llama |
|---|---|---|
| macOS 14+ on Apple Silicon | zsh or Bash | Open **Llama** from Applications or run `open -a "Llama"`. Look for its menu bar icon. |
| Windows 11 x64 | PowerShell | Open **Start**, search for **Llama** and launch it. Look for its icon in the system tray. |
| Linux | Bash | Follow the [Llama command-line installation](https://llama.app/) or use Ollama. |
| WSL2 | Bash | Run the Linux setup inside WSL. Use an endpoint reachable from that environment. |

The [official Llama site](https://llama.app/) lists the desktop app for Mac and Windows 11. On Windows 10 use a compatible provider such as Ollama. CiteLatch’s PowerShell setup works without virtual environment activation.

The local setup was checked on Apple Silicon. The [CI workflow](.github/workflows/ci.yml) covers Linux tests and macOS and Windows smoke checks. Live inference and acceleration depend on your hardware. The [locked PyTorch build](apps/api/uv.lock) has no Intel Mac wheel. Use a compatible Linux environment for export on Intel Macs.

## Installation

Install Git, [uv](https://docs.astral.sh/uv/), [Node.js 22+](https://nodejs.org/) with npm, and [MongoDB Community](https://www.mongodb.com/docs/manual/installation/) 7 or later. The API supports Python 3.11 and 3.12. The commands below let uv provision Python 3.12. On an 8 GB machine, run one inference server at a time.

### 1. Prepare the project

For a new checkout, use the CiteLatch feature branch. If you already have the repository, skip the clone. Run all remaining commands from the repository root.

```console
git clone --branch feature/citelatch-rebrand https://github.com/MaithreshVaddi-27/Citelatch.git CiteLatch
cd CiteLatch
```

Install the locked API dependencies, test tools and model export packages. This command works in Bash, zsh and PowerShell.

```console
uv sync --project apps/api --frozen --python 3.12 --extra dev --extra local-models
```

Install the frontend and prepare the root `.env`. Choose the block for your shell. Each preserves an existing file.

**macOS, Linux and WSL2**

```bash
npm --prefix apps/web ci
[ -f .env ] || (umask 077 && cp .env.example .env)
apps/api/.venv/bin/python -c "import secrets; print(secrets.token_hex(64))"
```

**Windows PowerShell**

```powershell
npm.cmd --prefix apps/web ci
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\apps\api\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(64))"
```

For a new installation, paste the generated value into `JWT_SECRET` in the **root** `.env`. Keep it private. Leave an existing secret unchanged to preserve active sessions. The template uses MongoDB on port 27017 and embedded Qdrant. The launcher can start a local `mongod` on PATH. Otherwise start MongoDB separately before running the checks.

### 2. Configure local inference

Choose [Llama App](#open-llama-app) for a desktop model manager or [standalone llama.cpp](#run-standalone-llamacpp) for a GGUF file you manage yourself. Both use the same CiteLatch provider. Run only one on port 9931.

#### Open Llama App

1. Install [Llama App](https://llama.app/) if needed. On Windows 11, open **Llama** from the Start menu. On macOS, open it in Applications or use this Terminal command.

   ```bash
   open -a "Llama"
   ```

2. Use the menu bar or system tray to choose an installed chat model. If the list is empty, install one that fits your machine. For a 3B model, try SmolLM3 3B in Q4_K_M. Keep Llama open while you use CiteLatch.

On Linux, follow the [Llama CLI instructions](https://llama.app/). Once Llama is running, skip to [Connect CiteLatch](#connect-citelatch).

#### Run standalone llama.cpp

Install [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) and put the directory containing `llama-server` on your PATH. Quit Llama App if it is using port 9931. Replace the example path with your GGUF chat model and leave this terminal open.

```sh
llama-server --model "path/to/model.gguf" --alias local-model --host 127.0.0.1 --port 9931 --ctx-size 4096 --parallel 1
```

In Windows PowerShell, use `llama-server.exe` and a Windows file path. The [server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) above serve one request at a time under the model ID `local-model`.

#### Connect CiteLatch

1. Check the [local model list](http://127.0.0.1:9931/v1/models) for a model ID. If you chose another port, change it in the link and the setting below. For Docker or WSL, check that the API can reach the server from its own environment.
2. Set these entries once in the private root `.env`. This selects the same provider on every platform, including Apple Silicon.

   ```dotenv
   AI_PROVIDER=llama_cpp
   LLAMACPP_BASE_URL=http://127.0.0.1:9931/v1
   ```

3. Leave `LLAMACPP_MODEL` unset for discovery or pin an exact ID from the list. For the standalone command above, use `LLAMACPP_MODEL=local-model`. Clear or update that override when switching servers.
4. [Start CiteLatch](#3-verify-and-launch) or restart the API. In **Playground**, select **llama.cpp** for either setup and choose the model. The first request may take longer while the model loads.

#### Other providers

Choose one provider at a time on a machine with limited memory. If switching away from `llama_cpp`, remove or replace its `AI_PROVIDER` setting and restart the API.

**MLX on Apple Silicon** uses port 8080. Leave `AI_PROVIDER` unset and install MLX separately from the locked API environment. Run these in a second terminal at the repo root.

```bash
uv tool install --python 3.12 mlx-lm
./scripts/servers/start_mlx_server.sh
```

**Ollama** uses port 11434. Start Ollama and set `AI_PROVIDER=ollama`. Use `ollama list` to check installed models. For the tested 3B setup, run `ollama pull granite4.2:3b` if it is missing. Set `OLLAMA_MODEL` only to pin a specific installed tag.

### 3. Verify and launch

Bootstrap downloads and exports the embedding and reranking models on first use. Subsequent runs check the cached models. Stop if a command fails.

Start your chosen local model server before the API. The launcher leaves Llama App and standalone llama.cpp under your control.

**macOS, Linux and WSL2**

```bash
apps/api/.venv/bin/python scripts/setup/bootstrap.py --skip-discovery
apps/api/.venv/bin/python scripts/serve.py doctor
apps/api/.venv/bin/python scripts/serve.py serve --skip-ollama --detach
apps/api/.venv/bin/python scripts/serve.py status
```

**Windows PowerShell**

```powershell
.\apps\api\.venv\Scripts\python.exe scripts\setup\bootstrap.py --skip-discovery
.\apps\api\.venv\Scripts\python.exe scripts\serve.py doctor
.\apps\api\.venv\Scripts\python.exe scripts\serve.py serve --skip-ollama --detach
.\apps\api\.venv\Scripts\python.exe scripts\serve.py status
```

Open the [workbench](http://localhost:5173) and check [API readiness](http://localhost:8000/api/v1/health/ready). To stop the services started by the launcher, repeat the last command with `stop` in place of `status`. To stop inference separately, choose **Quit** in Llama App or press **Ctrl+C** in the standalone server terminal.

| Symptom | What to check |
|---|---|
| `doctor` shows `DOWN` before launch | A stopped service can be expected. Resolve prerequisite rows marked `FAIL`. Ollama can stay down when using MLX, Llama App or standalone llama.cpp. |
| Model list is empty or chat fails | Check the selected provider, port, `/v1` suffix and exact model ID. Shell variables take precedence over `.env`. Restart the API after changes. |
| An ONNX model is missing or invalid | Run the bootstrap command with `--verify` for an offline check. Use `--force` only when you intend to rebuild cached exports. |
| UI reports the API is offline | Check API readiness, then leave `VITE_API_URL` empty in `apps/web/.env` so Vite proxies requests. |

### Docker Compose

The optional [Compose deployment](docker-compose.yml) runs the API and web app with host-exported ONNX weights and persistent embedded Qdrant. It expects MongoDB and inference to be reachable from the containers. Check `DOCKER_MONGODB_URI` and the provider URL first. A container's loopback address points to the container itself. Keep private services off public interfaces.

```console
docker compose up -d --build
docker compose ps
```

Stop the containers with `docker compose down`.

---

## Configuration

Start with the private root `.env`. Shell variables override matching entries. Restart the API after changing them. The [model configuration](apps/api/config/models.yaml) controls model preferences, context limits and verification. The [port registry](config/ports.yaml) defines the default service ports.

| Setting | Local setup |
|---|---|
| `JWT_SECRET`, `MONGODB_URI` | Required. Generate a random secret of at least 32 characters and use a reachable MongoDB instance. |
| `MONGODB_DATABASE`, `QDRANT_URL` | The template uses `trustrag_db` and `local` for persistent embedded vectors. Embedded mode needs no Qdrant port. |
| `CORS_ORIGINS` | The template allows the Vite origin `http://localhost:5173`. |
| `AI_PROVIDER` | Set `llama_cpp` for Llama App or standalone llama.cpp. Leave unset for platform selection. |
| `RERANKER_ENABLED` | Off by default. Set to `true` to add cross-encoder reranking after retrieval. Embeddings always use ONNX. |
| `TRUSTRAG_TRACING` | External tracing is off by default. |

See the [API environment template](.env.example) and [browser configuration](apps/web/.env.example). Keep provider credentials in the private root `.env`.

### Optional Gemini and web search

After the base installation, add the locked cloud dependencies from the repository root. This preserves installed extras on macOS, Linux and Windows.

```console
uv sync --project apps/api --frozen --inexact --extra cloud
```

1. Set `GEMINI_API_KEY` for Gemini or `TAVILY_API_KEY` for optional search. Restart the API.
2. In **Playground**, select **Gemini** and click **Check Gemini access**. The check requests metadata for the server’s default Gemini model. It sends no document or prompt. **Key configured** only means the server has a key.
3. Confirm the model selection before running an analysis. Gemini receives your query and retrieved passages. Web search can send search terms to Tavily. Provider quotas and charges may apply.

A successful access check cannot confirm generation quota or access to a different model. See [Gemini troubleshooting](docs/deployment/onboarding-troubleshooting.md#gemini-access).

---

## Supported LLM Providers

With the provider unset, the API selects **MLX** on native Apple Silicon macOS and the **llama_cpp** provider elsewhere. Run only one local inference server at a time on shared-memory hosts.

| Provider | Default / Supported Models | Port | Notes |
|----------|----------------------------|------|-------|
| **mlx** | `mlx-community/Llama-3.2-3B-Instruct-4bit` (default), `mlx-community/Qwen3.5-2B-MLX-4bit` | `8080` | Apple Silicon only. The Qwen checks used Llama 3.2 3B as verifier. |
| **Llama App / llama.cpp** (`llama_cpp`) | Discovery prefers LFM2.5 2.6B, then SmolLM3 3B, under the Q4_K_M aliases in `models.yaml`. The configured fallback is LFM2.5 1.2B. | `9931` | Default outside Apple Silicon. Use `LLAMACPP_MODEL` to pin the exact served model ID. |
| **ollama** | `granite4.2:3b` when discovered, `gemma3:1b` fallback | `11434` | Set `AI_PROVIDER=ollama`. The `qwen3:1.7b` model requires `DEEP_REASONING_MODE=true`. |
| **gemini** | `gemini-3.5-flash-lite` (interactive default), `gemini-4-hydrogen` | — | Opt-in (`[cloud]` extra + `GEMINI_API_KEY`). Set `GEMINI_MODEL` to override the default. |

Explicit requests and provider-specific model settings take precedence over discovery. A single discovered local model can serve as the default. Model availability and access vary by host and account.

Small local models use compact prompts and separate claim extraction and verification. Local context windows below 8,192 tokens use the lean limits of five claims and three chunks. Larger windows and Gemini allow eight of each. Embeddings use local ONNX BGE for every generation provider.

On one 8 GB Apple M2, Llama 3.2 3B via MLX had the lowest observed median time (3.1 s) across three synthetic returns questions. Granite via Ollama took 6.1 s and Gemini Flash-Lite took 4.1 s. The [model checks](docs/engineering/backend-model-readiness-2026-12-18.md) include failures, retries and the limits of this small comparison.

---

## Usage

### Read the dashboard

The dashboard shows recent API results. While the page is active, runs refresh every 5 seconds, claims and conflicts every 15 seconds, and knowledge bases every 30 seconds. **Pause** stops polling. The sync time reflects the oldest feed. **Incomplete** flags failed requests.

Mean reliability includes completed answers with valid scores. Abstentions are counted separately. **Unchecked** includes claims without a recognized verdict. Review the cited passages before relying on a score.

### Via the Playground UI

1. Open the [workbench](http://localhost:5173), create an account and add a knowledge base under **Knowledge Bases**.
2. Save the following line as `office.txt`, upload it and wait for **Indexed**.

   > The North Street office opens at 09:00 on weekdays and closes at 17:00.

3. In **Playground**, select that knowledge base and a running model. Leave web search off. Ask “When does the North Street office open on weekdays?” Check that the answer says 09:00 and that the evidence contains the sentence above.
4. Ask “What is the office postal code?” The document gives no postal code. A refusal or `ABSTAINED` is appropriate. If a run invents a code, save its trace for diagnosis. See the [release audit](docs/agent-handoff/r07-release-manifest.md).

### End-to-end via API

In development, open [Swagger UI](http://localhost:8000/docs) for the request and response schemas. Use a disposable local account. `POST /api/v1/auth/login` accepts JSON with `email` and `password` and returns `access_token`. API clients can send that token as a bearer credential. Keep it out of shell history, screenshots and bug reports.

For a disposable local test only, the following Bash example registers an account, signs in and requests the provider list. Registration returns the user profile. Only login returns a token. Skip the registration call if the account already exists. Never reuse this example password.

```bash
curl -fsS http://localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"Str0ng!Passphrase2026","full_name":"You"}'

TOKEN=$(curl -fsS http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"Str0ng!Passphrase2026"}' \
  | python3 -c "import json, sys; print(json.load(sys.stdin)['access_token'])")

curl -fsS http://localhost:8000/api/v1/models/providers \
  -H "Authorization: Bearer $TOKEN"
```

1. Check `GET /api/v1/models/providers` and `GET /api/v1/knowledge-bases`. Copy the model and knowledge base IDs for the indexed example.
2. Submit `knowledge_base_id` and `query` to `POST /api/v1/analyses`. Include `llm_provider` and `llm_model` to pin your selection. Poll `GET /api/v1/analyses/{id}` until the analysis ends.
3. Inspect `/claims`, `/evidence` and `/trace` under that analysis ID. A successful HTTP request alone tells you nothing about answer quality.

## API Reference

Development only · <http://localhost:8000/docs> · ReDoc: <http://localhost:8000/redoc>.

- **Auth:** `POST /api/v1/auth/{register,login,logout}` · `GET /api/v1/auth/me`
- **Knowledge Bases:** `POST/GET /api/v1/knowledge-bases` · `GET/DELETE /api/v1/knowledge-bases/{id}` · `GET/POST …/{id}/documents` · `POST …/{id}/snapshots` · `POST …/{id}/rollback/{snapshot_id}`
- **Analyses:** `POST/GET /api/v1/analyses` · `GET …/{id}` · `GET …/{id}/{claims,evidence,trace,detail,export}` · `POST …/{id}/stream-ticket` · `GET …/{id}/stream` (SSE)
- **Documents & Evidence:** `GET/DELETE /api/v1/documents/{id}` · `GET …/{id}/chunks` · `GET /api/v1/{evidence,claims,conflicts}`
- **Ops:** `GET /api/v1/health{,/ready,/detailed}` · `GET /api/v1/metrics` · `GET /api/v1/models/{providers,hardware}` · `POST /api/v1/models/gemini/check` · `POST /api/v1/models/memory/trim`
- **Internal (service-token gated):** `POST /api/v1/internal/{tokens,ingest/document,search,verify/claims}` · `GET /api/v1/internal/status`

---

## Testing & Quality Gates

Run from the repository root. In PowerShell, use `.\apps\api\.venv\Scripts\python.exe` for the Python executable and `npm.cmd` for npm.

```bash
apps/api/.venv/bin/python -m pytest apps/api/tests -q
apps/api/.venv/bin/python -m ruff check apps/api/app apps/api/tests apps/api/scripts scripts
apps/api/.venv/bin/python scripts/checks/apply_ports.py --check
npm --prefix apps/web test
npm --prefix apps/web run lint
apps/api/.venv/bin/python scripts/checks/check_token_drift.py
npm --prefix apps/web run build
```

For type checking, run `bash scripts/checks/typecheck_ratchet.sh` on macOS or Linux. On Windows, run `.\apps\api\.venv\Scripts\python.exe -m mypy --config-file apps/api/pyproject.toml apps/api/app`. The browser and load tests require a running stack. See [scripts](scripts/README.md) for details.

### Evaluate a running backend

Follow the [baseline procedure](docs/evaluation/methodology.md) with all seven fixture files in a fresh knowledge base. The runner checks uploaded hashes and versions before the 27 questions. Raw reports stay local in `docs/evaluation/results/`.

In the [December 18 runs](docs/engineering/backend-model-readiness-2026-12-18.md), MLX Llama matched 20 of 27 expected answer or abstention outcomes. Recall@8 was 95.8% across 24 eligible queries. Seven answerable questions ended in abstention. Neither metric measures factual accuracy, and citation correctness was unscored.

---

## Security

Browser sessions use an HTTP-only access cookie and a CSRF check on cookie-authenticated writes. API clients can use bearer tokens. Protect the root `.env`, keep local services on loopback and review data sharing before enabling Gemini, web search or external tracing.

See [private reporting](SECURITY.md), [security controls](docs/security/security-controls.md) and the [threat model](docs/security/threat-model.md).

## Documentation

Start with the [documentation index](docs/README.md) or [contributor guide](CONTRIBUTING.md). For release planning, read the [roadmap](docs/roadmap.md) and [research decisions](docs/agent-handoff/decision-log.md).

The [research draft](docs/research-paper/CiteLatch_Research_Paper.pdf) examines when retries change the decision to answer. The [evidence checklist](docs/research-paper/REMAINING_WORK.md) describes the limits of the pilots and the work needed before submission.
