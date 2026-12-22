// Offline only. Inputs are capability labels observed by the caller, never credentials or PR content.
const reads = {
  metadata: ['metadata'], files: ['metadata', 'files'], diff: ['metadata', 'files', 'diff'],
  commits: ['metadata', 'commits'], comments: ['metadata', 'comments'],
  threads: ['metadata', 'threads', 'thread-comments']
}
const writes = {
  comment: ['comments'], reply: ['threads', 'thread-comments'],
  inline: ['files', 'diff', 'threads', 'thread-comments'],
  pending: ['files', 'diff', 'reviews', 'review-comments'],
  submit: ['files', 'diff', 'reviews', 'review-comments'],
  resolve: ['threads', 'thread-comments'], unresolve: ['threads', 'thread-comments']
}

// A route is a candidate only. The caller must check live target, data completeness and approval.
export function planGitHub({ operation, phase, host, cliChosen, cli } = {}) {
  const preview = { authorized: false, executed: false, route: null }
  const write = typeof operation === 'string' && Object.hasOwn(writes, operation)
  if (!write && (typeof operation !== 'string' || !Object.hasOwn(reads, operation))) {
    return { ...preview, decision: 'unsupported' }
  }
  const required = write ? ['metadata', ...writes[operation], operation] : reads[operation].slice()
  const result = { ...preview, required, access: write ? 'write' : 'read' }
  if (phase !== 'fresh') return { ...result, decision: 'reconcile-first' }
  function assess(provider) {
    if (provider?.state === 'unavailable') return 'missing-capability'
    if (provider?.state === 'unauthenticated') return 'credentials_missing'
    if (provider?.state === 'denied') return 'auth_failed'
    if (provider?.state !== 'ready' || !Array.isArray(provider.capabilities) ||
        !provider.capabilities.every(id => typeof id === 'string')) return 'unverified'
    return required.every(id => provider.capabilities.includes(id)) ? 'ready' : 'missing-capability'
  }
  const hostStatus = assess(host)
  const decision = write ? 'requires-fresh-approval' : 'check-read-scope'
  if (hostStatus === 'ready') return { ...result, route: 'host', decision }
  if (hostStatus !== 'missing-capability' || cliChosen !== true) return { ...result, decision: hostStatus }
  const cliStatus = assess(cli)
  if (cliStatus !== 'ready') return { ...result, decision: cliStatus }
  return { ...result, route: 'gh', decision }
}

// After checking PR, revision and pagination, match the first review comment only.
// Decimal strings keep 64-bit identifiers exact across JSON, YAML and REST paths.
export function replyId(first, rest) {
  if (typeof first?.id !== 'string' || !first.id.trim() || first.replyTo !== null) return null
  function decimal(value) {
    if (Number.isSafeInteger(value) && value > 0) return String(value)
    return typeof value === 'string' && /^[1-9][0-9]{0,18}$/.test(value) &&
      BigInt(value) <= 9223372036854775807n ? value : null
  }
  const direct = decimal(first.fullDatabaseId)
  if (first.fullDatabaseId != null && !direct) return null
  if (rest === undefined) return direct
  if (!Array.isArray(rest)) return null
  const matches = rest.filter(row => row?.node_id === first.id)
  if (matches.length !== 1 || matches[0].in_reply_to_id != null) return null
  const numeric = decimal(matches[0].id)
  return direct && direct !== numeric ? null : numeric
}
