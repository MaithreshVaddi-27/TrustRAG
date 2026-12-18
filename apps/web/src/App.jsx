import { lazy, Suspense, useEffect } from 'react'
import { Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { useAuthStore } from '@/store/authStore'
import { authService } from '@/services/auth'
import ErrorBoundary from '@/components/shared/ErrorBoundary'
import { ThinkingOrbs } from '@/components/workbench/ThinkingOrbs'

// Public Landing page
const LandingPage = lazy(() => import('@/pages/LandingPage'))

// Auth pages
const LoginPage    = lazy(() => import('@/pages/LoginPage'))
const RegisterPage = lazy(() => import('@/pages/RegisterPage'))

// App pages
const DashboardPage      = lazy(() => import('@/pages/DashboardPage'))
const PlaygroundPage     = lazy(() => import('@/pages/PlaygroundPage'))
const KnowledgeBasesPage = lazy(() => import('@/pages/KnowledgeBasesPage'))
const DocumentPage       = lazy(() => import('@/pages/DocumentPage'))
const EvidencePage       = lazy(() => import('@/pages/EvidencePage'))
const ClaimsPage         = lazy(() => import('@/pages/ClaimsPage'))
const ConflictsPage      = lazy(() => import('@/pages/ConflictsPage'))
const SettingsPage       = lazy(() => import('@/pages/SettingsPage'))
const TracePage          = lazy(() => import('@/pages/TracePage'))
const NotFoundPage       = lazy(() => import('@/pages/NotFoundPage'))

function PageLoading() {
  return (
    <div className="min-h-screen supports-[min-height:100dvh]:min-h-dvh bg-surface-950 flex flex-col items-center justify-center">
      <div className="flex items-center gap-3 px-5 py-3 rounded-2xl bg-surface-900 border border-slate-800 shadow-2xl">
        <ThinkingOrbs size="md" />
        <span className="text-sm font-medium text-slate-300">Loading module...</span>
      </div>
    </div>
  )
}

/**
 * RequireAuth — redirects to /login if no token is present.
 *
 * The token is validated client-side for expiry only; the server
 * validates the signature on every request, and a 401 clears the session
 * in the Axios interceptor, which drops the user back here.
 */
function RequireAuth({ children }) {
  const { isAuthenticated, sessionRestoring } = useAuthStore()
  // Cookie-session restore in flight (page reload): wait, don't bounce.
  if (sessionRestoring && !isAuthenticated) {
    return <PageLoading />
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }
  return children
}

/**
 * RedirectIfAuth — redirects authenticated users away from login/register.
 */
function RedirectIfAuth({ children }) {
  const { isAuthenticated, sessionRestoring } = useAuthStore()
  if (sessionRestoring && !isAuthenticated) {
    return <PageLoading />
  }
  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />
  }
  return children
}

/**
 * Wraps a route element in a location-keyed ErrorBoundary + per-route Suspense
 * so a chunk load or render crash replaces only its route and resets on navigation.
 */
function RouteBoundary({ children }) {
  const { pathname } = useLocation()
  return (
    <ErrorBoundary key={pathname}>
      <Suspense fallback={<PageLoading />}>{children}</Suspense>
    </ErrorBoundary>
  )
}

function guarded(element) {
  return <RouteBoundary>{element}</RouteBoundary>
}

const PATH_TITLES = {
  '/': 'CiteLatch: Claim-Level Verification and Selective Abstention in Local Retrieval-Augmented Generation',
  '/login': 'Sign In — CiteLatch',
  '/register': 'Create Account — CiteLatch',
  '/dashboard': 'Dashboard — CiteLatch',
  '/playground': 'Playground — CiteLatch',
  '/knowledge-bases': 'Knowledge Bases — CiteLatch',
  '/evidence': 'Evidence Vault — CiteLatch',
  '/claims': 'Claim Inspector — CiteLatch',
  '/conflicts': 'Source & Claim Conflicts — CiteLatch',
  '/settings': 'Settings — CiteLatch',
}

function TitleSync() {
  const { pathname } = useLocation()
  useEffect(() => {
    const title = PATH_TITLES[pathname]
    if (title) document.title = title
    else if (pathname.startsWith('/traces/')) document.title = 'Execution Trace — CiteLatch'
    else if (pathname.startsWith('/documents/')) document.title = 'Document — CiteLatch'
  }, [pathname])
  return null
}

export default function App() {
  // Restore the httpOnly cookie session once on load (memory token is gone
  // after reload; the cookie is the durable credential).
  useEffect(() => {
    void authService.restoreSession()
  }, [])

  return (
    <>
      <TitleSync />
      <Routes>
        {/* ── Public ──────────────────────────────────────────── */}
        <Route path="/"         element={guarded(<LandingPage />)} />
        <Route path="/login"    element={guarded(<RedirectIfAuth><LoginPage /></RedirectIfAuth>)} />
        <Route path="/register" element={guarded(<RedirectIfAuth><RegisterPage /></RedirectIfAuth>)} />

        {/* ── Protected ───────────────────────────────────────── */}
        <Route path="/dashboard"       element={guarded(<RequireAuth><DashboardPage /></RequireAuth>)} />
        <Route path="/playground"      element={guarded(<RequireAuth><PlaygroundPage /></RequireAuth>)} />
        <Route path="/knowledge-bases" element={guarded(<RequireAuth><KnowledgeBasesPage /></RequireAuth>)} />
        <Route path="/documents/:id"  element={guarded(<RequireAuth><DocumentPage /></RequireAuth>)} />
        <Route path="/evidence"        element={guarded(<RequireAuth><EvidencePage /></RequireAuth>)} />
        <Route path="/claims"          element={guarded(<RequireAuth><ClaimsPage /></RequireAuth>)} />
        <Route path="/conflicts"       element={guarded(<RequireAuth><ConflictsPage /></RequireAuth>)} />
        <Route path="/settings"        element={guarded(<RequireAuth><SettingsPage /></RequireAuth>)} />
        <Route path="/traces/:id"      element={guarded(<RequireAuth><TracePage /></RequireAuth>)} />

        {/* ── Fallback ────────────────────────────────────────── */}
        <Route path="*" element={guarded(<NotFoundPage />)} />
      </Routes>
    </>
  )
}
