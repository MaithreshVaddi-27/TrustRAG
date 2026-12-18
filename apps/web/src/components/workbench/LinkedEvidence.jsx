import { useQuery } from '@tanstack/react-query'
import { useCopyFeedback } from '@/lib/useCopyFeedback'
import { analysisService } from '@/services/api'
import EvidenceChunk from './EvidenceChunk'

// The claims archive spans multiple runs. Fetch only the run the reader requests.
export function SavedEvidence({ claim }) {
  const { data, isFetching, isError, refetch } = useQuery({
    queryKey: ['analysis-evidence', claim.analysis_id],
    queryFn: () => analysisService.evidence(claim.analysis_id),
    enabled: false,
    retry: false,
  })
  if (Array.isArray(data)) return <LinkedEvidence claim={claim} evidence={data} />
  return (
    <div className="space-y-2">
      {isError && <p role="alert">Could not load the linked passages.</p>}
      <button type="button" className="lx-btn lx-btn--secondary" onClick={() => refetch()} disabled={isFetching}>
        {isFetching ? 'Loading passages…' : isError ? 'Retry loading passages' : 'Show linked passages'}
      </button>
    </div>
  )
}

export function LinkedEvidence({ claim, evidence }) {
  const { copy, isCopied } = useCopyFeedback()
  return (
    <div className="space-y-2">
      {[...new Set(claim.evidence_ids)].map((id) => {
        const index = evidence?.findIndex((item) =>
          item.id === id && (!claim.analysis_id || item.analysis_id === claim.analysis_id),
        ) ?? -1
        const chunk = evidence?.[index]
        if (chunk) {
          return (
            <EvidenceChunk key={id} chunk={chunk} rank={index + 1}
              onCopy={() => copy(id, chunk.text)} isCopied={isCopied(id)} />
          )
        }
        return (
          <p key={id} className="lx-body-sm break-all">
            {evidence && 'Passage unavailable · '}
            <code title={id} aria-label={`Evidence ID ${id}`} data-evidence-id={id}>{id}</code>
          </p>
        )
      })}
    </div>
  )
}
