# TRUSTRAG Documentation Index

Welcome to the technical documentation for the TRUSTRAG AI Reliability Workbench.
This directory holds only canonical, maintained documents: the product
specification, architecture and decision records, security controls, evaluation
method, the living backend log, and the design system. Point-in-time audits,
superseded plans, archived concept boards and review reports have been removed;
their history remains in git.

> The backend audit and every change made against it live in one **living log**:
> [`engineering/backend-changelog-and-recommendations.md`](engineering/backend-changelog-and-recommendations.md).
> The JSON files under `engineering/benchmark-results/` are **frozen evidence snapshots** cited by that
> log, not disposable output. Regenerate them deliberately with the scripts in
> `apps/api/scripts/`; new local runs should stay out of the tracked tree.

---

## Running locally (all platforms)

Start the [inference server for your API host](../README.md#supported-llm-providers):
MLX on native Apple Silicon macOS, llama.cpp elsewhere. The stack launcher
starts MongoDB, the API, and Vite; it does not manage MLX or llama.cpp.

```bash
python scripts/serve.py doctor                # prerequisites and service probes
python scripts/serve.py serve --skip-ollama   # omit the flag if using local Ollama
python scripts/serve.py status
python scripts/serve.py stop                  # stops only launcher-managed services
```

See the [Windows setup](../README.md#2c-windows-powershell) and
[onboarding guide](deployment/onboarding-troubleshooting.md) for per-OS instructions.

---

## Documentation structure

```
docs/
├── README.md                          # Master index (this file)
├── roadmap.md                         # Product vision, milestones, phase tracking
├── architecture/
│   ├── specifications.md              # Full product specification (source of truth)
│   ├── project-guide.md               # Code-first walkthrough of the whole product
│   ├── rag-deep-dive.md               # Beginner-to-mentor guide to the RAG subsystem
│   ├── architecture.md                # End-to-end system design, MCP tools, LangGraph loop
│   ├── rag-architecture.md            # RAG pipeline technical reference
│   ├── decision-log.md                # ADRs D-01 onward
│   └── production-config-guide.md     # Every models.yaml key, what it does
├── deployment/
│   ├── deployment-guide.md            # Cloud production runbook
│   ├── deployment-runbook.md          # Rollback drill, health probes, common issues
│   ├── onboarding-troubleshooting.md  # Per-OS setup guide + failure table
│   ├── performance-guide.md           # Free speed/RAM tuning + MLX on Mac
│   └── README.md                      # Env vars, local/Compose setup
├── security/
│   ├── security-controls.md           # Auth, anti-IDOR, SSRF, rate limits, headers
│   └── threat-model.md                # STRIDE threat model and mitigations
├── evaluation/
│   ├── methodology.md                 # Dataset, metrics, ablation plan, run procedure
│   └── results/                       # Live eval-run JSON (gitignored, local only)
├── design/
│   ├── README.md                      # Current design decision record
│   ├── dark-luxury/                   # Canonical design system
│   ├── ui-deep-audit-2026-11-25.md    # Verification of the shipped UI
│   └── ui-deep-plan-2026-11-25.md     # Executed cleanup plan and verification
├── engineering/
│   ├── backend-changelog-and-recommendations.md  # Living engineering log
│   ├── benchmark-results/*.json       # Frozen benchmark / quality / accuracy snapshots
│   └── ...                            # Audits, second-pass reports, model comparison
├── research/                          # Audits, evaluation, planning, publication (see research/README.md)
└── research-readiness/                # Restructuring plan, execution report, structure map, project audit, stale-reference/deep-clean/remediation reports and the per-provider model benchmark
```

---

## Core sections

### Product & planning

- [**Specification**](architecture/specifications.md) — product definition, architecture,
  configuration, ingestion → recovery pipeline, API, testing and acceptance
  criteria. Read this first before contributing.
- [**Roadmap**](roadmap.md) — completed phases and prioritized upcoming work.
- [**Performance Guide**](deployment/performance-guide.md) — config-only speed/RAM wins and
  MLX local inference on Apple Silicon.
- [**Onboarding & Troubleshooting**](deployment/onboarding-troubleshooting.md) — per-OS setup,
  failure table and live verification backlog.
- [**Project Guide**](architecture/project-guide.md) — code-first walkthrough for
  someone who did not build the system.
- [**RAG Deep Dive**](architecture/rag-deep-dive.md) — beginner-to-mentor guide to
  ingestion, retrieval, generation, verification and recovery.

### Backend engineering

- [**Backend Changelog & Recommendations**](engineering/backend-changelog-and-recommendations.md)
  — the living engineering log: findings, measured before/after, accepted
  degradations, refinements and open decisions.
- **Benchmark artifacts** (`backend/*.json`) — frozen API latency, retrieval
  quality, RAG accuracy, resilience and integration snapshots cited by the log.

### Architecture

- [**System Architecture**](architecture/architecture.md) — LangGraph agent loop,
  MCP tools, hybrid retrieval, claim decomposition → NLI → verdict.
- [**RAG Reference**](architecture/rag-architecture.md) — pipeline flow, state,
  ingestion/retrieval/generation/verification internals and data stores.
- [**Decision Log**](architecture/decision-log.md) — ADRs covering providers,
  storage, ports, embeddings, NLI, reranking, chunking, recovery and security.
- [**Production Config Guide**](architecture/production-config-guide.md) — every
  `models.yaml` key, what it does, and when to change it.

### Security

- [**Security Controls**](security/security-controls.md) — auth, anti-IDOR, SSRF,
  rate limits, headers and upload scanning.
- [**Threat Model**](security/threat-model.md) — assets, STRIDE threats,
  mitigations and residual risks.

### Evaluation

- [**Methodology**](evaluation/methodology.md) — experiment configs, metrics,
  ablation plan, frozen `baseline_v1` dataset and live run procedure.

### Design

- [**Design system**](design/dark-luxury/README.md) — Obsidian / Chrome Silver /
  Laser Crimson foundations, tokens, components, patterns, accessibility, voice,
  verification and pages. The shipped implementation is
  [`apps/web/DESIGN.md`](../apps/web/DESIGN.md).
- [**UI re-deep audit**](design/ui-deep-audit-2026-11-25.md) — verification of
  the shipped UI, top findings and the full evidence register.
- [**UI re-deep plan**](design/ui-deep-plan-2026-11-25.md) — the executed
  cleanup plan, implementation log and final verification.

### Deployment

- [**Production Runbook**](deployment/deployment-guide.md) — deploy order,
  providers, CORS, smoke test and production gotchas.
- [**Deploy Reference**](deployment/README.md) — environment variables, local and
  Compose setup, health checks, re-indexing and pre-production checklist.
- [**Rollback Runbook**](deployment/deployment-runbook.md) — the rollback drill: health
  probes, step-by-step procedure, common issues and drill cadence.

---

## Verification snapshot

Measured on `feature/trustrag-refined`; full numbers and method are in the
[backend living log](engineering/backend-changelog-and-recommendations.md).

- **Backend tests**: 918 passed. Coverage 81.56 % (gate 78 %).
- **Frontend**: 108 Vitest tests across 23 files, ESLint clean, Vite build green.
- **UI**: Lighthouse desktop and mobile 100 / 100 / 100 / 100 on the landing
  page; no console errors, no overflow, no idle animations; reduced motion
  resolves to static states.
- **CI**: Ubuntu jobs plus a Windows/macOS smoke matrix, Playwright E2E and a k6
  load smoke.
- **Integration**: every frontend API call matches a backend route — 0 missing —
  verified by `apps/api/scripts/verify/validate_integration.py`.
- **Resilience**: concurrency, rate limit, provider outage and database outage
  all behave — verified by `apps/api/scripts/verify/validate_resilience.py`.
- **Stack**: Python 3.11–3.12, Node 22+, ONNX-only local model runtime.
