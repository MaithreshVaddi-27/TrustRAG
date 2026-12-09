import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { ResultsPanel } from './ResultsPanel'
import api from '@/lib/httpClient'

vi.mock('@/lib/httpClient', () => ({
  default: { get: vi.fn() },
}))

const SAMPLE_ANALYSIS = {
  id: 'an1234567890',
  query: 'How does revocation work?',
  status: 'completed',
  answer: 'Revocation inserts the jti claim.',
  reliability: { score: 0.92, status: 'TRUSTED' },
  evidence: [],
  claims: [],
}

function Harness() {
  const [activeTab, setActiveTab] = useState('answer')
  return (
    <ResultsPanel
      analysis={SAMPLE_ANALYSIS}
      loading={false}
      activeTab={activeTab}
      setActiveTab={setActiveTab}
      currentTraceEvents={[]}
      recoveryRuns={[]}
      query={SAMPLE_ANALYSIS.query}
      enableWebSearch={false}
      selectedProvider="ollama"
      selectedModel="gemma3:1b"
      selectedEmbeddingModel="BAAI/bge-small-en-v1.5"
      analysisStatus="completed"
    />
  )
}

describe('ResultsPanel', () => {
  it('supports arrow/Home/End keyboard navigation across tabs', () => {
    render(<Harness />)
    const answerTab = screen.getByRole('tab', { name: 'Answer' })
    answerTab.focus()

    fireEvent.keyDown(answerTab, { key: 'ArrowRight' })
    const evidenceTab = screen.getByRole('tab', { name: 'Evidence' })
    expect(evidenceTab.getAttribute('aria-selected')).toBe('true')
    expect(document.activeElement).toBe(evidenceTab)

    fireEvent.keyDown(evidenceTab, { key: 'End' })
    const traceTab = screen.getByRole('tab', { name: 'Trace' })
    expect(traceTab.getAttribute('aria-selected')).toBe('true')

    fireEvent.keyDown(traceTab, { key: 'Home' })
    expect(answerTab.getAttribute('aria-selected')).toBe('true')
  })

  it('surfaces an accessible alert when dossier export fails', async () => {
    vi.mocked(api.get).mockRejectedValueOnce(new Error('Export endpoint unavailable'))
    render(<Harness />)

    fireEvent.click(screen.getAllByRole('button', { name: 'Export the verification audit report' })[0])

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Export endpoint unavailable')
    })
  })
})
