import { Check, AlertTriangle } from 'lucide-react'
import { ThinkingOrbs } from '@/components/workbench/ThinkingOrbs'
import { isIndexing } from '@/lib/ingestion'

export default function IngestionStatus({ doc }) {
  const status = doc.ingestion_status || doc.status
  if (status === 'completed' && doc.chunk_count === 0) {
    return <span className="lx-chip">No segments</span>
  }

  if (status === 'completed') {
    return (
      <span className="lx-chip">
        <Check size={11} strokeWidth={2} aria-hidden="true" />
        Indexed
      </span>
    )
  }

  if (status === 'degraded') {
    return (
      <span className="lx-chip">
        <AlertTriangle size={11} strokeWidth={2} aria-hidden="true" />
        Partially indexed
      </span>
    )
  }

  if (status === 'failed') {
    return (
      <span className="lx-chip lx-chip--alarm">
        <AlertTriangle size={11} strokeWidth={2} aria-hidden="true" />
        Failed
      </span>
    )
  }

  if (!isIndexing(doc)) return <span className="lx-chip">Status unknown</span>

  return (
    <span className="lx-chip">
      <ThinkingOrbs size="sm" />
      {status === 'pending' ? 'Queued' : 'Indexing'}
    </span>
  )
}
