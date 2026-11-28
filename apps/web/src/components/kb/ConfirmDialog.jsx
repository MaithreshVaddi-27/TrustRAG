import { useEffect, useRef } from 'react'

/**
 * ConfirmDialog — the accessible replacement for window.confirm().
 *
 * role="dialog", aria-modal, Escape to cancel, initial focus on cancel.
 * A destructive action gets the crimson treatment; everything else is the
 * ordinary off-white plate.
 */
export default function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = 'Delete',
  onConfirm,
  onCancel,
  danger = true,
}) {
  const dialogRef = useRef(null)
  const cancelRef = useRef(null)
  // Call sites pass inline arrows; keep the latest callback without making
  // the focus/keyboard effects re-run on every parent render.
  const onCancelRef = useRef(onCancel)
  onCancelRef.current = onCancel

  // Focus is owned by `open` alone. Re-running this on every render would
  // yank focus back to Cancel whenever the parent re-renders.
  useEffect(() => {
    if (!open) return undefined
    const previouslyFocused = document.activeElement
    cancelRef.current?.focus()
    return () => {
      if (previouslyFocused instanceof HTMLElement && document.contains(previouslyFocused)) {
        previouslyFocused.focus()
      }
    }
  }, [open])

  // Escape to cancel, Tab stays inside the modal. Reads the callback from a
  // ref so the listener is installed once per open, not once per render.
  useEffect(() => {
    if (!open) return undefined
    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onCancelRef.current?.()
        return
      }
      if (event.key !== 'Tab' || !dialogRef.current) return
      const focusable = dialogRef.current.querySelectorAll(
        'button:not([disabled]):not([tabindex="-1"]), [href], [tabindex]:not([tabindex="-1"])',
      )
      if (!focusable.length) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [open])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <button
        type="button"
        aria-label="Close dialog"
        onClick={onCancel}
        className="absolute inset-0 bg-black/72 cursor-default"
        tabIndex={-1}
      />

      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        aria-describedby={message ? 'confirm-dialog-message' : undefined}
        className="relative w-full max-w-sm rounded-[var(--radius-panel)] border border-[color:var(--rule)] bg-surface-panel shadow-2xl"
      >
        <div className="p-5">
          <h2 className="lx-h3">{title}</h2>
          {message && <p id="confirm-dialog-message" className="lx-body mt-2">{message}</p>}

          <div className="mt-5 flex justify-end gap-3">
            <button
              ref={cancelRef}
              type="button"
              onClick={onCancel}
              className="lx-btn lx-btn--secondary"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={onConfirm}
              className={danger ? 'lx-btn lx-btn--alarm' : 'lx-btn lx-btn--primary'}
            >
              {confirmLabel}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
