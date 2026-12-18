import { describe, it, expect, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import DocumentTable from './DocumentTable'

const { kbService } = vi.hoisted(() => ({
  kbService: {
    listDocuments: vi.fn(),
    uploadDocument: vi.fn(),
    deleteDocument: vi.fn(),
  },
}))

vi.mock('@/services/api', () => ({ kbService }))

const KB = {
  id: 'kb1',
  name: 'Service API v3',
  description: 'Public API contract.',
}

function documentWith(status) {
  return {
    id: 'doc1',
    filename: 'notes.txt',
    file_size: 120,
    content_hash: 'a'.repeat(64),
    ingestion_status: status,
    error_message: null,
    created_at: '2026-01-02T10:00:00Z',
  }
}

function renderTable() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <DocumentTable kb={KB} pollIntervalMs={20} />
      </QueryClientProvider>
    </MemoryRouter>,
  )
}

describe('DocumentTable', () => {
  beforeEach(() => {
    vi.resetAllMocks()
  })

  it('shows a failed list separately from an empty collection and retries only the read', async () => {
    kbService.listDocuments
      .mockRejectedValueOnce(new Error('Unavailable'))
      .mockResolvedValueOnce([documentWith('completed')])

    renderTable()

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load documents')
    expect(screen.queryByText('No documents indexed yet')).not.toBeInTheDocument()
    expect(screen.queryByText('0 documents')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))

    expect(await screen.findByRole('link', { name: 'notes.txt' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(kbService.uploadDocument).not.toHaveBeenCalled()
    expect(kbService.deleteDocument).not.toHaveBeenCalled()
  })

  it('shows the empty state after a successful empty response', async () => {
    kbService.listDocuments.mockResolvedValue([])

    renderTable()

    expect(await screen.findByText('No documents indexed yet')).toBeInTheDocument()
    expect(screen.getByText('0 documents')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows measured transfer progress, then the result for a retried file without duplicating it', async () => {
    const failed = { ...documentWith('failed'), error_message: 'OCR failed.' }
    kbService.listDocuments.mockResolvedValueOnce([failed]).mockResolvedValue([documentWith('completed')])
    let accept
    kbService.uploadDocument.mockImplementation((_id, _file, report) => {
      report({ loaded: 25, total: 100 })
      return new Promise(resolve => { accept = resolve })
    })
    renderTable()
    expect(await screen.findByText(/OCR failed/)).toHaveTextContent('upload the same file again')
    fireEvent.change(screen.getByLabelText('Upload a document to Service API v3'), {
      target: { files: [new File(['hello'], 'notes.txt')] },
    })
    expect(await screen.findByRole('progressbar')).toHaveAttribute('value', '25')
    expect(screen.queryByText('Indexed')).toBeNull()
    accept(documentWith('pending'))
    expect(await screen.findByText('Indexed')).toBeVisible()
    expect(screen.getAllByText('notes.txt')).toHaveLength(1)
    expect(screen.queryByRole('progressbar')).toBeNull()
    expect(kbService.uploadDocument).toHaveBeenCalledTimes(1)
  })

  it('does not label an unknown status or an empty index as ready', async () => {
    kbService.listDocuments.mockResolvedValue([documentWith(null),
      { ...documentWith('completed'), id: 'empty', chunk_count: 0 }])
    renderTable()
    expect(await screen.findByText('Status unknown')).toBeVisible()
    expect(screen.getByText('No segments')).toBeVisible()
    expect(screen.queryByText('Indexed')).toBeNull()
  })

  it('keeps the last status visible and allows refresh after a failed read', async () => {
    kbService.listDocuments.mockResolvedValueOnce([documentWith('completed')])
      .mockRejectedValueOnce(new Error('Offline')).mockResolvedValue([documentWith('degraded')])
    renderTable()
    const refresh = await screen.findByRole('button', { name: 'Refresh document status' })
    fireEvent.click(refresh)
    expect(await screen.findByRole('alert')).toHaveTextContent('Showing the last update')
    expect(screen.getByText('Indexed')).toBeVisible()
    fireEvent.click(refresh)
    expect(await screen.findByText('Partially indexed')).toBeVisible()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('refreshes a pending document until ingestion completes', async () => {
    kbService.listDocuments
      .mockResolvedValueOnce([documentWith('pending')])
      .mockResolvedValue([documentWith('completed')])

    renderTable()

    expect(await screen.findByText('Queued')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('Indexed')).toBeInTheDocument()
    })
    expect(kbService.listDocuments.mock.calls.length).toBeGreaterThan(1)
  })

  it('shows partial indexing as a finished outcome', async () => {
    kbService.listDocuments
      .mockResolvedValueOnce([documentWith('pending')])
      .mockResolvedValue([documentWith('degraded')])

    renderTable()

    expect(await screen.findByText('Queued')).toBeInTheDocument()
    expect(await screen.findByText('Partially indexed')).toBeInTheDocument()
    expect(screen.queryByText('Indexing')).not.toBeInTheDocument()
  })

  it('stops polling when the only document is partially indexed', async () => {
    kbService.listDocuments.mockResolvedValue([documentWith('degraded')])

    renderTable()

    await screen.findByRole('link', { name: 'notes.txt' })
    const callsAfterLoad = kbService.listDocuments.mock.calls.length
    await new Promise((resolve) => setTimeout(resolve, 80))
    expect(kbService.listDocuments).toHaveBeenCalledTimes(callsAfterLoad)
  })

  it('stops polling once every document reached a terminal state', async () => {
    kbService.listDocuments.mockResolvedValue([documentWith('completed')])

    renderTable()

    expect(await screen.findByText('Indexed')).toBeInTheDocument()
    const callsAfterFirstFetch = kbService.listDocuments.mock.calls.length
    await new Promise((resolve) => setTimeout(resolve, 80))
    expect(kbService.listDocuments.mock.calls.length).toBe(callsAfterFirstFetch)
  })

  it('renders helpful duplicate guidance when upload returns 409 conflict', async () => {
    kbService.listDocuments.mockResolvedValue([documentWith('completed')])
    const dupErr = Object.assign(new Error('Duplicate content'), { status: 409 })
    kbService.uploadDocument.mockRejectedValue(dupErr)

    const { container } = renderTable()
    await screen.findByRole('link', { name: 'notes.txt' })

    const input = container.querySelector('input[type="file"]')
    const file = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    fireEvent.change(input, { target: { files: [file] } })

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/identical content already exists/i)
  })
})
