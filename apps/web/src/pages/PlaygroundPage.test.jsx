import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { analysisService, kbService } from '@/services/api'
import { openAnalysisStream } from '@/lib/httpClient'
import PlaygroundPage from './PlaygroundPage'

vi.mock('@/lib/httpClient', async (importOriginal) => ({
  ...await importOriginal(),
  openAnalysisStream: vi.fn(),
}))

vi.mock('@/services/api', () => ({
  kbService: { list: vi.fn().mockResolvedValue([]) },
  analysisService: { create: vi.fn(), get: vi.fn(), trace: vi.fn() },
  modelService: {
    getProviders: vi.fn().mockResolvedValue({
      active_provider: 'llama_cpp',
      active_model: 'ibm-granite/granite-4.2-3b-GGUF:Q4_K_M',
      active_embedding_provider: 'onnx',
      active_embedding_model: 'BAAI/bge-small-en-v1.5',
      providers: {
        llama_cpp: {
          connected: true,
          default_model: 'org/Picked-Model-GGUF:Q4_K_M',
          models: ['org/Picked-Model-GGUF:Q4_K_M'],
        },
      },
      embedding: {
        provider: 'onnx',
        connected: true,
        model: 'BAAI/bge-small-en-v1.5',
        dim: 384,
      },
    }),
  },
}))

vi.mock('@/services/auth', () => ({
  authService: { logout: vi.fn() },
}))

vi.mock('@/store/authStore', () => ({
  useAuthStore: () => ({ user: { email: 'tester@example.com' } }),
}))

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, refetchInterval: false } },
  })
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <PlaygroundPage />
      </QueryClientProvider>
    </MemoryRouter>
  )
}

describe('PlaygroundPage analysis observation', () => {
  const scrollDescriptor = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'scrollIntoView')
  beforeEach(() => {
    Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', { configurable: true, value: vi.fn() })
  })
  afterEach(() => {
    if (scrollDescriptor) Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', scrollDescriptor)
    else delete HTMLElement.prototype.scrollIntoView
  })

  async function renderRunnablePage() {
    localStorage.clear()
    kbService.list.mockResolvedValueOnce([{ id: 'kb', name: 'Test collection' }])
    renderPage()
    fireEvent.change(screen.getByRole('textbox', { name: 'Query or prompt input' }), {
      target: { value: 'What is the policy?' },
    })
    return waitFor(() => {
      const run = screen.getAllByRole('button', { name: 'Run analysis' }).find((button) => button.id === 'run-analysis')
      expect(run?.disabled).toBe(false)
      return run
    })
  }

  it('does not offer a retry shortcut when an accepted run may still be processing', async () => {
    const run = await renderRunnablePage()
    vi.useFakeTimers()
    try {
      analysisService.create.mockResolvedValueOnce({ id: 'a1' })
      analysisService.get.mockResolvedValue({ status: 'processing' })
      analysisService.trace.mockResolvedValue([])
      openAnalysisStream.mockResolvedValueOnce({ close: vi.fn() })
      await act(() => { fireEvent.click(run) })
      await act(() => vi.advanceTimersByTimeAsync(300_000))

      const warning = /may still be running; check Activity/
      const alert = screen.getByText(warning).closest('[role="alert"]')
      expect(within(alert).queryByRole('button', { name: 'Try again' })).toBeNull()
      fireEvent.click(within(alert).getByRole('button', { name: 'Dismiss the error' }))
      expect(screen.queryByText(warning)).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('replaces live progress with persisted progress after the stream disconnects', async () => {
    const run = await renderRunnablePage()
    analysisService.create.mockResolvedValueOnce({ id: 'a1' })
    analysisService.get.mockResolvedValue({ status: 'processing' })
    analysisService.trace.mockResolvedValue([{ event: 'fixture.persisted', data: {} }])
    openAnalysisStream.mockResolvedValueOnce({ close: vi.fn() })
    await act(() => { fireEvent.click(run) })
    const [, stream] = openAnalysisStream.mock.lastCall
    act(() => stream.onEvent({ event: 'fixture.live', data: {} }))
    expect(screen.getByText('fixture.live')).toBeTruthy()

    await act(() => { stream.onError(new Error('Stream disconnected')) })
    expect(screen.queryByText('fixture.persisted')).not.toBeNull()
    expect(screen.queryByText('fixture.live')).toBeNull()
  })

  it('still offers retry when creation is rejected', async () => {
    const run = await renderRunnablePage()
    analysisService.create.mockRejectedValueOnce(new Error('Provider unavailable'))
    fireEvent.click(run)

    const alert = (await screen.findByText('Provider unavailable')).closest('[role="alert"]')
    expect(within(alert).getByRole('button', { name: 'Try again' })).toBeTruthy()
  })
})

describe('PlaygroundPage engine selection', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('auto-selects a model the provider actually offers so runs never use DEFAULT', async () => {
    renderPage()

    await waitFor(() => {
      const raw = localStorage.getItem('trustrag.playground.engine')
      expect(raw).toBeTruthy()
      // The provider advertises exactly one model. The selected model must be
      // that one — a model the provider does not offer is rejected by the
      // server with "Model is not enabled for provider".
      expect(JSON.parse(raw).model).toBe('org/Picked-Model-GGUF:Q4_K_M')
    })

    // Top telemetry bar reflects the selection with the full id available.
    await waitFor(() => {
      const pill = document.querySelector('[title*="org/Picked-Model-GGUF:Q4_K_M"]')
      expect(pill).toBeTruthy()
    })
  })

  it('prevents submission when the API reports missing ONNX weights', async () => {
    const { modelService } = await import('@/services/api')
    modelService.getProviders.mockResolvedValueOnce({
      active_provider: 'ollama',
      providers: { ollama: { connected: true, models: ['model'] } },
      embedding: { provider: 'onnx', weights_present: false },
    })
    kbService.list.mockResolvedValueOnce([{ id: 'kb', name: 'Policies', document_count: 1 }])
    renderPage()
    expect(await screen.findByText(/ONNX embedding weights are missing/)).toBeVisible()
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'What is covered?' } })
    expect(document.getElementById('run-analysis')).toBeDisabled()
  })

  it('prefers the server active model when the provider offers it', async () => {
    const { modelService } = await import('@/services/api')
    vi.mocked(modelService.getProviders).mockResolvedValueOnce({
      active_provider: 'llama_cpp',
      active_model: 'org/Picked-Model-GGUF:Q4_K_M',
      active_embedding_provider: 'onnx',
      active_embedding_model: 'BAAI/bge-small-en-v1.5',
      providers: {
        llama_cpp: {
          connected: true,
          default_model: 'org/Other-Model-GGUF:Q4_K_M',
          models: ['org/Picked-Model-GGUF:Q4_K_M', 'org/Other-Model-GGUF:Q4_K_M'],
        },
      },
    })

    renderPage()

    await waitFor(() => {
      const raw = localStorage.getItem('trustrag.playground.engine')
      expect(raw).toBeTruthy()
      expect(JSON.parse(raw).model).toBe('org/Picked-Model-GGUF:Q4_K_M')
    })
  })

  it('distinguishes registry errors from a stopped inference server', async () => {
    // Regression: a failed /models/providers query left an empty model list
    // with no explanation. Report the failed registry request.
    const { modelService } = await import('@/services/api')
    vi.mocked(modelService.getProviders).mockRejectedValueOnce(new Error('backend down'))
    renderPage()

    await waitFor(() => {
      expect(screen.getByText('Provider registry unavailable')).toBeTruthy()
    })
  })

  it('does not call the engine offline before it has asked', async () => {
    // Regression: the panel used to treat "the registry has not arrived yet"
    // as "the registry could not be read", so a crimson alarm appeared on
    // every cold load — before a single request had failed.
    const { modelService } = await import('@/services/api')
    // Every caller of the shared query hangs, so the registry stays unknown.
    vi.mocked(modelService.getProviders).mockReturnValue(new Promise(() => {}))

    renderPage()

    await waitFor(() => {
      expect(screen.getByText('AI engine')).toBeTruthy()
    })

    expect(screen.queryByText('Inference server offline')).toBeNull()
    // The engine chip says it is still finding out, rather than pretending
    // the server is down.
    const engineChip = screen
      .getAllByRole('status')
      .find((el) => el.textContent === 'Detecting')
    expect(engineChip).toBeTruthy()
  })

  it('reports the embedding engine from the registry, not from a fixed string', async () => {
    // Regression: the panel said "ONNX runtime" and "384d · offline" in
    // hardcoded strings, whatever the registry actually said.
    const { modelService } = await import('@/services/api')
    vi.mocked(modelService.getProviders).mockResolvedValueOnce({
      active_provider: 'ollama',
      active_model: 'gemma3:1b',
      active_embedding_model: 'BAAI/bge-small-en-v1.5',
      providers: {
        ollama: {
          connected: true,
          default_model: 'gemma3:1b',
          models: ['gemma3:1b'],
        },
      },
      embedding: {
        provider: 'onnx',
        type: 'local',
        connected: true,
        model: 'BAAI/bge-small-en-v1.5',
        dim: 384,
      },
    })

    renderPage()

    await waitFor(() => {
      expect(screen.getByText('ONNX · 384d · local')).toBeTruthy()
    })
  })
})
