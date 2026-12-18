import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, Pause, Play, RefreshCw } from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'
import AppLayout from '@/layouts/AppLayout'
import PageHeader from '@/components/shared/PageHeader'
import { StatStrip } from '@/components/dashboard/StatStrip'
import { ReliabilityChart } from '@/components/dashboard/ReliabilityChart'
import { ClaimDistributionChart } from '@/components/dashboard/ClaimDistributionChart'
import { ActivityFeed } from '@/components/dashboard/ActivityFeed'
import { AttentionPanel } from '@/components/dashboard/AttentionPanel'
import { WorkspacePanel } from '@/components/dashboard/WorkspacePanel'
import { PipelineArchitecture } from '@/components/dashboard/PipelineArchitecture'
import { DashboardSkeleton } from '@/components/dashboard/DashboardSkeleton'
import { ThinkingOrbs } from '@/components/workbench/ThinkingOrbs'
import { kbService, analysisService, claimService, conflictService } from '@/services/api'
import { normalizeClaimState, normalizeScore } from '@/lib/claimState'

/**
 * DashboardPage — the operator's overview.
 *
 * Four questions, in order of how much they matter:
 *
 *   1. What needs my attention?      — AttentionPanel
 *   2. How is the corpus doing?       — StatStrip, WorkspacePanel
 *   3. Is reliability holding?        — the two charts
 *   4. What has happened lately?      — ActivityFeed
 *
 * The pipeline primer is only shown to a workspace that has not run
 * anything yet. After the first run it is noise, and it is duplicated by
 * the playground's own empty state.
 */
export default function DashboardPage() {
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [historyWindow, setHistoryWindow] = useState('10') // '10' | '20' | 'all'

  const {
    data: analyses = [],
    refetch: refetchAnalyses,
    isFetching: isFetchingAnalyses,
    isLoading: isLoadingAnalyses,
    isError: isErrorAnalyses,
    error: analysesError,
    dataUpdatedAt: analysesUpdatedAt,
  } = useQuery({
    queryKey: ['analyses'],
    queryFn: analysisService.list,
    refetchInterval: autoRefresh ? 5000 : false,
  })

  const {
    data: claims = [],
    refetch: refetchClaims,
    isFetching: isFetchingClaims,
    isLoading: isLoadingClaims,
    isError: isErrorClaims,
    error: claimsError,
    dataUpdatedAt: claimsUpdatedAt,
  } = useQuery({
    queryKey: ['all-claims'],
    queryFn: claimService.list,
    refetchInterval: autoRefresh ? 15000 : false,
  })

  const {
    data: conflicts = [],
    refetch: refetchConflicts,
    isLoading: isLoadingConflicts,
    isFetching: isFetchingConflicts,
    isError: isErrorConflicts,
    error: conflictsError,
    dataUpdatedAt: conflictsUpdatedAt,
  } = useQuery({
    queryKey: ['all-conflicts'],
    queryFn: conflictService.list,
    refetchInterval: autoRefresh ? 15000 : false,
  })

  const {
    data: kbs = [],
    refetch: refetchKbs,
    isFetching: isFetchingKbs,
    isLoading: isLoadingKbs,
    isError: isErrorKbs,
    error: kbsError,
    dataUpdatedAt: kbsUpdatedAt,
  } = useQuery({
    queryKey: ['knowledgeBases'],
    queryFn: kbService.list,
    refetchInterval: autoRefresh ? 30000 : false,
  })

  // First paint shows layout-matching skeletons rather than a false "0" state.
  const isInitialLoad = isLoadingAnalyses || isLoadingClaims || isLoadingKbs || isLoadingConflicts
  const syncing = isFetchingAnalyses || isFetchingClaims || isFetchingKbs || isFetchingConflicts

  const failedFeeds = [
    isErrorAnalyses && 'runs',
    isErrorKbs && 'collections',
    isErrorClaims && 'claims',
    isErrorConflicts && 'conflicts',
  ].filter(Boolean)
  const loadError = analysesError || kbsError || claimsError || conflictsError
  const hasLoadError = failedFeeds.length > 0

  // The least fresh feed decides when the workspace is genuinely current.
  // A timestamp that ticks on a timer measures the clock, not the data.
  const stamps = [analysesUpdatedAt, claimsUpdatedAt, conflictsUpdatedAt, kbsUpdatedAt].filter(
    Boolean,
  )
  const lastSync = stamps.length === 4 ? Math.min(...stamps) : null

  const handleManualSync = () => {
    refetchAnalyses()
    refetchClaims()
    refetchConflicts()
    refetchKbs()
  }

  const stats = useMemo(() => {
    const totalDocs = kbs.reduce((sum, kb) => sum + (kb.document_count || 0), 0)

    // A run that abstained scores zero because there was no answer, not
    // because the answer was unreliable. Averaging those into "mean
    // reliability" would conflate "no answer" with "a bad answer".
    // Funnel through normalizeScore: backend may send 0–1 or 0–100, and
    // averaging raw values would corrupt the mean when scales mix.
    const answeredScores = analyses
      .filter((analysis) => analysis.status === 'completed')
      .map((a) => normalizeScore(a.reliability?.score))
      .filter((s) => s !== null)
    const meanScore = answeredScores.length
      ? answeredScores.reduce((sum, s) => sum + s, 0) / answeredScores.length
      : null

    let supported = 0
    let contradicted = 0
    let neutral = 0
    let unchecked = 0

    claims.forEach((claim) => {
      const state = normalizeClaimState(claim)
      if (state === 'SUPPORTED' || state === 'VERIFIED') supported += 1
      else if (state === 'CONTRADICTED') contradicted += 1
      else if (state === 'NEUTRAL' && (claim.state || claim.status || claim.verification_status)) neutral += 1
      else unchecked += 1
    })

    const totalClaims = claims.length
    const answered = analyses.filter((a) => a.status === 'completed').length
    const abstained = analyses.filter((a) => a.status === 'abstained').length
    const failed = analyses.filter(
      (a) => a.status === 'failed' || a.status === 'outage',
    ).length
    const running = analyses.filter(
      (a) => a.status === 'pending' || a.status === 'processing',
    ).length

    // The second line of the figure states what happened to the runs, not
    // what they are. A run that abstained still happened.
    const analysisMeta = (() => {
      if (analyses.length === 0) return 'No runs yet'
      const parts = []
      if (answered) parts.push(`${answered} answered`)
      if (abstained + failed) parts.push(`${abstained + failed} without an answer`)
      if (running) parts.push(`${running} running`)
      return parts.join(' · ') || 'No runs yet'
    })()

    const kbNames = Object.fromEntries(kbs.map((kb) => [kb.id, kb.name]))

    // The last run against each collection, so the workspace table can say
    // whether a collection has been exercised recently.
    const lastRunByKb = {}
    for (const analysis of analyses) {
      const id = analysis.knowledge_base_id
      if (!id || lastRunByKb[id] || !Number.isFinite(Date.parse(analysis.created_at))) continue
      lastRunByKb[id] = {
        label: formatDistanceToNow(new Date(analysis.created_at)) + ' ago',
        at: analysis.created_at,
      }
    }

    return {
      outcomes: [
        { name: 'Answered', count: answered, color: 'var(--color-silver-200)' },
        { name: 'Abstained', count: abstained, color: 'var(--color-silver-500)' },
        { name: 'Failed', count: failed, color: 'var(--color-crimson-400)' },
        { name: 'Running', count: running, color: 'var(--color-silver-400)' },
      ],
      figures: {
        'knowledge-bases': {
          value: kbs.length,
          meta: `${totalDocs} ${totalDocs === 1 ? 'document' : 'documents'} in collections`,
        },
        analyses: {
          value: analyses.length,
          meta: analysisMeta,
          alarm: failed > 0,
        },
        reliability: {
          value: meanScore == null ? '—' : `${(meanScore * 100).toFixed(1)}%`,
          meta:
            meanScore == null
              ? 'No verified answers yet'
              : `Based on ${answeredScores.length} ${answeredScores.length === 1 ? 'answer' : 'answers'}`,
        },
        claims: {
          value: totalClaims,
          meta: totalClaims
            ? `${supported} supported · ${contradicted} contradicted`
            : 'No claims decomposed yet',
          alarm: contradicted > 0,
        },
      },
      chart: {
        supportedClaims: supported,
        neutralClaims: neutral,
        uncheckedClaims: unchecked,
        contradictedClaims: contradicted,
        totalClaimsCount: totalClaims,
        supportedRate: totalClaims ? Math.round((supported / totalClaims) * 100) : 0,
      },
      attention: {
        conflicts,
        contradictedClaims: contradicted,
        failedRuns: failed,
      },
      lastRunByKb,
      kbNames,
      hasActivity: analyses.length > 0,
      hasDocuments: totalDocs > 0,
    }
  }, [kbs, analyses, claims, conflicts])

  const syncLabel = lastSync
    ? `Oldest update ${new Date(lastSync).toLocaleTimeString()}`
    : 'Never synced'

  return (
    <AppLayout>
      <div className="lx-page lx-stack">
        <PageHeader
          title="Overview"
          description={
            !isInitialLoad && !hasLoadError && !stats.hasActivity && !claims.length && !conflicts.length
              ? 'Your recent questions and verification results will appear here.'
              : 'Showing up to 50 recent runs, 50 claims, 50 conflicts and 200 collections.'
          }
          countLabel={
            <span className="inline-flex items-center gap-1.5">
              <span
                className={`lx-dot${autoRefresh && !hasLoadError && lastSync ? ' lx-dot--live' : ''}`}
                aria-hidden="true"
              />
              {hasLoadError ? 'Incomplete' : !lastSync ? 'Updating' : autoRefresh ? 'Live' : 'Paused'}
            </span>
          }
          actions={
            <>
              <span className="lx-micro basis-full tabular-nums sm:basis-auto">{syncLabel}</span>
              <button
                type="button"
                onClick={handleManualSync}
                disabled={syncing}
                className="lx-btn lx-btn--secondary"
                title="Refresh every feed"
              >
                {syncing ? (
                  <ThinkingOrbs size="sm" />
                ) : (
                  <RefreshCw size={13} strokeWidth={1.75} aria-hidden="true" />
                )}
                <span>Sync now</span>
              </button>

              <button
                type="button"
                onClick={() => setAutoRefresh((previous) => !previous)}
                className="lx-btn lx-btn--quiet"
                aria-pressed={autoRefresh}
              >
                {autoRefresh ? <Pause size={14} aria-hidden="true" /> : <Play size={14} aria-hidden="true" />}
                {autoRefresh ? 'Pause' : 'Go live'}
              </button>
            </>
          }
        />

        {hasLoadError && !isInitialLoad && (
          <div className="lx-message lx-message--alarm" role="alert">
            <AlertTriangle size={15} strokeWidth={1.75} className="lx-message__icon" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <span className="lx-message__title">Could not update {failedFeeds.join(', ')}</span>
              <span className="lx-message__body">
                {loadError?.message ||
                  'An unexpected error occurred. Metrics below may be incomplete.'}
              </span>
              {lastSync && <span className="lx-message__body">Showing previously loaded data for affected feeds.</span>}
            </div>
            <button
              type="button"
              onClick={handleManualSync}
              className="lx-btn lx-btn--secondary shrink-0"
            >
              Retry
            </button>
          </div>
        )}

        {isInitialLoad ? (
          <DashboardSkeleton />
        ) : hasLoadError && !lastSync ? null : (
          <>
            {!hasLoadError && !stats.hasActivity && kbs.length > 0 && (
              <section className="lx-panel-block">
                <div className="lx-panel-block__body flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <h2 className="lx-panel-block__title">
                      {stats.hasDocuments ? 'Ask your first question' : 'Add your first document'}
                    </h2>
                    <p className="lx-body-sm mt-2">
                      {stats.hasDocuments
                        ? 'Choose a collection with an indexed document in Playground.'
                        : 'Open a collection and upload a document to use as evidence.'}
                    </p>
                  </div>
                  <Link className="lx-btn lx-btn--primary" to={stats.hasDocuments ? '/playground' : '/knowledge-bases'}>
                    {stats.hasDocuments ? 'Open Playground' : 'Open collections'}
                  </Link>
                </div>
              </section>
            )}
            {!stats.hasActivity && <WorkspacePanel kbs={kbs} lastRunByKb={stats.lastRunByKb} />}
            <StatStrip stats={stats} />
            {!hasLoadError && (stats.hasActivity || conflicts.length > 0 || stats.attention.contradictedClaims > 0) && (
              <AttentionPanel {...stats.attention} />
            )}

            {stats.hasActivity && (
              <>
                <div className="lx-grid-wide-narrow">
                  <ReliabilityChart
                    analyses={analyses}
                    historyWindow={historyWindow}
                    setHistoryWindow={setHistoryWindow}
                  />
                  <ClaimDistributionChart stats={stats.chart} />
                </div>
                <ActivityFeed analyses={analyses} kbNames={stats.kbNames} />
                <WorkspacePanel kbs={kbs} lastRunByKb={stats.lastRunByKb} />
              </>
            )}

            {/* The primer is for a workspace that has not run anything yet. */}
            {!hasLoadError && !stats.hasActivity && <PipelineArchitecture />}
          </>
        )}
      </div>
    </AppLayout>
  )
}
