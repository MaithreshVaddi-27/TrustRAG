# Deployment runbook

This runbook covers the deployment rollback drill for TrustRAG. It is a
procedure, not a record of a completed drill: no staging rollback was executed
during the November 2026 audit.

For the full first-time deploy (Atlas, Qdrant, Render, Cloudflare), see
[`deployment/DEPLOYMENT_GUIDE.md`](deployment/DEPLOYMENT_GUIDE.md). For
environment variables and local/Compose setup, see
[`deployment/README.md`](deployment/README.md). This page is only about what to
do when a release goes wrong.

## Preconditions

- A release is deployed as an immutable image tag (for example `trustrag-api:1.2.3`).
- The previous known-good tag is recorded in the deployment log.
- Database migrations are expand-only or have a tested contract-down path.
- The model cache volume is independent of the image, so rolling back code does
  not roll back the ONNX weights.

## Health checks

| Endpoint | Auth | Use it for |
|---|---|---|
| `GET /api/v1/health` | No | Load balancers and Docker healthchecks. **Always returns HTTP 200** — read the `status` field (`ok` / `degraded`) in the body, not the status code. |
| `GET /api/v1/health/ready` | No | The real go/no-go gate. Returns 503 when MongoDB or Qdrant is degraded. |
| `GET /api/v1/health/detailed` | Bearer token | Post-deploy triage: services, active models, hardware profile, NLI counters. |
| `GET /api/v1/metrics` | No | Prometheus exposition for dashboards and alerting. |

## Rollback procedure

1. Freeze writes: stop the job worker / analysis intake, or enable maintenance
   mode. Do not roll back while an analysis is mid-pipeline.
2. Record the failing release tag, the request IDs (`X-Request-ID`) and the
   first error timestamp. Logs are structured; correlate on `request_id`.
3. Redeploy the previous image tag. Do not rebuild: use the exact digest that
   was previously verified.
4. Probe readiness before restoring traffic:

   ```bash
   curl -fsS http://localhost:8000/api/v1/health
   curl -fsS -o /dev/null -w '%{http_code}\n' http://localhost:8000/api/v1/health/ready
   ```

   `/health/ready` must return 200. A 503 means MongoDB or Qdrant is degraded;
   do not proceed.

5. Re-enable intake and replay one known query against a known document. The
   expected result is a completed analysis whose evidence item has
   `integrity_status: VERIFIED` (the SHA-256 audit passed) and whose claim
   verdict is `SUPPORTED` (the retrieved evidence backs the claim). `VERIFIED`
   and `SUPPORTED` are two different fields — do not expect one to stand in
   for the other.
6. Confirm the rollback in the deployment log with the old tag, the new tag,
   the operator and the verification result.

## Common issues during a rollback

| Symptom | Cause | Fix |
|---|---|---|
| `/health/ready` returns 503 right after redeploy | Atlas M0 auto-paused, or Qdrant Cloud is unreachable | The API retries MongoDB with backoff. Wait for the cluster to wake, then re-probe. A persistent 503 is a storage problem, not a rollback problem. |
| Frontend loads but every call fails with a CORS error | `CORS_ORIGINS` does not match the live frontend origin | Set `CORS_ORIGINS` to the exact origin (scheme + host + port) and redeploy. |
| Backend boots but every analysis fails at the provider step | The local LLM server is not running next to the new instance | The stack launcher does not manage MLX or llama.cpp. Start the server yourself. |
| Analyses return 429 `RATE_LIMITED` | The global guard is 240 requests/minute per client per route | Expected behaviour. Wait for the window to roll over, or raise `RATE_LIMIT_PER_MINUTE` for a measured run. |
| Embeddings fail with "ONNX model not found" | The model cache volume was not mounted into the new container | Mount `apps/api/.model_cache` read-only, or run `python scripts/setup/bootstrap.py` on the host. |

## Drill cadence

Run this procedure against staging before each public release and once per
quarter on production. A rollback that has never been executed is not a
rollback plan.
