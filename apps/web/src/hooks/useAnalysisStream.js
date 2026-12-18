import { useRef, useCallback } from 'react'
import { analysisService } from '@/services/api'
import { openAnalysisStream } from '@/lib/httpClient'

const TERMINAL_STATUSES = new Set(['completed', 'abstained', 'failed', 'outage'])
const POLL_INTERVAL_MS = 2000
const OBSERVATION_LIMIT_MS = 300_000
const DETAIL_WAIT_MS = 10_000

async function withDeadline(promise, ms) {
  let timer
  try {
    return await Promise.race([
      promise,
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error(`Timed out after ${ms}ms`)), ms)
      }),
    ])
  } finally {
    clearTimeout(timer)
  }
}

export function useAnalysisStream() {
  const current = useRef(null)

  const cleanup = useCallback(() => {
    const run = current.current
    if (!run) return
    current.current = null
    clearTimeout(run.pollTimer)
    clearTimeout(run.deadline)
    run.stream?.close()
  }, [])

  const startAnalysis = useCallback(async (params, { onEvent, onTraceUpdate, onComplete, onError }) => {
    const { kbId, query, enableWebSearch, webSearchProvider, llmProvider, llmModel } = params
    cleanup()
    const run = { events: [] }
    current.current = run
    const isCurrent = () => current.current === run

    let created
    try {
      created = await analysisService.create({
        knowledge_base_id: kbId,
        query: query.trim(),
        enable_web_search: enableWebSearch,
        web_search_provider: webSearchProvider,
        llm_provider: llmProvider,
        llm_model: llmModel,
      })
    } catch (err) {
      if (isCurrent()) {
        cleanup()
        onError?.(new Error(err.message || 'Failed to start analysis'))
      }
      return
    }
    if (!isCurrent()) return
    const id = created.id

    async function reconcile() {
      if (!isCurrent() || run.reading) return
      clearTimeout(run.pollTimer)
      run.reading = true
      let snapshot
      try {
        snapshot = await analysisService.get(id)
      } catch {
        // A failed status read is not a failed run. Retry within the observation window.
      }
      if (!isCurrent()) return

      if (!TERMINAL_STATUSES.has(snapshot?.status)) {
        if (run.disconnected && onTraceUpdate && snapshot) {
          try {
            const trace = await withDeadline(analysisService.trace(id), POLL_INTERVAL_MS)
            if (isCurrent() && trace?.length) {
              run.events = trace
              onTraceUpdate(trace)
            }
          } catch {
            // The trace may not exist yet. Keep the last events we have.
          }
        }
        if (!isCurrent()) return
        run.reading = false
        run.pollTimer = setTimeout(reconcile, POLL_INTERVAL_MS)
        return
      }

      clearTimeout(run.deadline)
      let claims, evidence, trace
      try {
        ({ claims, evidence, trace } = await withDeadline(analysisService.detail(id), DETAIL_WAIT_MS))
      } catch {
        if (!isCurrent()) return
        const [claimsRes, evidenceRes, traceRes] = await Promise.allSettled([
          withDeadline(analysisService.claims(id), DETAIL_WAIT_MS),
          withDeadline(analysisService.evidence(id), DETAIL_WAIT_MS),
          withDeadline(analysisService.trace(id), DETAIL_WAIT_MS),
        ])
        claims = claimsRes.value
        evidence = evidenceRes.value
        trace = traceRes.value
      }
      if (!isCurrent()) return
      cleanup()
      onComplete?.({
        ...snapshot,
        claims: Array.isArray(claims) ? claims : [],
        evidence: Array.isArray(evidence) ? evidence : [],
        trace: trace?.length ? trace : run.events,
        claimsUnavailable: !Array.isArray(claims),
        evidenceUnavailable: !Array.isArray(evidence),
      })
    }

    run.deadline = setTimeout(() => {
      if (!isCurrent()) return
      cleanup()
      const error = new Error('Could not confirm the result. The analysis may still be running; check Activity before submitting again.')
      error.code = 'OBSERVATION_TIMEOUT'
      onError?.(error)
    }, OBSERVATION_LIMIT_MS)
    run.pollTimer = setTimeout(reconcile, POLL_INTERVAL_MS)
    const disconnect = () => {
      run.disconnected = true
      void reconcile()
    }

    try {
      const stream = await openAnalysisStream(id, {
        onEvent: (event) => {
          if (!isCurrent()) return
          run.events = [...run.events, event]
          onEvent?.(event)
        },
        onError: disconnect,
        onComplete: reconcile,
      })
      if (isCurrent()) run.stream = stream
      else stream?.close()
    } catch {
      // The analysis was already accepted. Keep observing it through REST.
      disconnect()
    }
    return created
  }, [cleanup])

  return { startAnalysis, cleanup }
}
