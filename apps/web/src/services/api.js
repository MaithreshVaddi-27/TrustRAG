/**
 * CiteLatch — Knowledge Base and Analysis services.
 * All API calls go through the centralized Axios client.
 * Uses standardized response handling with retry logic.
 */

import api from '@/lib/httpClient'
import { withRetryAndResponse } from '@/lib/apiResponse'

// ─── Helper: unwrap standardized response or throw ────────────────────────────
function unwrap(response) {
  if (response.error) {
    const err = new Error(response.error.message)
    err.code = response.error.code
    err.status = response.error.status
    err.details = response.error.details
    err.requestId = response.error.requestId
    throw err
  }
  return response.data
}

// ─── Knowledge Bases ──────────────────────────────────────────────────────────
const kbServiceBase = {
  list: () => api.get('/api/v1/knowledge-bases'),
  get: (id) => api.get(`/api/v1/knowledge-bases/${encodeURIComponent(id)}`),
  create: (body) => api.post('/api/v1/knowledge-bases', body),
  delete: (id) => api.delete(`/api/v1/knowledge-bases/${encodeURIComponent(id)}`),

  getDocument: (docId) => api.get(`/api/v1/documents/${encodeURIComponent(docId)}`),
  getDocumentChunks: (docId, params) =>
    api.get(`/api/v1/documents/${encodeURIComponent(docId)}/chunks`, { params }),

  uploadDocument: (kbId, file, onUploadProgress) => {
    const form = new FormData()
    form.append('file', file)
    // The API parses the file (including OCR) before acknowledging the upload.
    return api.post(`/api/v1/knowledge-bases/${encodeURIComponent(kbId)}/documents`, form, {
      onUploadProgress,
      timeout: 120_000,
    })
  },

  listDocuments: (kbId) =>
    api.get(`/api/v1/knowledge-bases/${encodeURIComponent(kbId)}/documents`),

  deleteDocument: (docId) =>
    api.delete(`/api/v1/documents/${encodeURIComponent(docId)}`),
}

// Wrap with retry for read operations, no retry for mutations.
//
// A mutation is not idempotent. Retrying a create that answered 500 can
// leave two collections, two documents or two analysis runs behind, and
// the retry looks successful while the duplicate sits in the database.
// Mutations therefore make exactly one attempt, and the error state in
// the UI carries the Retry button instead.
const NO_RETRY = { maxAttempts: 1 }

export const kbService = {
  list: () => withRetryAndResponse(kbServiceBase.list).then(unwrap),
  get: (id) => withRetryAndResponse(() => kbServiceBase.get(id)).then(unwrap),
  create: (body) => withRetryAndResponse(() => kbServiceBase.create(body), NO_RETRY).then(unwrap),
  delete: (id) => withRetryAndResponse(() => kbServiceBase.delete(id), NO_RETRY).then(unwrap),

  getDocument: (docId) => withRetryAndResponse(() => kbServiceBase.getDocument(docId)).then(unwrap),
  getDocumentChunks: (docId, params) =>
    withRetryAndResponse(() => kbServiceBase.getDocumentChunks(docId, params)).then(unwrap),

  uploadDocument: (kbId, file, onUploadProgress) =>
    withRetryAndResponse(() => kbServiceBase.uploadDocument(kbId, file, onUploadProgress), NO_RETRY).then(unwrap),

  listDocuments: (kbId) => withRetryAndResponse(() => kbServiceBase.listDocuments(kbId)).then(unwrap),
  deleteDocument: (docId) => withRetryAndResponse(() => kbServiceBase.deleteDocument(docId), NO_RETRY).then(unwrap),
}

// ─── Analyses ──────────────────────────────────────────────────────────────────
const analysisServiceBase = {
  create: (body) => api.post('/api/v1/analyses', body),
  get: (id) => api.get(`/api/v1/analyses/${encodeURIComponent(id)}`),
  list: () => api.get('/api/v1/analyses'),
  claims: (id) => api.get(`/api/v1/analyses/${encodeURIComponent(id)}/claims`),
  evidence: (id) => api.get(`/api/v1/analyses/${encodeURIComponent(id)}/evidence`),
  trace: (id) => api.get(`/api/v1/analyses/${encodeURIComponent(id)}/trace`),
  detail: (id) => api.get(`/api/v1/analyses/${encodeURIComponent(id)}/detail`),
}

// Analysis creation: one attempt. A retry would start a second run of the
// same query, and the two would both appear in the history.
// Analysis reads: retry with exponential backoff
export const analysisService = {
  create: (body) => withRetryAndResponse(() => analysisServiceBase.create(body), {
    maxAttempts: 1,
  }).then(unwrap),

  get: (id) => withRetryAndResponse(() => analysisServiceBase.get(id)).then(unwrap),
  list: () => withRetryAndResponse(analysisServiceBase.list).then(unwrap),
  claims: (id) => withRetryAndResponse(() => analysisServiceBase.claims(id)).then(unwrap),
  evidence: (id) => withRetryAndResponse(() => analysisServiceBase.evidence(id)).then(unwrap),
  trace: (id) => withRetryAndResponse(() => analysisServiceBase.trace(id)).then(unwrap),
  detail: (id) => withRetryAndResponse(() => analysisServiceBase.detail(id)).then(unwrap),
}

// ─── Evidence ──────────────────────────────────────────────────────────────────
// The vault reads make one attempt. These endpoints can take minutes to
// fail, and three attempts of a slow failure is three minutes of spinner
// before the reader is told anything. The error state carries a Retry
// button for that.
export const evidenceService = {
  list: () =>
    withRetryAndResponse(() => api.get('/api/v1/evidence'), { maxAttempts: 1 }).then(unwrap),
}

// ─── Claims ────────────────────────────────────────────────────────────────────
export const claimService = {
  list: () =>
    withRetryAndResponse(() => api.get('/api/v1/claims'), { maxAttempts: 1 }).then(unwrap),
}

// ─── Conflicts ─────────────────────────────────────────────────────────────────
export const conflictService = {
  list: () =>
    withRetryAndResponse(() => api.get('/api/v1/conflicts'), { maxAttempts: 1 }).then(unwrap),
  listCorpus: () =>
    withRetryAndResponse(() => api.get('/api/v1/conflicts/corpus'), { maxAttempts: 1 }).then(unwrap),
}

// ─── Health & Diagnostics ──────────────────────────────────────────────────────
export const healthService = {
  get: () => withRetryAndResponse(() => api.get('/api/v1/health/detailed')).then(unwrap),
}

// ─── Models & AI Providers ──────────────────────────────────────────────────────
export const modelService = {
  checkGemini: () => withRetryAndResponse(
    () => api.post('/api/v1/models/gemini/check'), NO_RETRY,
  ).then(unwrap),
  getProviders: () => withRetryAndResponse(() => api.get('/api/v1/models/providers')).then(unwrap),
  // Trimming twice is the same as trimming once, so this one is safe to retry.
  trimMemory: () => withRetryAndResponse(() => api.post('/api/v1/models/memory/trim')).then(unwrap),
}
