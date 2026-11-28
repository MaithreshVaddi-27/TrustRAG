/**
 * Safe URL validation for model-generated markdown links and web evidence citations.
 * Blocks javascript:, data:, vbscript:, and other non-HTTP(S) schemes.
 */
export function isSafeHttpUrl(rawUrl, { allowRelative = false } = {}) {
  if (!rawUrl || typeof rawUrl !== 'string') return false
  const trimmed = rawUrl.trim()
  if (!trimmed) return false

  if (allowRelative && (trimmed.startsWith('/') || trimmed.startsWith('#'))) {
    // Reject protocol-relative //evil.example
    return !trimmed.startsWith('//')
  }

  try {
    const parsed = new URL(trimmed)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}
