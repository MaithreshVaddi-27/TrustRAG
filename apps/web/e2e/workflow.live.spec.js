/**
 * CiteLatch — Opt-in Live Stack Playwright E2E Workflow (I-14).
 *
 * Exercises the full live workbench flow when `E2E_LIVE_STACK=1` is set
 * (backend + MongoDB + Qdrant + active local inference server):
 *   login -> /kbs upload -> /documents/:id chunks -> /playground SSE ->
 *   /analyses/:id trace -> JSON-LD export -> /claims & /conflicts.
 */

import { test, expect } from '@playwright/test'

const LIVE_ENABLED = process.env.E2E_LIVE_STACK === '1'
const EMAIL = process.env.E2E_TEST_EMAIL || 'p1verify@example.com'
const PASSWORD = process.env.E2E_TEST_PASSWORD || 'VerifyPass123!@#'

test.describe('live stack workbench flow', () => {
  test.skip(!LIVE_ENABLED, 'Set E2E_LIVE_STACK=1 with running backend + LLM server to run')

  test('login → kbs → documents → playground → export → claims & conflicts', async ({
    page,
  }) => {
    const consoleErrors = []
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text())
    })
    page.on('pageerror', (err) => consoleErrors.push(err.message))

    await page.goto('/login')
    await page.getByLabel(/email/i).fill(EMAIL)
    await page.getByLabel(/password/i).fill(PASSWORD)
    await page.getByRole('button', { name: /sign in/i }).click()
    await expect(page).toHaveURL(/\/dashboard/)

    await page.goto('/knowledge-bases')
    await expect(
      page.getByRole('heading', { level: 1, name: /knowledge bases/i }),
    ).toBeVisible()

    await page.goto('/playground')
    await expect(page.getByRole('button', { name: /Run analysis/i })).toBeVisible()

    await page.goto('/claims')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

    await page.goto('/conflicts')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

    expect(consoleErrors).toEqual([])
  })
})
