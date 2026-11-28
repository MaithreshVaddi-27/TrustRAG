import { describe, it, expect, vi, beforeEach } from 'vitest'
import { renderHook, waitFor } from '@testing-library/react'
import { useKnowledgeBaseSelection } from './useKnowledgeBaseSelection'

vi.mock('@/services/api', () => ({
  kbService: { list: vi.fn() },
}))

import { kbService } from '@/services/api'

describe('useKnowledgeBaseSelection', () => {
  beforeEach(() => vi.clearAllMocks())

  it('loads collections and auto-selects the first one', async () => {
    kbService.list.mockResolvedValue([{ id: 'kb-1' }, { id: 'kb-2' }])
    const { result } = renderHook(() => useKnowledgeBaseSelection())

    await waitFor(() => expect(result.current.isLoading).toBe(false))
    expect(result.current.knowledgeBases).toHaveLength(2)
    await waitFor(() => expect(result.current.kbId).toBe('kb-1'))
    expect(result.current.selectedKb.id).toBe('kb-1')
  })

  it('surfaces a readable error and stays empty when listing fails', async () => {
    kbService.list.mockRejectedValue(new Error('backend offline'))
    const { result } = renderHook(() => useKnowledgeBaseSelection())

    await waitFor(() => expect(result.current.error).toBe('backend offline'))
    expect(result.current.knowledgeBases).toEqual([])
    expect(result.current.isLoading).toBe(false)
  })

  it('does not throw when the request settles after unmount', async () => {
    let resolveList
    kbService.list.mockReturnValue(new Promise((resolve) => { resolveList = resolve }))
    const { unmount } = renderHook(() => useKnowledgeBaseSelection())

    unmount()
    expect(() => resolveList([{ id: 'kb-late' }])).not.toThrow()
    await Promise.resolve()
    expect(kbService.list).toHaveBeenCalledTimes(1)
  })
})
