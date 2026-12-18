/**
 * CiteLatch — k6 API load smoke test (TEST-M2 / Phase 3 "Load testing in CI").
 *
 * Exercises the cheap, LLM-free hot paths so the gate stays deterministic in CI:
 *   - GET /api/v1/health            (public liveness: {status} only)
 *   - GET /api/v1/health/detailed   (authenticated: services + models)
 *   - GET /api/v1/knowledge-bases   (authenticated, MongoDB read path)
 *   - GET /api/v1/metrics           (Phase 10: public Prometheus exposition)
 *   - GET /api/v1/analyses          (Phase 10: authenticated analyses list read path)
 *
 * Auth is minted once in setup() and shared across VUs to stay well under the
 * per-IP auth rate ceiling.
 *
 * NOTE (verified live, see docs/engineering/backend-changelog-and-recommendations.md): a GLOBAL
 * rate limiter can still return HTTP 429 on protected routes (e.g.
 * /knowledge-bases, /auth/register) under synthetic 10-VU flooding, and 429 on
 * /auth/register on repeated runs. This gate does NOT hide 429s (thresholds
 * stay strict); it only avoids *self-inflicted* setup flooding. Re-use a stable
 * account + rate-limit headroom for a clean run:
 *   K6_EMAIL=... K6_PASSWORD=... k6 run load-test/smoke.js
 *
 * Run locally against a live backend:
 *   k6 run load-test/smoke.js
 *   API_BASE_URL=http://localhost:8000 k6 run load-test/smoke.js
 */

import http from 'k6/http'
import { check, sleep } from 'k6'

export const options = {
  scenarios: {
    // Short ramp suited to a CI gate: 5 → 10 → 0 VUs over ~35s.
    load: {
      executor: 'ramping-vus',
      stages: [
        { duration: '10s', target: 5 },
        { duration: '15s', target: 10 },
        { duration: '10s', target: 0 },
      ],
      gracefulRampDown: '5s',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<300', 'p(99)<500'],
    checks: ['rate>0.98'],
  },
}

const API_BASE = (__ENV.API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')

// Re-use a stable pre-created account across repeated runs when provided;
// otherwise mint a fresh random one (previous behavior).
const K6_EMAIL = __ENV.K6_EMAIL || `k6-${Date.now()}-${Math.random().toString(36).slice(2)}@example.com`
const K6_PASSWORD = __ENV.K6_PASSWORD || 'K6LoadTest123!'

function safeJson(body) {
  try {
    return JSON.parse(body)
  } catch (e) {
    return null
  }
}

export function setup() {
  const headers = { 'Content-Type': 'application/json' }
  const registerBody = JSON.stringify({ email: K6_EMAIL, password: K6_PASSWORD, full_name: 'k6 Load Test' })
  const register = http.post(`${API_BASE}/api/v1/auth/register`, registerBody, { headers })

  // register=429 means a *repeated* registration is throttled (per-IP auth
  // ceiling), NOT that authentication will fail; login below is the
  // authoritative check. Re-using K6_EMAIL/K6_PASSWORD avoids re-registering.
  const login = http.post(
    `${API_BASE}/api/v1/auth/login`,
    JSON.stringify({ email: K6_EMAIL, password: K6_PASSWORD }),
    { headers }
  )
  const token = safeJson(login.body)?.access_token
  if (!token) {
    // Fail fast: a load gate that silently runs zero requests is useless.
    throw new Error(
      `setup() could not authenticate — register=${register.status} login=${login.status}. ` +
        `Hints: register=429 => per-IP auth rate ceiling on repeated runs; ` +
        `set K6_EMAIL/K6_PASSWORD to reuse a pre-created account; ` +
        `verify MongoDB/Qdrant + GET /api/v1/health + rate-limit headroom.`
    )
  }
  return { token }
}

export default function (data) {
  const token = data?.token || ''
  const headers = { Authorization: `Bearer ${token}` }

  // Public liveness carries {status} only — services live behind auth.
  const health = http.get(`${API_BASE}/api/v1/health`)
  check(health, {
    'health returns 200': (r) => r.status === 200,
    'health reports healthy': (r) => {
      const body = JSON.parse(r.body || '{}')
      return body.status === 'ok' && body.app === 'CiteLatch'
    },
  })

  const detailed = http.get(`${API_BASE}/api/v1/health/detailed`, { headers })
  check(detailed, {
    'detailed health returns 200': (r) => r.status === 200,
    'detailed health reports services': (r) => {
      const body = JSON.parse(r.body || '{}')
      return (
        body.status === 'ok' &&
        body.services?.mongodb === 'ok' &&
        body.services?.qdrant === 'ok'
      )
    },
  })

  const kbs = http.get(`${API_BASE}/api/v1/knowledge-bases`, { headers })
  check(kbs, {
    'knowledge-bases returns 200': (r) => r.status === 200,
    // Still honestly FAILS on 429/401/non-JSON; just doesn't throw inside the
    // check or double-parse. list shape: bare array OR { items: [...] }.
    'knowledge-bases is a list': (r) => {
      if (r.status !== 200) return false
      const body = safeJson(r.body)
      if (body === null) return false
      if (Array.isArray(body)) return true
      return Array.isArray(body.items)
    },
  })

  // Phase 10: Prometheus exposition must stay cheap under load.
  const metrics = http.get(`${API_BASE}/api/v1/metrics`)
  check(metrics, {
    'metrics returns 200': (r) => r.status === 200,
    'metrics exposes http counters': (r) =>
      (r.body || '').includes('trustrag_http_requests_total'),
  })

  // Phase 10: analyses list read path (no LLM — list only, no pipeline run).
  const analyses = http.get(`${API_BASE}/api/v1/analyses`, { headers })
  check(analyses, {
    'analyses returns 200 or 404': (r) => r.status === 200 || r.status === 404,
  })

  sleep(0.1)
}