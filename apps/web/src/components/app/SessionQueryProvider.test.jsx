import { act, renderHook } from '@testing-library/react'
import { useQueryClient } from '@tanstack/react-query'
import { afterEach, expect, it } from 'vitest'
import { authStore } from '@/store/authStore'
import SessionQueryProvider from './SessionQueryProvider'

afterEach(() => authStore.clearSession())

function signIn(id) {
  const payload = btoa(JSON.stringify({ exp: Date.now() / 1000 + 3600, sub: id }))
  act(() => authStore.setSession(`header.${payload}.signature`, { id }))
}

it('keeps old query data and late writes out of a new session', () => {
  signIn('first')
  const { result } = renderHook(useQueryClient, { wrapper: SessionQueryProvider })
  const first = result.current
  const key = ['knowledge-bases']
  first.setQueryData(key, ['first session data'])

  act(() => authStore.clearSession())
  expect(result.current.getQueryData(key)).toBeUndefined()
  signIn('second')
  first.setQueryData(key, ['late first session data'])

  expect(result.current).not.toBe(first)
  expect(result.current.getQueryData(key)).toBeUndefined()
})
