# CiteLatch documentation

New here? [Install CiteLatch](../README.md#installation), [start the workbench](../README.md#3-verify-and-launch) and [try two questions](../README.md#via-the-playground-ui). One question has a clear answer. The other asks for information the document leaves out.

## Run and operate the application

| I want to… | Start here |
|---|---|
| Pick a model for my machine | [Provider choices](../README.md#supported-llm-providers) and [model settings](architecture/production-config-guide.md) |
| Fix a startup or connection problem | [Troubleshooting](deployment/onboarding-troubleshooting.md) and [Gemini access](deployment/onboarding-troubleshooting.md#gemini-access) |
| Interpret activity and reliability | [Dashboard](../README.md#read-the-dashboard) and [release audit](agent-handoff/r07-release-manifest.md) |
| Understand memory use and response time | [Performance guide](deployment/performance-guide.md) and [measured provider checks](engineering/backend-model-readiness-2026-12-18.md) |
| Configure a deployment | [Environment and Compose](deployment/README.md), [deployment checklist](deployment/deployment-guide.md) and [rollback procedure](deployment/deployment-runbook.md) |
| Review a trust boundary | [Security controls](security/security-controls.md), [threat model](security/threat-model.md) and [private reporting](../SECURITY.md) |

## Change the product

- [Contributing](../CONTRIBUTING.md) covers tests and change review. The [tool guide](../scripts/README.md) explains which commands can start services or write data.
- [System architecture](architecture/architecture.md) maps the components. Follow the [project walkthrough](architecture/project-guide.md), [retrieval reference](architecture/rag-architecture.md) and [worked explanations](architecture/rag-deep-dive.md) for more detail.
- The [specification](architecture/specifications.md) describes intended behavior. Verify shipped defaults against [model policy](../apps/api/config/models.yaml), [environment settings](../.env.example) and [ports](../config/ports.yaml). The [architecture decisions](architecture/decision-log.md) explain earlier choices.
- [Design guidance](design/README.md) links the [design system](design/dark-luxury/README.md) and [web implementation notes](../apps/web/DESIGN.md).
- The [roadmap](roadmap.md) lists open work. The [engineering log](engineering/backend-changelog-and-recommendations.md) and [benchmark snapshots](engineering/benchmark-results/) preserve past observations.

## Evaluate a change

Use the [application baseline](evaluation/methodology.md) for the 27-question fixture. The [separate API harness](../apps/api/scripts/eval/README.md) uses 33 probes and different scoring. Read the [December 18 results](engineering/backend-model-readiness-2026-12-18.md) alongside the [reviewed data](engineering/benchmark-results/backend-2026-12-18.json). Retrieving a source, answering a question and citing it correctly are separate outcomes.

## Research and handoff

Start with the [handoff](agent-handoff/README.md), [decisions](agent-handoff/decision-log.md) and [execution history](agent-handoff/execution-log.md). For the research protocol, read the [experiment matrix](agent-handoff/r04-experiment-matrix.md), [experiment guide](../experiments/README.md) and [research index](research/README.md).

The [journal manuscript draft](research-paper/CiteLatch_Research_Paper.pdf) studies retry budgets and abstention. See the [source](research-paper/main.tex) and [evidence and submission checklist](research-paper/REMAINING_WORK.md).

The [readiness audits](research-readiness/) and dated reports reflect earlier revisions. Some source datasets and pilot records are private. A link in an old report can refer to a file absent from a fresh clone. Keep the original record intact and cite its revision when using its numbers.
