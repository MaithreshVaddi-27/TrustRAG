import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import DashboardPage from './DashboardPage'

// `vi.mock` factories are hoisted above the module body, so the mocked
// services have to be created with `vi.hoisted` to be in scope inside them.
const { kbService, analysisService, claimService, conflictService, modelService } =
  vi.hoisted(() => ({
    kbService: { list: vi.fn() },
    analysisService: { list: vi.fn() },
    claimService: { list: vi.fn() },
    conflictService: { list: vi.fn() },
    modelService: { getProviders: vi.fn() },
  }))

vi.mock('@/services/api', () => ({
  kbService,
  analysisService,
  claimService,
  conflictService,
  modelService,
}))

vi.mock('@/services/auth', () => ({
  authService: { logout: vi.fn() },
}))

vi.mock('@/store/authStore', () => ({
  useAuthStore: () => ({ user: { email: 'tester@example.com', name: 'Tester' } }),
}))

vi.mock('@/hooks/useBackendHealth', () => ({
  default: () => ({ isOnline: true, isChecking: false, recheck: vi.fn() }),
}))

const KB = {
  id: 'kb1',
  name: 'Service API v3',
  description: 'Public API contract.',
  document_count: 3,
  embedding_model: 'BAAI/bge-small-en-v1.5',
}

function analysis(overrides = {}) {
  return {
    id: 'a1',
    status: 'completed',
    query: 'What is the rate limit?',
    answer: 'The API allows 600 requests per minute per tenant.',
    created_at: new Date('2026-01-01T10:00:00Z').toISOString(),
    knowledge_base_id: 'kb1',
    reliability: { score: 0.82, status: 'TRUSTED' },
    ...overrides,
  }
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, refetchInterval: false } },
  })
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <DashboardPage />
      </QueryClientProvider>
    </MemoryRouter>,
  )
}

describe('DashboardPage metrics', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    kbService.list.mockResolvedValue([KB])
    claimService.list.mockResolvedValue([])
    conflictService.list.mockResolvedValue([])
    modelService.getProviders.mockResolvedValue({
      active_provider: 'ollama',
      active_model: 'gemma3:1b',
      providers: { ollama: { connected: true, default_model: 'gemma3:1b' } },
    })
  })

  it('keeps unchecked claims separate from explicit neutral verdicts', async () => {
    analysisService.list.mockResolvedValue([analysis()])
    claimService.list.mockResolvedValue([{}, { state: 'NEUTRAL' }, { state: 'PENDING' }])
    renderPage()
    expect(await screen.findByRole('img', { name: /Neutral: 1, Unchecked: 2/ })).toBeVisible()
  })

  it('withholds totals when a feed has never loaded', async () => {
    analysisService.list.mockResolvedValue([analysis()])
    claimService.list.mockRejectedValue(new Error('Claims unavailable'))
    renderPage()
    expect(await screen.findByText('Claims unavailable')).toBeVisible()
    expect(screen.queryByLabelText('Recent workspace metrics')).toBeNull()
  })

  it('excludes malformed scores while preserving a measured zero', async () => {
    analysisService.list.mockResolvedValue([0, 80, '', false, -1, 101].map((score, i) =>
      analysis({ id: String(i), reliability: { score } }),
    ))
    renderPage()
    expect(await screen.findByText('40.0%')).toBeVisible()
    expect(screen.getByText('Based on 2 answers')).toBeVisible()
  })

  it('averages reliability over delivered answers only', async () => {
    analysisService.list.mockResolvedValue([
      analysis({ id: 'a1', reliability: { score: 0.9, status: 'TRUSTED' } }),
      analysis({ id: 'a2', reliability: { score: 0.7, status: 'UNCERTAIN' } }),
    ])

    renderPage()

    await waitFor(() => {
      expect(screen.getByText('80.0%')).toBeInTheDocument()
    })
    expect(screen.getByText(/Based on 2 answers/)).toBeInTheDocument()
  })

  it('does not average an abstention into the reliability mean', async () => {
    // An abstention scores zero because there was no answer. Averaging it in
    // would report an unreliable answer where the system reported none.
    analysisService.list.mockResolvedValue([
      analysis({
        id: 'a1',
        status: 'abstained',
        reliability: { score: 0, status: 'FAILED' },
        answer: 'I could not verify an answer from this knowledge base.',
      }),
    ])

    renderPage()

    await waitFor(() => {
      expect(screen.getByText('No verified answers yet')).toBeInTheDocument()
    })
    expect(screen.getByText('—')).toBeInTheDocument()
    expect(screen.queryByText('0.0%')).not.toBeInTheDocument()
  })

  it('counts a run that produced no answer as a run without an answer', async () => {
    analysisService.list.mockResolvedValue([
      analysis({ id: 'a1', status: 'abstained', reliability: { score: 0, status: 'FAILED' } }),
    ])

    renderPage()

    await waitFor(() => {
      expect(screen.getByText('1 without an answer')).toBeInTheDocument()
    })
    expect(screen.queryByText('No runs yet')).not.toBeInTheDocument()
  })

  it('separates abstentions from outages and hides undelivered drafts', async () => {
    analysisService.list.mockResolvedValue([
      analysis({ status: 'abstained', answer: 'Undelivered draft' }),
      analysis({ id: 'a2', status: 'outage', created_at: null }),
    ])
    renderPage()
    expect(await screen.findByText('1 run failed or encountered an outage')).toBeVisible()
    expect(screen.getByText(/CiteLatch withheld/)).toBeVisible()
    expect(screen.queryByText('Undelivered draft')).toBeNull()
    expect(screen.getByText('Time unavailable')).toBeVisible()
  })

  it('preserves technical identifiers and negative values in answer previews', async () => {
    analysisService.list.mockResolvedValue([analysis({ answer: 'min_temp = - 5' })])
    renderPage()
    expect(await screen.findByText('min_temp = - 5')).toBeVisible()
  })

  it('summarizes large conflict lists and links to the full feed', async () => {
    analysisService.list.mockResolvedValue([])
    conflictService.list.mockResolvedValue(Array.from({ length: 5 }, (_, id) => ({ id, title: 'Issue ' + id })))
    renderPage()
    expect(await screen.findByText('View all 5 recent conflicts')).toHaveAttribute('href', '/conflicts')
    expect(screen.getAllByText('Inspect conflict')).toHaveLength(3)
  })

  it.each([[0, 'Open collections', '/knowledge-bases'], [3, 'Open Playground', '/playground']])(
    'guides a workspace with %i documents to its next step', async (count, label, target) => {
      analysisService.list.mockResolvedValue([])
      kbService.list.mockResolvedValue([{ ...KB, document_count: count }])
      renderPage()
      expect(await screen.findByRole('link', { name: label })).toHaveAttribute('href', target)
      expect(screen.getByText('No recent run')).toBeVisible()
      expect(screen.queryByText('Needs attention')).toBeNull()
      expect(screen.getByText('No verified answers yet')).toBeVisible()
    },
  )

  it('lists contradicted claims and conflicts under needs attention', async () => {
    claimService.list.mockResolvedValue([
      { id: 'c1', text: 'A claim', state: 'CONTRADICTED' },
    ])
    conflictService.list.mockResolvedValue([
      { id: 'x1', title: 'Rate limits disagree', type: 'semantic', claim: '600 vs 1000' },
    ])

    renderPage()

    await waitFor(() => {
      expect(screen.getByText(/1 contradicted claim/)).toBeInTheDocument()
    })
    expect(screen.getByText('Rate limits disagree')).toBeInTheDocument()
  })

  it('names the collection each run was made against', async () => {
    analysisService.list.mockResolvedValue([analysis()])

    renderPage()

    await waitFor(() => {
      const activity = screen.getByRole('heading', { name: 'Activity' }).closest('section')
      expect(within(activity).getByText('Service API v3')).toBeInTheDocument()
    })
  })

  it('shows the primer only before the workspace has run anything', async () => {
    analysisService.list.mockResolvedValue([])
    const first = renderPage()

    await waitFor(() => {
      expect(
        screen.getByRole('heading', { name: /closed-loop reliability engine/i }),
      ).toBeInTheDocument()
    })

    first.unmount()

    analysisService.list.mockResolvedValue([analysis()])
    renderPage()

    // Wait for the run to actually load, otherwise the primer is still
    // correct because there is nothing to show yet.
    await waitFor(() => {
      expect(screen.getByText('1 answered')).toBeInTheDocument()
    })
    expect(
      screen.queryByRole('heading', { name: /closed-loop reliability engine/i }),
    ).not.toBeInTheDocument()
  })

  it('offers a way to create a collection when the workspace is empty', async () => {
    kbService.list.mockResolvedValue([])
    analysisService.list.mockResolvedValue([])

    renderPage()

    await waitFor(() => {
      expect(screen.getByText('No collections yet')).toBeInTheDocument()
    })
    expect(screen.getByRole('link', { name: /Create a collection/ })).toBeInTheDocument()
  })
})
