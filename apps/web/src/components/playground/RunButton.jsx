import { Zap } from 'lucide-react'
import { ThinkingOrbs } from '@/components/workbench/ThinkingOrbs'

/**
 * RunButton — the execution control.
 *
 * One button, two states. While the pipeline runs it reports the elapsed
 * time, because a verification run that takes thirty seconds should feel
 * like a process rather than a freeze.
 */
export function RunButton({ loading, elapsedSec, disabled, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled || loading || !onClick}
      id="run-analysis"
      className="lx-btn lx-btn--primary w-full justify-center"
      aria-busy={loading}
      aria-keyshortcuts="Control+Enter Meta+Enter"
      title={loading ? undefined : 'Run analysis (Ctrl + Enter or ⌘ + Enter)'}
    >
      {loading ? (
        <>
          <ThinkingOrbs size="sm" />
          <span>Running analysis</span>
          <span className="font-mono text-[var(--size-micro)] tabular-nums opacity-80">
            {elapsedSec}s
          </span>
        </>
      ) : (
        <>
          <Zap size={14} strokeWidth={1.75} aria-hidden="true" />
          <span>Run analysis</span>
        </>
      )}
    </button>
  )
}
