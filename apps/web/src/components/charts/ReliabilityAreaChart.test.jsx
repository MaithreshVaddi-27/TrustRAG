import { describe, it, expect, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import ReliabilityAreaChart from './ReliabilityAreaChart'

const DATA = [
  { id: 'r1', time: '10:00', fullTime: '2026-12-08 10:00', query: 'First run query', score: 92, status: 'TRUSTED' },
  { id: 'r2', time: '10:05', fullTime: '2026-12-08 10:05', query: 'Second run query', score: 61, status: 'UNCERTAIN' },
]

describe('ReliabilityAreaChart', () => {
  it('supports keyboard focus and arrow navigation for point readouts', () => {
    const onHover = vi.fn()
    render(<ReliabilityAreaChart data={DATA} threshold={75} onHover={onHover} />)

    const chart = screen.getByRole('img', { name: /Reliability across 2 analyses/i })
    expect(chart).toHaveAttribute('tabindex', '0')

    fireEvent.focus(chart)
    expect(screen.getAllByText(/Second run query/).length).toBeGreaterThan(0)
    expect(onHover).toHaveBeenLastCalledWith(expect.objectContaining({ id: 'r2' }))

    fireEvent.keyDown(chart, { key: 'ArrowLeft' })
    expect(screen.getAllByText(/First run query/).length).toBeGreaterThan(0)
    expect(onHover).toHaveBeenLastCalledWith(expect.objectContaining({ id: 'r1' }))

    fireEvent.keyDown(chart, { key: 'Escape' })
    expect(onHover).toHaveBeenLastCalledWith(null)
  })
})
