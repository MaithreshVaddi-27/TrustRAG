import { afterEach, expect, it, vi } from 'vitest'
import api from '@/lib/httpClient'
import { authStore } from '@/store/authStore'
import { authService } from './auth'

vi.mock('@/lib/httpClient', () => ({ default: { get: vi.fn(), post: vi.fn() } }))

const user = { id: '42', email: 'reader@example.com' }

afterEach(() => authStore.clearSession())

it('ignores a static HTML fallback and can restore a real profile afterwards', async () => {
  api.get.mockResolvedValueOnce({ data: '<html></html>' }).mockResolvedValueOnce({ data: user })
  expect(await authService.restoreSession()).toBeNull()
  expect(authStore.getState().isAuthenticated).toBe(false)
  expect(await authService.restoreSession()).toEqual(user)
  expect(authStore.getState().isAuthenticated).toBe(true)
})

it.each([{ user }, { access_token: 'token', user: {} }])('rejects incomplete login responses', async (data) => {
  api.post.mockResolvedValueOnce({ data })
  await expect(authService.login(user.email, 'example')).rejects.toThrow('API connection')
  expect(authStore.getState().isAuthenticated).toBe(false)
})

it('does not report successful registration for an HTML fallback', async () => {
  api.post.mockResolvedValueOnce({ data: '<html></html>' })
  await expect(authService.register(user.email, 'example', 'Reader')).rejects.toThrow('API connection')
})
