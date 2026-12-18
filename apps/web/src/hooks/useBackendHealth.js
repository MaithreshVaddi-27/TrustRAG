/**
 * CiteLatch — Backend health-check hook.
 *
 * Polls GET /api/v1/health at a configurable interval (default 20 s).
 * Returns { isOnline, isChecking, lastChecked } plus a manual
 * `recheck()` function so callers can force an immediate probe
 * (e.g. after retrying a failed request).
 *
 * The first probe fires on mount, so the header does not sit on
 * "Checking…" for a full interval while the backend is plainly up.
 *
 * All requests are short-circuit aborted after 5 s so a slow backend
 * never blocks the UI.
 */

import { useState, useEffect, useCallback, useRef } from 'react'
import api from '@/lib/httpClient'

const POLL_MS = 20_000
const TIMEOUT_MS = 5_000

export default function useBackendHealth(intervalMs = POLL_MS) {
  const [isOnline, setIsOnline] = useState(null) // null = unknown
  const [isChecking, setIsChecking] = useState(false)
  const [lastChecked, setLastChecked] = useState(null)
  const timerRef = useRef(null)
  const abortRef = useRef(null)
  const mountedRef = useRef(true)

  const probe = useCallback(async () => {
    // Cancel any in-flight probe
    if (abortRef.current) abortRef.current.abort()
    const controller = new AbortController()
    abortRef.current = controller

    setIsChecking(true)
    let timedOut = false
    const timeoutId = setTimeout(() => {
      timedOut = true
      controller.abort()
    }, TIMEOUT_MS)
    try {
      await api.get('/api/v1/health', { signal: controller.signal })
      if (mountedRef.current && abortRef.current === controller) {
        setIsOnline(true)
      }
    } catch (err) {
      // Our own timeout abort means the backend hung — that IS offline.
      // A supersede abort (a newer probe replaced this controller) changes
      // abortRef.current, so it is already excluded by the identity check.
      if (
        mountedRef.current &&
        abortRef.current === controller &&
        (timedOut || (err.name !== 'CanceledError' && err.code !== 'ERR_CANCELED'))
      ) {
        setIsOnline(false)
      }
    } finally {
      clearTimeout(timeoutId)
      if (mountedRef.current && abortRef.current === controller) {
        setIsChecking(false)
        setLastChecked(Date.now())
      }
    }
  }, [])

  // Probe immediately on mount, then poll periodically
  useEffect(() => {
    mountedRef.current = true
    probe()
    timerRef.current = setInterval(probe, intervalMs)
    return () => {
      mountedRef.current = false
      clearInterval(timerRef.current)
      if (abortRef.current) abortRef.current.abort()
    }
  }, [probe, intervalMs])

  const recheck = useCallback(() => probe(), [probe])

  return { isOnline, isChecking, lastChecked, recheck }
}
