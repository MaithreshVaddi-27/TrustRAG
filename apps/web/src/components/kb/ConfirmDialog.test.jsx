import { describe, it, expect, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import ConfirmDialog from './ConfirmDialog'

describe('ConfirmDialog', () => {
  it('closes on Escape key and restores focus to trigger', () => {
    const onCancel = vi.fn()
    const { rerender } = render(
      <>
        <button type="button">Trigger</button>
        <ConfirmDialog
          open={false}
          title="Delete collection?"
          message="This removes all indexed documents."
          onCancel={onCancel}
          onConfirm={vi.fn()}
        />
      </>,
    )

    const trigger = screen.getByRole('button', { name: 'Trigger' })
    trigger.focus()

    rerender(
      <>
        <button type="button">Trigger</button>
        <ConfirmDialog
          open
          title="Delete collection?"
          message="This removes all indexed documents."
          onCancel={onCancel}
          onConfirm={vi.fn()}
        />
      </>,
    )

    fireEvent.keyDown(document, { key: 'Escape' })
    expect(onCancel).toHaveBeenCalledTimes(1)

    rerender(
      <>
        <button type="button">Trigger</button>
        <ConfirmDialog
          open={false}
          title="Delete collection?"
          message="This removes all indexed documents."
          onCancel={onCancel}
          onConfirm={vi.fn()}
        />
      </>,
    )
    expect(document.activeElement).toBe(trigger)
  })

  it('keeps focus inside the dialog when the parent re-renders with a new onCancel identity', () => {
    const renderDialog = (onCancel) => (
      <>
        <button type="button">Trigger</button>
        <ConfirmDialog open title="Delete?" onCancel={onCancel} onConfirm={vi.fn()} />
      </>
    )
    const { rerender } = render(renderDialog(vi.fn()))

    // Simulate a keyboard user tabbing from Cancel to the destructive action.
    const confirmButton = screen.getByRole('button', { name: 'Delete' })
    confirmButton.focus()
    expect(document.activeElement).toBe(confirmButton)

    // All real call sites pass an inline arrow, so onCancel changes identity on
    // every parent render. Focus must not jump back to Cancel.
    rerender(renderDialog(vi.fn()))
    expect(document.activeElement).toBe(confirmButton)
  })

  it('traps Tab inside the dialog', () => {
    render(
      <>
        <button type="button">Outside</button>
        <ConfirmDialog open title="Delete?" onCancel={vi.fn()} onConfirm={vi.fn()} />
      </>,
    )
    const cancel = screen.getByRole('button', { name: 'Cancel' })
    const del = screen.getByRole('button', { name: 'Delete' })

    // Shift+Tab from the first focusable wraps to the last.
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(del)
    // Tab from the last wraps back to the first.
    fireEvent.keyDown(document, { key: 'Tab' })
    expect(document.activeElement).toBe(cancel)
  })
})
