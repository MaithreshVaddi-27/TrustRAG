import { useState } from 'react'
import { modelService } from '@/services/api'
import { Cpu, ServerOff, RotateCcw, Cloud } from 'lucide-react'

/**
 * AIEngineSelector — which model runs the reasoning.
 *
 * A segmented control for the provider, a select for the model. The
 * selected provider carries crimson on its lower edge, which is the one
 * place crimson means "this is the active choice".
 */
const PROVIDERS = [
  { key: 'ollama', label: 'Ollama' },
  { key: 'llama_cpp', label: 'llama.cpp' },
  { key: 'mlx', label: 'MLX' },
  { key: 'gemini', label: 'Gemini' },
]

const OFFLINE_MESSAGES = {
  ollama: (
    <>
      Run <code>ollama serve</code> in a terminal, then recheck.
    </>
  ),
  llama_cpp: (
    <>
      Enable the local server in Llama App or start llama.cpp, then recheck.
    </>
  ),
  mlx: (
    <>
      Run <code>mlx_lm.server</code> in a terminal on Apple Silicon, then recheck.
    </>
  ),
}

export function AIEngineSelector({
  selectedProvider,
  setSelectedProvider,
  activeProviderInfo,
  availableModels,
  selectedModel,
  setSelectedModel,
  loading,
  providersPending,
  providersFailed,
  refetchProviders,
}) {
  const cloud = selectedProvider === 'gemini'
  const isOffline = providersFailed || (!cloud && activeProviderInfo?.connected === false)
  const engineState = providersPending ? 'Detecting'
    : providersFailed || !activeProviderInfo ? 'Unavailable'
    : cloud ? (activeProviderInfo.configured ? 'Key configured' : 'Key missing')
    : activeProviderInfo.connected ? 'Connected' : isOffline ? 'Offline' : 'Unknown'

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <span className="lx-workbench__label !mb-0 flex items-center gap-2">
          <Cpu size={14} strokeWidth={1.5} aria-hidden="true" className="text-silver-500" />
          AI engine
        </span>
        <span
          className={`lx-chip${isOffline && !providersPending ? ' lx-chip--alarm' : ''}`}
          role="status"
        >
          {engineState}
        </span>
      </div>

      {isOffline && (
        <div className="lx-message lx-message--alarm" role="alert">
          <ServerOff size={14} strokeWidth={1.75} className="lx-message__icon" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <span className="lx-message__title">{providersFailed ? 'Provider registry unavailable' : 'Inference server offline'}</span>
            <span className="lx-message__body">
              {selectedProvider && !providersFailed
                ? OFFLINE_MESSAGES[selectedProvider] ||
                  'Start the inference server, then recheck.'
                : 'The provider registry could not be read. Check that the API server is running, then recheck.'}
            </span>
          </div>
          <button
            type="button"
            onClick={refetchProviders}
            disabled={loading}
            className="lx-btn lx-btn--secondary shrink-0"
          >
            <RotateCcw size={12} strokeWidth={1.75} aria-hidden="true" />
            <span>Recheck</span>
          </button>
        </div>
      )}

      <div className="lx-tabs !grid !w-full !grid-cols-2" role="group" aria-label="Inference provider">
        {PROVIDERS.map((provider) => {
          const selected = selectedProvider === provider.key
          const Icon = provider.key === 'gemini' ? Cloud : null
          return (
            <button
              key={provider.key}
              type="button"
              onClick={() => setSelectedProvider(provider.key)}
              disabled={loading}
              aria-pressed={selected}
              className="lx-tab"
            >
              {Icon && <Icon size={12} strokeWidth={1.5} aria-hidden="true" />}
              {provider.label}
            </button>
          )
        })}
      </div>

      {!providersFailed && !providersPending && activeProviderInfo && (
        cloud ? (
          <GeminiAccess key={activeProviderInfo.default_model} info={activeProviderInfo} />
        ) : (
          <p className="lx-micro break-all">{activeProviderInfo.base_url}</p>
        )
      )}

      <div className="flex items-center justify-between gap-2">
        <label className="lx-workbench__label !mb-0" htmlFor="ai-engine-model-select">
          Model
        </label>
        <button
          type="button"
          onClick={refetchProviders}
          disabled={loading}
          className="lx-icon-btn h-10 w-10"
          title="Refresh the model list"
          aria-label="Refresh the model list"
        >
          <RotateCcw size={12} strokeWidth={1.75} aria-hidden="true" />
        </button>
      </div>

      {!cloud && !providersPending && !providersFailed && activeProviderInfo?.connected && !availableModels.length && (
        <p role="status" className="lx-body-sm">
          The server is connected but has no models available. Add a chat model and refresh the list.
        </p>
      )}

      <select
        id="ai-engine-model-select"
        name="selectedModel"
        aria-label="Select the AI engine model"
        value={selectedModel}
        onChange={(event) => setSelectedModel(event.target.value)}
        disabled={loading || !selectedProvider || providersFailed || !availableModels.length}
        className="lx-control font-mono text-[0.8125rem]"
      >
        {availableModels.length === 0 ? (
          <option value="">
            {selectedProvider
              ? 'No models discovered — check the server'
              : 'Detecting the active engine…'}
          </option>
        ) : (
          availableModels.map((model) => (
            <option key={model} value={model}>
              {model}
            </option>
          ))
        )}
      </select>
    </div>
  )
}

function GeminiAccess({ info }) {
  const [check, setCheck] = useState(null)
  if (!info.adapter_installed || !info.configured) {
    return (
      <p className="lx-message lx-message--alarm" role="alert">
        {!info.adapter_installed
          ? 'Install the cloud extra in the API environment, then restart the API.'
          : 'Set GEMINI_API_KEY in the private root .env and restart the API.'}
      </p>
    )
  }

  async function verify() {
    setCheck({ pending: true })
    try {
      const result = await modelService.checkGemini()
      setCheck({ message: `Access confirmed for ${result.model}` })
    } catch (error) {
      setCheck({ error: true, message: error.message || 'Model access could not be confirmed.' })
    }
  }

  return (
    <div className="space-y-2 rounded-lg border border-[var(--rule)] p-3">
      <p className="lx-body-sm">Gemini receives the query and retrieved text when you run an analysis.</p>
      <button type="button" disabled={check?.pending} onClick={verify} className="lx-btn lx-btn--secondary">
        <Cloud size={14} aria-hidden="true" />
        {check?.pending ? 'Checking access…' : 'Check Gemini access'}
      </button>
      <p role={check?.error ? 'alert' : 'status'} className={check?.error ? 'lx-body-sm text-crimson-300' : 'lx-micro'}>
        {check?.message || `Checks ${info.default_model} without sending a query.`}
      </p>
    </div>
  )
}
