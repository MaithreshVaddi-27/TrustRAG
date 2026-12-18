import { memo, useMemo, useState } from 'react'
import { FileText, Search, Check, ChevronDown, ChevronUp } from 'lucide-react'
import ClaimRow from './ClaimRow'
import { useCopyFeedback } from '@/lib/useCopyFeedback'
import { normalizeClaimState } from '@/lib/claimState'

/**
 * ClaimInspector — the proposition ledger.
 *
 * A toolbar that reports the entailment rate and filters the ledger, then
 * the ledger itself: one row per atomic proposition, expandable to its
 * decomposition and citations.
 *
 * Memoized (FE-M3): this subtree re-renders only when the claims array
 * reference changes — not on every parent tick such as an SSE trace update.
 */
const FILTERS = [
  { id: 'ALL', label: 'All' },
  { id: 'SUPPORTED', label: 'Supported' },
  { id: 'CONTRADICTED', label: 'Contradicted' },
  { id: 'NEUTRAL', label: 'Neutral' },
  { id: 'UNCHECKED', label: 'Unverified' },
]

export const ClaimInspector = memo(function ClaimInspector({ claims = [], evidence }) {
  const [filter, setFilter] = useState('ALL')
  const [searchTerm, setSearchTerm] = useState('')
  const [expanded, setExpanded] = useState(() => new Set())
  const { copy, isCopied: checkCopied } = useCopyFeedback(1800)

  const counts = useMemo(() => {
    let supported = 0
    let contradicted = 0
    let neutral = 0
    let unchecked = 0
    claims.forEach((claim) => {
      const state = normalizeClaimState(claim)
      if (state === 'SUPPORTED') supported += 1
      else if (state === 'CONTRADICTED') contradicted += 1
      else if (state === 'UNCHECKED') unchecked += 1
      else neutral += 1
    })
    return { all: claims.length, supported, contradicted, neutral, unchecked }
  }, [claims])

  const filteredClaims = useMemo(
    () =>
      claims.map((claim, index) => ({ claim, index, key: claim.id ?? index }))
        .filter(({ claim }) => {
          const state = normalizeClaimState(claim)
          if (filter !== 'ALL' && state !== filter) return false
          if (!searchTerm.trim()) return true
          const term = searchTerm.toLowerCase()
          return (
            (claim.text || '').toLowerCase().includes(term) ||
            (claim.explanation || '').toLowerCase().includes(term) ||
            (claim.subject || '').toLowerCase().includes(term)
          )
        }),
    [claims, filter, searchTerm],
  )

  const allExpanded = filteredClaims.length > 0 && filteredClaims.every(({ key }) => expanded.has(key))

  const handleCopy = async (claimText, id) => {
    await copy(id, claimText)
  }

  if (claims.length === 0) {
    return (
      <div className="lx-panel-block">
        <div className="lx-empty">
          <FileText size={22} strokeWidth={1.5} className="lx-empty__icon" aria-hidden="true" />
          <p className="lx-empty__title">No atomic claims extracted</p>
          <p className="lx-empty__body">
            The generator may have abstained, or produced an answer without
            discrete, verifiable assertions.
          </p>
        </div>
      </div>
    )
  }

  const entailmentPercent =
    counts.all > 0 ? Math.round((counts.supported / counts.all) * 100) : 0

  return (
    <div className="space-y-4">
      <div className="lx-toolbar">
        <div className="lx-toolbar__group">
          <span className="lx-telemetry__item">
            <strong>Claim support</strong>
          </span>
          <span
            className={`lx-chip${entailmentPercent < 50 ? ' lx-chip--alarm' : ''}`}
          >
            {entailmentPercent}%
          </span>
          <span className="lx-micro">
            {counts.supported} of {counts.all} claims marked supported
          </span>
          {counts.unchecked > 0 && (
            <span className="lx-chip lx-chip--alarm" role="status">
              {counts.unchecked} unverified
            </span>
          )}
        </div>

        <div className="lx-toolbar__group">
          <button
            type="button"
            disabled={!filteredClaims.length}
            onClick={() => setExpanded(new Set(allExpanded ? [] : filteredClaims.map(({ key }) => key)))}
            className="lx-btn lx-btn--quiet"
            aria-pressed={allExpanded}
          >
            {allExpanded ? (
              <ChevronUp size={13} strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <ChevronDown size={13} strokeWidth={1.75} aria-hidden="true" />
            )}
            <span>{allExpanded ? 'Collapse all' : 'Expand all'}</span>
          </button>
        </div>
      </div>

      <div className="lx-toolbar">
        <div className="lx-tabs flex-wrap" role="group" aria-label="Filter claims by verdict">
          {FILTERS.map((entry) => {
            const count = counts[entry.id.toLowerCase()] ?? 0
            return (
              <button
                key={entry.id}
                type="button"
                onClick={() => setFilter(entry.id)}
                aria-pressed={filter === entry.id}
                className="lx-tab"
              >
                {entry.label}
                <span className="ml-1 font-mono text-[var(--size-micro)] text-silver-500">{count}</span>
              </button>
            )
          })}
        </div>

        <div className="relative w-full max-w-xs">
          <Search
            size={14}
            strokeWidth={1.75}
            aria-hidden="true"
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-silver-500"
          />
          <input
            id="claims-search-input"
            name="claims-search"
            type="search"
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
            placeholder="Filter claims or explanations"
            aria-label="Filter claims or explanations"
            className="lx-control pl-9"
          />
        </div>
      </div>

      {filteredClaims.length === 0 ? (
        <div className="lx-panel-block">
          <div className="lx-empty">
            {filter === 'CONTRADICTED' ? (
              <Check size={22} strokeWidth={1.5} className="lx-empty__icon" aria-hidden="true" />
            ) : (
              <FileText size={22} strokeWidth={1.5} className="lx-empty__icon" aria-hidden="true" />
            )}
            <p className="lx-empty__title">
              {filter === 'CONTRADICTED'
                ? 'Zero contradicted claims'
                : 'No claims match this filter'}
            </p>
            <p className="lx-empty__body">
              {filter === 'CONTRADICTED'
                ? 'No contradicted claims match the current search.'
                : 'Adjust the search term, or choose a different verdict filter.'}
            </p>
          </div>
        </div>
      ) : (
        <div className="space-y-2.5">
          {filteredClaims.map(({ claim, index, key }) => {
            return (
              <ClaimRow
                key={key}
                claim={claim}
                index={index + 1}
                evidence={evidence}
                isExpanded={expanded.has(key)}
                onToggle={() => setExpanded(previous => {
                  const next = new Set(previous)
                  if (next.has(key)) next.delete(key)
                  else next.add(key)
                  return next
                })}
                onCopy={() => handleCopy(claim.text, key)}
                isCopied={checkCopied(key)}
              />
            )
          })}
        </div>
      )}
    </div>
  )
})
