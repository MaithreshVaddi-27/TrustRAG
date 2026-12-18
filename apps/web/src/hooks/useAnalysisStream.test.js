import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { analysisService } from '@/services/api'
import { openAnalysisStream } from '@/lib/httpClient'
import { useAnalysisStream } from './useAnalysisStream'

vi.mock('@/services/api', () => ({
  analysisService: { create: vi.fn(), get: vi.fn(), detail: vi.fn(), trace: vi.fn() },
}))
vi.mock('@/lib/httpClient', () => ({ openAnalysisStream: vi.fn() }))

const params = { kbId: 'kb', query: 'What is the policy?' }

function handlers() {
  return { onEvent: vi.fn(), onComplete: vi.fn(), onError: vi.fn() }
}

describe('useAnalysisStream reconciliation', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.resetAllMocks()
    analysisService.create.mockResolvedValue({ id: 'a1' })
    analysisService.get.mockResolvedValue({ status: 'processing' })
    analysisService.detail.mockResolvedValue({ claims: [{ id: 'c1' }] })
    analysisService.trace.mockResolvedValue([])
  })

  afterEach(() => vi.useRealTimers())

  it('runs one status read at a time and reuses a terminal read', async () => {
    let resolveStatus
    analysisService.get.mockImplementation(() => new Promise((resolve) => { resolveStatus = resolve }))
    const stream = { close: vi.fn() }
    openAnalysisStream.mockResolvedValue(stream)
    const { result } = renderHook(useAnalysisStream)
    const callbacks = handlers()

    await act(() => result.current.startAnalysis(params, callbacks))
    await vi.advanceTimersByTimeAsync(8000)
    openAnalysisStream.mock.calls[0][1].onComplete()
    expect(analysisService.get).toHaveBeenCalledTimes(1)

    await act(() => resolveStatus({ id: 'a1', status: 'completed' }))
    expect(analysisService.get).toHaveBeenCalledTimes(1)
    expect(callbacks.onComplete).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
      id: 'a1', status: 'completed', claims: [{ id: 'c1' }],
      claimsUnavailable: false, evidenceUnavailable: true,
    }))
    expect(stream.close).toHaveBeenCalledTimes(1)
  })

  it('reports an observation timeout without completing a processing run', async () => {
    openAnalysisStream.mockImplementation(async (_id, sse) => {
      sse.onError(new Error('unavailable'))
      return null
    })
    const { result } = renderHook(useAnalysisStream)
    const callbacks = handlers()

    await act(() => result.current.startAnalysis(params, callbacks))
    await vi.advanceTimersByTimeAsync(300_000)

    expect(callbacks.onComplete).not.toHaveBeenCalled()
    expect(callbacks.onError).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
      message: expect.stringContaining('may still be running'),
    }))
    expect(analysisService.detail).not.toHaveBeenCalled()
    const reads = analysisService.get.mock.calls.length
    await vi.advanceTimersByTimeAsync(10000)
    expect(analysisService.get).toHaveBeenCalledTimes(reads)
  })

  it('ignores a terminal result from a replaced run', async () => {
    let resolveOldStatus
    analysisService.get.mockImplementation((id) => id === 'a1'
      ? new Promise((resolve) => { resolveOldStatus = resolve })
      : Promise.resolve({ id, status: 'abstained' }))
    analysisService.create.mockResolvedValueOnce({ id: 'a1' }).mockResolvedValueOnce({ id: 'a2' })
    openAnalysisStream.mockResolvedValue({ close: vi.fn() })
    const { result } = renderHook(useAnalysisStream)
    const oldRun = handlers()
    const newRun = handlers()

    await act(() => result.current.startAnalysis(params, oldRun))
    await vi.advanceTimersByTimeAsync(2000)
    act(() => result.current.cleanup())
    await act(() => result.current.startAnalysis(params, newRun))
    await act(() => resolveOldStatus({ id: 'a1', status: 'completed' }))
    await vi.advanceTimersByTimeAsync(2000)

    expect(oldRun.onComplete).not.toHaveBeenCalled()
    expect(analysisService.detail).toHaveBeenCalledExactlyOnceWith('a2')
    expect(newRun.onComplete).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: 'a2' }))
  })
})
