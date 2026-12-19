/**
 * CiteLatch — landing page content.
 *
 * Every string on the marketing page lives here so the components stay
 * presentational and the copy can be reviewed in one place.
 *
 * Split by section. Each module owns one export; `data/index.js` re-exports
 * them for the components that want a single import.
 *
 * Benchmark figures carry their provenance in the `note` field. CiteLatch's
 * own numbers are measured on the internal reliability fixture documented in
 * `docs/evaluation/`; competitor figures are published literature values.
 * Do not add a number without a source.
 */

/**
 * The hero copy and its measurement footnote.
 */
export const HERO = {
  headline: ['Check what', 'your sources', 'support.'],
  lede:
    'Ask a question about your documents. CiteLatch checks individual claims against the passages it finds and can retry or abstain when evidence is weak.',
  note: {
    text: 'In a 33-question test, retrieval found the expected text for 26 of 27 answerable questions.',
    href: 'https://github.com/MaithreshVaddi-27/Citelatch/blob/feature/citelatch-rebrand/docs/engineering/benchmark-results/eval_accuracy_gemma3_1b.json',
    linkText: 'View the evaluation results',
  },
}

/**
 * Two claims taken from two measured runs.
 *
 * The first is claim five of q012 in the frozen 27-query reliability baseline
 * (config 1.29, gemma3:1b + CRAFT). The second is the contradicted claim of
 * q011 in the same frozen baseline run under the MLX model (config 1.28).
 *
 * The document reference and the SHA-256 root hash are the real ones,
 * recorded at ingestion from
 * `apps/api/tests/eval/fixtures/corpus/`. The retrieval score is the real
 * score that segment carried in that run.
 */
export const HERO_RECORDS = [
  {
    index: 'q012 · claim 5 of 5',
    claim: 'Default request rate limit: 50 requests per second per tenant',
    citation: 'limits-2025.txt · chunk 0',
    hash: '9dccc0bfdbfa9f19…2a9b9ab5',
    status: 'supported',
    metric: { label: 'retrieval', value: '0.670' },
    sealed: true,
  },
  {
    index: 'mlx q011 · claim 1 of 1',
    claim: 'Default token lifetime is 14 days',
    citation: 'service-api.md · chunk 0',
    hash: '726570e5475034a4…61b6b5d',
    status: 'contradicted',
    metric: { label: 'retrieval', value: '0.712' },
    conflict:
      'The sources disagree. The limits file says 14 days. The verifier used the API guide, which says 30 days.',
    sealed: true,
  },
]
