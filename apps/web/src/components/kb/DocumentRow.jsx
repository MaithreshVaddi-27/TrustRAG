import { memo } from 'react'
import { Link } from 'react-router-dom'
import { Trash2, FileText } from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'
import IngestionStatus from './IngestionStatus'

/**
 * DocumentRow — one document inside a collection.
 *
 * A ruled record row, not a card and not a nested table. The file, its
 * size, the hash that pins its content, when it was indexed, its ingestion
 * state and the action. The state is a quiet chip; only a failed ingestion
 * is an alarm.
 */
const DocumentRow = memo(function DocumentRow({ doc, onDelete }) {
  const status = doc.ingestion_status || doc.status
  const isDegraded = status === 'degraded'
  const isFailed = status === 'failed'

  const extension = (doc.filename || '').split('.').pop()?.toUpperCase() || 'FILE'
  const hash = doc.content_hash || ''
  const size = doc.file_size == null ? '—' : doc.file_size < 1024
    ? `${doc.file_size} B` : `${(doc.file_size / 1024).toFixed(1)} KB`

  return (
    <li className="lx-list__item">
      <div className="lx-docrow">
        <div className="lx-docrow__name">
          <FileText size={14} strokeWidth={1.5} className="shrink-0 text-silver-500" aria-hidden="true" />
          <Link
            to={`/documents/${doc.id}`}
            className="lx-inline-action min-w-0 truncate text-silver-100 hover:text-silver-50"
            title={`Open the record for ${doc.filename}`}
          >
            {doc.filename}
          </Link>
          <span className="lx-chip shrink-0">{extension}</span>
        </div>

        <span className="lx-docrow__value">{size}</span>

        <span className="lx-docrow__value" title={hash || undefined}>
          {hash ? `#${hash.slice(0, 12)}` : '—'}
        </span>

        <span className="lx-docrow__value">
          {!Number.isFinite(Date.parse(doc.created_at))
            ? '—'
            : `${formatDistanceToNow(new Date(doc.created_at))} ago`}
        </span>

        <span className="lx-docrow__value lx-docrow__value--end">
          <IngestionStatus doc={doc} />
        </span>

        <span className="lx-docrow__value lx-docrow__value--end">
          <button
            type="button"
            onClick={() => onDelete(doc)}
            className="lx-icon-btn lx-icon-btn--alarm h-10 w-10"
            title="Delete document"
            aria-label={`Remove document ${doc.filename}`}
          >
            <Trash2 size={14} strokeWidth={1.5} aria-hidden="true" />
          </button>
        </span>
      </div>
      {(isFailed || isDegraded) && (
        <p className="lx-body-sm mt-2 break-words">
          {doc.error_message || (isFailed ? 'Indexing failed.' : 'Some content could not be indexed.')}
          {isFailed && ' To retry, upload the same file again. You can keep this record.'}
        </p>
      )}
    </li>
  )
})

export default DocumentRow
