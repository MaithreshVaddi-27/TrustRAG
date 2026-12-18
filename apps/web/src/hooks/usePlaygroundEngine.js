import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { modelService } from '@/services/api'

function readPlaygroundEngine() {
  try {
    const raw = localStorage.getItem('trustrag.playground.engine')
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

/**
 * Shared engine telemetry hook for Navbar and EngineTelemetry.
 * Deduplicates provider registry queries via React Query and keeps
 * playground selection overrides synchronized across tabs/components.
 */
export function usePlaygroundEngine() {
  const [playgroundEngine, setPlaygroundEngine] = useState(readPlaygroundEngine)

  useEffect(() => {
    const sync = () => setPlaygroundEngine(readPlaygroundEngine())
    window.addEventListener('trustrag:engine-change', sync)
    window.addEventListener('storage', sync)
    return () => {
      window.removeEventListener('trustrag:engine-change', sync)
      window.removeEventListener('storage', sync)
    }
  }, [])

  const { data: providersData } = useQuery({
    queryKey: ['model-providers'],
    queryFn: modelService.getProviders,
    staleTime: 30000,
  })

  const serverProvider = providersData?.active_provider
  const serverModel = providersData?.active_model
  const effProvider = playgroundEngine?.provider || serverProvider
  const hasExplicitProvider = Boolean(
    playgroundEngine?.provider && playgroundEngine.provider !== serverProvider,
  )
  const effModel = hasExplicitProvider
    ? playgroundEngine.model || ''
    : playgroundEngine?.model || serverModel
  const isEngineOverride = Boolean(
    playgroundEngine?.model && playgroundEngine.model !== serverModel,
  )
  const effEmbeddingModel = providersData?.active_embedding_model || null
  const hardware = providersData?.hardware
  const acceleratorLabel = { mps: 'Metal (MPS)', cuda: 'CUDA GPU', cpu: 'CPU' }[hardware?.accelerator] || 'Hardware unknown'
  const memory = hardware?.memory?.total_gb
  const hardwareTitle = [
    hardware?.accelerator_name || acceleratorLabel,
    Number.isFinite(memory) && memory > 0 ? 'Memory ' + memory + ' GB' : null,
  ].filter(Boolean).join(' · ')

  return {
    providersData,
    effProvider,
    effModel,
    isEngineOverride,
    effEmbeddingModel,
    acceleratorLabel,
    hardwareTitle,
  }
}
