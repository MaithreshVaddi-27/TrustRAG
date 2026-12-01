import { useState, useEffect, useCallback, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import AppLayout from '@/layouts/AppLayout'
import { TraceEventType } from '@/components/workbench/traceEvents'
import { modelService } from '@/services/api'
import { QueryPanel } from '@/components/playground/QueryPanel'
import { ResultsPanel } from '@/components/results/ResultsPanel'
import { useAnalysisStream } from '@/hooks/useAnalysisStream'
import { useModelSelection } from '@/hooks/useModelSelection'
import { useKnowledgeBaseSelection } from '@/hooks/useKnowledgeBaseSelection'

const RECOVERY_STRATEGY_LABELS = {
  [TraceEventType.RECOVERY_REWRITE]: 'Targeted Query Rewrite',
  [TraceEventType.RECOVERY_RE_RETRIEVE]: 'Expanded Context Retrieval',
  [TraceEventType.RECOVERY_REGENERATE]: 'Regeneration Retry (no new retrieval)',
  [TraceEventType.RECOVERY_RE_RETRIEVE_SKIPPED]: 'Kept Narrow Retrieval',
  [TraceEventType.RETRIEVAL_REUSED]: 'Reused Saved Evidence',
}

const webSearchProvider = 'tavily'

export default function PlaygroundPage() {
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [analysis, setAnalysis] = useState(null)
  const [traceEvents, setTraceEvents] = useState([])
  const [activeTab, setActiveTab] = useState('answer')
  const [error, setError] = useState(null)
  const [enableWebSearch, setEnableWebSearch] = useState(false)
  const [elapsedSec, setElapsedSec] = useState(0)

  const finalizedRef = useRef(false)

  const { data: providersData, refetch: refetchProviders, isLoading: providersLoading, isError: providersError } = useQuery({
    queryKey: ['model-providers'],
    queryFn: modelService.getProviders,
    refetchInterval: 8000,
  })

  // Three different things, and the interface must not confuse them:
  // the registry has not come back yet, the registry could not be read,
  // or the registry was read and names a provider that is answering.
  const providersPending = providersLoading && !providersData
  const providersFailed = !providersLoading && providersError && !providersData

  const {
    selectedProvider,
    setSelectedProvider,
    selectedModel,
    setSelectedModel,
    activeProviderInfo,
    availableModels,
  } = useModelSelection(providersData)

  const selectedEmbeddingModel = providersData?.active_embedding_model
  const embeddingInfo = providersData?.embedding

  const {
    kbId,
    setKbId,
    knowledgeBases,
    selectedKb,
  } = useKnowledgeBaseSelection()

  const {
    startAnalysis,
    cleanup,
  } = useAnalysisStream()

  // Timer for elapsed seconds display
  useEffect(() => {
    if (!loading) return
    setElapsedSec(0)
    const timer = setInterval(() => {
      setElapsedSec(prev => +(prev + 0.1).toFixed(1))
    }, 100)
    return () => clearInterval(timer)
  }, [loading])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      cleanup()
    }
  }, [cleanup])

  const handleReset = useCallback(() => {
    // Stop the in-flight stream/poll too — otherwise a completed run can
    // repopulate the UI the user just cleared.
    cleanup()
    finalizedRef.current = false
    setQuery('')
    setAnalysis(null)
    setTraceEvents([])
    setError(null)
    setActiveTab('answer')
  }, [cleanup])

  const handlePresetSelect = useCallback((presetText) => {
    setQuery(presetText)
  }, [])

  const handleSubmit = useCallback(async (e) => {
    if (e && e.preventDefault) e.preventDefault()
    if (!query.trim() || !kbId || loading) return

    setLoading(true)
    setAnalysis(null)
    setTraceEvents([])
    setError(null)
    setActiveTab('answer')
    finalizedRef.current = false

    try {
      await startAnalysis(
        {
          kbId,
          query: query.trim(),
          enableWebSearch,
          webSearchProvider,
          llmProvider: selectedProvider,
          llmModel: selectedModel,
        },
        {
          onEvent: (eventData) => {
            setTraceEvents(prev => [...prev, eventData])
          },
          onTraceUpdate: setTraceEvents,
          onComplete: (fullAnalysis) => {
            if (!finalizedRef.current) {
              finalizedRef.current = true
              setAnalysis(fullAnalysis)
              setActiveTab('answer')
              setLoading(false)
            }
          },
          onError: (err) => {
            if (!finalizedRef.current) {
              finalizedRef.current = true
              setLoading(false)
              const detail = err.message
              setError({
                message: typeof detail === 'string' ? detail : JSON.stringify(detail),
                code: err.code,
              })
            }
          },
        }
      )
    } catch (err) {
      console.error('Failed to start analysis:', err)
      setLoading(false)
      const detail = err.response?.data?.error?.message || err.response?.data?.detail || err.message || 'Failed to start analysis'
      setError({ message: typeof detail === 'string' ? detail : JSON.stringify(detail) })
    }
  }, [query, kbId, loading, enableWebSearch, selectedProvider, selectedModel, startAnalysis])

  // KB embedding-space pin check
  const kbEmbeddingPin = selectedKb?.embedding_model || null
  const embeddingMismatch = !!kbEmbeddingPin && selectedEmbeddingModel !== kbEmbeddingPin

  const currentTraceEvents = loading ? traceEvents : (analysis?.trace || traceEvents)

  const recoveryRuns = currentTraceEvents
    .filter(e => e.event && Object.hasOwn(RECOVERY_STRATEGY_LABELS, e.event))
    .map(e => ({
      strategy: RECOVERY_STRATEGY_LABELS[e.event],
      reason: e.data?.message || 'Threshold checks failed, attempting adaptive healing',
      result: 'Context augmented, re-evaluating reliability',
      success: true,
    }))

  return (
    <AppLayout>
      <div className="lx-workbench">
        <QueryPanel
          query={query}
          setQuery={setQuery}
          kbId={kbId}
          setKbId={setKbId}
          loading={loading}
          handleSubmit={handleSubmit}
          handleReset={handleReset}
          handlePresetSelect={handlePresetSelect}
          error={error}
          dismissError={() => setError(null)}
          selectedProvider={selectedProvider}
          setSelectedProvider={setSelectedProvider}
          selectedModel={selectedModel}
          setSelectedModel={setSelectedModel}
          selectedEmbeddingModel={selectedEmbeddingModel}
          embedding={embeddingInfo}
          enableWebSearch={enableWebSearch}
          setEnableWebSearch={setEnableWebSearch}
          providersData={providersData}
          elapsedSec={elapsedSec}
          activeProviderInfo={activeProviderInfo}
          availableModels={availableModels}
          refetchProviders={refetchProviders}
          providersPending={providersPending}
          providersFailed={providersFailed}
          selectedKb={selectedKb}
          knowledgeBases={knowledgeBases}
          kbEmbeddingPin={kbEmbeddingPin}
          embeddingMismatch={embeddingMismatch}
        />

        <ResultsPanel
          analysis={analysis}
          loading={loading}
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          currentTraceEvents={currentTraceEvents}
          recoveryRuns={recoveryRuns}
          query={query}
          enableWebSearch={enableWebSearch}
          selectedProvider={selectedProvider}
          selectedModel={selectedModel}
          selectedEmbeddingModel={selectedEmbeddingModel}
          analysisStatus={analysis?.status}
        />
      </div>
    </AppLayout>
  )
}