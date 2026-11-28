import { useState, useEffect, useCallback, useRef } from 'react'
import { kbService } from '@/services/api'

export function useKnowledgeBaseSelection() {
  const [kbId, setKbId] = useState('')
  const [knowledgeBases, setKnowledgeBases] = useState([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState(null)
  const mountedRef = useRef(true)

  const fetchKnowledgeBases = useCallback(async () => {
    try {
      setIsLoading(true)
      const data = await kbService.list()
      if (!mountedRef.current) return
      setKnowledgeBases(data || [])
      setError(null)
    } catch (err) {
      if (!mountedRef.current) return
      console.error('Failed to load knowledge bases:', err)
      setError(err.message || 'Failed to load knowledge bases')
      setKnowledgeBases([])
    } finally {
      if (mountedRef.current) setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    mountedRef.current = true
    fetchKnowledgeBases()
    return () => {
      mountedRef.current = false
    }
  }, [fetchKnowledgeBases])

  // Auto-select first KB if none selected
  useEffect(() => {
    if (!kbId && knowledgeBases.length > 0) {
      setKbId(knowledgeBases[0].id)
    }
  }, [knowledgeBases, kbId])

  const selectedKb = knowledgeBases.find(k => k.id === kbId)

  return {
    kbId,
    setKbId,
    knowledgeBases,
    selectedKb,
    isLoading,
    error,
    refetch: fetchKnowledgeBases,
  }
}