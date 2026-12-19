import { randomUUID } from 'node:crypto'

export function smokeAccount(suite, retry) {
  const { E2E_TEST_EMAIL: email, E2E_TEST_PASSWORD: password, GITHUB_RUN_ID, GITHUB_RUN_ATTEMPT } = process.env
  if (email && password) return { email, password, existing: true }

  // Auth, design and k6 share three registrations per hour on the CI runner.
  const run = GITHUB_RUN_ID && `${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}`
  return {
    email: `${suite}-${run || randomUUID()}@example.com`,
    password: 'TrustRagE2E!2026',
    existing: Boolean(run && retry),
  }
}
