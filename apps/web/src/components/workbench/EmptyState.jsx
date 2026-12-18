import { Database, Cpu, Brain, ShieldCheck, Sparkles, Globe, Terminal } from 'lucide-react'

/**
 * EmptyState — what the playground does before you ask it anything.
 *
 * The five pipeline stages are ordered, and the order is the information, so
 * they read as plates in a stack rather than five equal cards. A row of
 * equal cards makes the reader hunt for the stage that matters; a stack
 * says "this is the sequence, and it runs in this order".
 */
const PIPELINE_PREVIEW = [
  {
    step: '01',
    title: 'Hybrid retrieval',
    tag: 'Dense + BM25',
    desc: 'Find passages using both meaning and keyword matches.',
    icon: Database,
  },
  {
    step: '02',
    title: 'Evidence synthesis',
    tag: 'Strict grounding',
    desc: 'The selected model drafts an answer from the retrieved passages.',
    icon: Cpu,
  },
  {
    step: '03',
    title: 'Claim extraction',
    tag: 'Individual claims',
    desc: 'Identify statements in the draft that can be checked against the sources.',
    icon: Brain,
  },
  {
    step: '04',
    title: 'Evidence review',
    tag: 'Claim support',
    desc: 'Check whether the evidence supports, contradicts or leaves each claim unresolved.',
    icon: ShieldCheck,
  },
  {
    step: '05',
    title: 'Answer or abstain',
    tag: 'Bounded retries',
    desc: 'When evidence is weak, CiteLatch can search again, revise the draft or withhold the answer.',
    icon: Sparkles,
  },
]

export function EmptyState({ enableWebSearch = false }) {
  return (
    // This pane scrolls, and it holds no focusable children of its own —
    // so without a tab stop a keyboard user cannot scroll it. WCAG 2.1.1.
    /* eslint-disable jsx-a11y/no-noninteractive-tabindex -- scrollable region tab stop (WCAG 2.1.1) */
    <div
      className="flex min-h-0 flex-1 flex-col overflow-y-auto"
      role="region"
      aria-label="Verification workbench"
      tabIndex={0}
    >
      {/* eslint-enable jsx-a11y/no-noninteractive-tabindex */}
      <div className="px-5 py-8 sm:px-8 sm:py-10">
        <div className="mx-auto w-full max-w-3xl space-y-8">
          <div>
            <p className="lx-micro flex items-center gap-2">
              Interactive verification workbench
            </p>

            <h2 className="lx-h2 mt-3">Awaiting a query</h2>

            <p className="lx-body mt-3 max-w-[62ch]">
              Choose a collection and a model, then ask a question. Review the answer alongside its sources, claim checks and run trace.
            </p>
          </div>

          <div>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <h3 className="lx-workbench__label !mb-0 flex items-center gap-2">
                How your question is checked
              </h3>
            </div>

            <div className="lx-layers">
              {PIPELINE_PREVIEW.map((phase) => {
                const Icon = phase.icon
                return (
                  <article key={phase.step} className="lx-layer">
                    <span className="lx-layer__index">{phase.step}</span>

                    <div>
                      <h4 className="lx-layer__title">
                        <Icon
                          size={16}
                          strokeWidth={1.5}
                          className="lx-layer__icon"
                          aria-hidden="true"
                        />
                        {phase.title}
                      </h4>
                      <p className="lx-layer__desc">{phase.desc}</p>
                      <div className="lx-layer__tags">
                        <span className="lx-layer__tag">{phase.tag}</span>
                      </div>
                    </div>

                    <div className="lx-layer__spec">
                      <div className="lx-layer__spec-row">
                        <span className="lx-layer__spec-key">Stage</span>
                        <span className="lx-layer__spec-val">{phase.step}</span>
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[color:var(--rule-faint)] pt-5">
            <p className="lx-micro flex items-center gap-2">
              <Terminal size={13} strokeWidth={1.75} aria-hidden="true" />
              Use Ctrl + Enter or ⌘ + Enter in the query field to run.
            </p>

            {enableWebSearch && (
              <span className="lx-chip">
                <Globe size={11} strokeWidth={1.75} aria-hidden="true" />
                MCP web grounding enabled
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
