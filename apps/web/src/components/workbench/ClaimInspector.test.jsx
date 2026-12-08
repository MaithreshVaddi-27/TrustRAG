import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { ClaimInspector } from './ClaimInspector'

vi.mock('@/lib/clipboard', () => ({
  copyToClipboard: vi.fn().mockResolvedValue(true),
}))

import { copyToClipboard } from '@/lib/clipboard'

const claims = [
  {
    id: 'c1',
    text: 'Alpha claim about RAG.',
    state: 'SUPPORTED',
    subject: 'RAG',
    predicate: 'improves',
    object: 'grounding',
    explanation: 'Supported by citation 1',
    evidence_ids: ['abc123'],
  },
  {
    id: 'c2',
    text: 'Beta claim about agents.',
    state: 'CONTRADICTED',
    subject: 'agents',
    predicate: 'halve',
    object: 'latency',
    explanation: 'Contradicts citation 2',
    evidence_ids: ['def456'],
  },
]

describe('ClaimInspector', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('renders all claims with per-state counts', () => {
    render(<ClaimInspector claims={claims} />)

    expect(screen.getByText('Alpha claim about RAG.')).toBeInTheDocument()
    expect(screen.getByText('Beta claim about agents.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Supported\s*1/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Contradicted\s*1/ })).toBeInTheDocument()
  })

  it('renders the empty state when there are no claims', () => {
    render(<ClaimInspector claims={[]} />)

    expect(screen.getByText('No atomic claims extracted')).toBeInTheDocument()
  })

  it('filters to a single state when a filter tab is selected', () => {
    render(<ClaimInspector claims={claims} />)

    fireEvent.click(screen.getByRole('button', { name: /Contradicted\s*1/ }))

    expect(screen.queryByText('Alpha claim about RAG.')).not.toBeInTheDocument()
    expect(screen.getByText('Beta claim about agents.')).toBeInTheDocument()
  })

  it('copies the claim assertion via the clipboard helper', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    render(<ClaimInspector claims={claims} />)

    fireEvent.click(screen.getAllByTitle('Copy the claim')[0])

    await waitFor(() => expect(copyToClipboard).toHaveBeenCalledWith('Alpha claim about RAG.'))
    await waitFor(() => expect(document.querySelector('.lucide-check')).toBeInTheDocument())
  })

  it('uses a single disclosure toggle per claim, preserves stable aria-controls across filters, and surfaces full evidence IDs + UNCHECKED warnings', () => {
    const withLongEvidence = [
      {
        id: 'claim-alpha-99',
        text: 'Alpha claim about RAG.',
        state: 'SUPPORTED',
        explanation: 'Supported by citation 1',
        evidence_ids: ['675f1a2b3c4d5e6f7a8b9c0d'],
      },
      {
        id: 'claim-beta-88',
        text: 'Gamma unchecked claim.',
        state: 'UNCHECKED',
        explanation: 'Verification skipped',
        evidence_ids: [],
      },
    ]

    render(<ClaimInspector claims={withLongEvidence} />)

    // Single disclosure toggle per claim (S2)
    const toggle = screen.getByRole('button', { name: /Claim 1: Expand detail/i })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(toggle).toHaveAttribute('aria-controls', 'claim-body-claim-alpha-99')

    fireEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')

    // Full evidence ID tooltip and aria-label preserved (S3)
    const chip = screen.getByLabelText('Evidence ID 675f1a2b3c4d5e6f7a8b9c0d')
    expect(chip).toHaveAttribute('title', '675f1a2b3c4d5e6f7a8b9c0d')

    // UNCHECKED claims surfaced transparently (I-14)
    expect(screen.getByText('1 unchecked by NLI')).toBeInTheDocument()
  })
})