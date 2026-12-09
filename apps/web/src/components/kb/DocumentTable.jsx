import { useRef, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Upload, Check, AlertTriangle, FileText } from 'lucide-react'
import AsyncState from '@/components/shared/AsyncState'
import ConfirmDialog from '@/components/kb/ConfirmDialog'
import DocumentRow from './DocumentRow'
import { kbService } from '@/services/api'
import { ThinkingOrbs } from '@/components/workbench/ThinkingOrbs'

/**
 * DocumentTable — the documents indexed into one collection.
 *
 * Upload lives here, not on every collection row. One collection is open
 * at a time, so there is exactly one upload control on the screen and one
 * place where ingestion state is reported.
 *
 * The document list is fetched only when the collection is opened, so a
 * workspace with forty collections does not issue forty document queries
 * on load. While a document is still ingesting, this one open collection is
 * polled until every row reaches a terminal state — otherwise the badge sits
 * on "Indexing" long after the document is queryable.
 */
const ACCEPT = '.pdf,.txt,.md,.docx,.csv,.json,.html,.htm'
const FORMATS = ['PDF', 'DOCX', 'MD', 'TXT', 'CSV', 'JSON', 'HTML']

const TERMINAL_STATES = new Set(['completed', 'degraded', 'failed'])

function isIngestionSettled(doc) {
  return TERMINAL_STATES.has(doc.ingestion_status || doc.status || 'completed')
}

export default function DocumentTable({ kb, pollIntervalMs = 2000 }) {
  const queryClient = useQueryClient()
  const fileInputRef = useRef(null)
  const [uploadStatus, setUploadStatus] = useState(null)
  const [uploadError, setUploadError] = useState(null)
  const [deleteError, setDeleteError] = useState(null)
  const [pendingDelete, setPendingDelete] = useState(null)

  const { data: documents, isPending: docsPending, isLoadingError, refetch } = useQuery({
    queryKey: ['documents', kb.id],
    queryFn: () => kbService.listDocuments(kb.id),
    // Only the open collection is polled, and only while something is still
    // indexing. Once all rows are settled the interval turns itself off.
    refetchInterval: (query) =>
      (query.state.data ?? []).some((doc) => !isIngestionSettled(doc)) ? pollIntervalMs : false,
  })

  const deleteDocMutation = useMutation({
    mutationFn: (docId) => kbService.deleteDocument(docId),
    onMutate: () => setDeleteError(null),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents', kb.id] })
      queryClient.invalidateQueries({ queryKey: ['knowledgeBases'] })
    },
    onError: (err) => {
      setDeleteError(err?.message || 'Failed to remove the document.')
    },
  })

  const uploadDocMutation = useMutation({
    mutationFn: (file) => kbService.uploadDocument(kb.id, file),
    onMutate: () => {
      setUploadStatus('uploading')
      setUploadError(null)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents', kb.id] })
      queryClient.invalidateQueries({ queryKey: ['knowledgeBases'] })
      setUploadStatus('success')
    },
    onError: (err) => {
      setUploadStatus('error')
      const status = err?.response?.status ?? err?.status
      const raw = err?.message || 'Upload failed'
      if (status === 409 || /already exists|duplicate/i.test(raw)) {
        setUploadError(
          'A document with identical content is already indexed in this collection. Remove the existing revision below or upload a newer file.',
        )
      } else {
        setUploadError(raw)
      }
    },
  })

  const handleFileChange = (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    event.target.value = ''
    uploadDocMutation.mutate(file)
  }

  return (
    <div className="px-5 py-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploadDocMutation.isPending}
            className="lx-btn lx-btn--primary"
          >
            {uploadDocMutation.isPending ? (
              <>
                <ThinkingOrbs size="sm" />
                <span>Indexing</span>
              </>
            ) : (
              <>
                <Upload size={13} strokeWidth={1.75} aria-hidden="true" />
                <span>Upload document</span>
              </>
            )}
          </button>

          <input
            id={`file-upload-${kb.id}`}
            name="document-file"
            type="file"
            ref={fileInputRef}
            className="hidden"
            accept={ACCEPT}
            onChange={handleFileChange}
            aria-label={`Upload a document to ${kb.name}`}
          />

          <span className="lx-micro">{FORMATS.join(' · ')}</span>
        </div>

        {documents && (
          <span className="lx-micro">
            {documents.length} {documents.length === 1 ? 'document' : 'documents'}
          </span>
        )}
      </div>

      <div aria-live="polite">
        {uploadStatus === 'uploading' && (
          <p className="lx-micro mb-3 flex items-center gap-2">
            <ThinkingOrbs size="sm" />
            Uploading and queuing the document for indexing…
          </p>
        )}

        {uploadStatus === 'success' && (
          <p className="lx-micro mb-3 flex items-center gap-2">
            <Check size={12} strokeWidth={2} className="text-silver-300" aria-hidden="true" />
            Document uploaded — chunking and embedding it now
          </p>
        )}

        {uploadStatus === 'error' && (
          <p className="lx-micro mb-3 flex items-center gap-2" role="alert">
            <AlertTriangle size={12} strokeWidth={2} className="text-crimson-400" aria-hidden="true" />
            <span style={{ color: 'var(--color-crimson-300)' }}>{uploadError}</span>
          </p>
        )}

        {deleteError && (
          <p className="lx-micro mb-3 flex items-center gap-2" role="alert">
            <AlertTriangle size={12} strokeWidth={2} className="text-crimson-400" aria-hidden="true" />
            <span style={{ color: 'var(--color-crimson-300)' }}>{deleteError}</span>
          </p>
        )}
      </div>

      {docsPending ? (
        <div className="flex items-center justify-center gap-2 px-4 py-8">
          <ThinkingOrbs size="sm" />
          <span className="lx-micro">Querying the document registry…</span>
        </div>
      ) : isLoadingError ? (
        <AsyncState
          status="error"
          errorTitle="Could not load documents"
          errorMessage="Retry to load the documents in this collection."
          onRetry={() => refetch()}
        />
      ) : documents.length === 0 ? (
        <div className="lx-empty">
          <FileText size={20} strokeWidth={1.5} className="lx-empty__icon" aria-hidden="true" />
          <p className="lx-empty__title">No documents indexed yet</p>
          <p className="lx-empty__body">
            Upload a file and the pipeline will chunk it, embed it, and make it
            queryable.
          </p>
        </div>
      ) : (
        <ul className="lx-list">
          {documents.map((doc) => (
            <DocumentRow key={doc.id} doc={doc} onDelete={setPendingDelete} />
          ))}
        </ul>
      )}

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title="Remove document?"
        message={
          pendingDelete
            ? `"${pendingDelete.filename}" will be removed from ${kb.name} and will no longer be retrievable.`
            : ''
        }
        confirmLabel="Remove"
        onCancel={() => setPendingDelete(null)}
        onConfirm={() => {
          if (pendingDelete) deleteDocMutation.mutate(pendingDelete.id)
          setPendingDelete(null)
        }}
      />
    </div>
  )
}
