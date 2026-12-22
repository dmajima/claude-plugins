// This module has no capability to contact a service or to approve a request.
// The only input is a public operation ID. Never echo unknown arguments.
const operations = new Map([
  ['backlog-read', ['backlog', 'read']],
  ['backlog-post', ['backlog', 'write', 'render-check']],
  ['backlog-update', ['backlog', 'write', 'compare-changes', 'render-check-if-body']],
  ['azure-read-pr', ['azure', 'read']],
  ['azure-create-pr', ['azure', 'write', 'render-check']],
  ['azure-approve-pr', ['azure', 'write', 'confirm-pr-and-vote']],
  ['azure-post', ['azure', 'write', 'render-check']],
  ['github-read', ['github', 'read', 'check-github-capabilities', 'verify-head-and-coverage']],
  ['github-post', ['github', 'write', 'check-github-capabilities', 'confirm-diff-and-thread', 'recheck-head', 'reconcile-before-retry']],
  ['projectboard-read', ['projectboard', 'read']],
  ['projectboard-sheet', ['projectboard', 'read']],
  ['projectboard-post', ['projectboard', 'write', 'compare-changes', 'verify-after-write']],
  ['projectboard-update', ['projectboard', 'write', 'compare-changes', 'verify-after-write']],
  ['ailead-read', ['ailead', 'read', 'public-share-only']],
  ['slack-read', ['slack', 'read', 'mcp-required']],
  ['slack-post', ['slack', 'write', 'mcp-required', 'confirm-recipient-and-content']],
  ['google-read', ['google-workspace', 'read', 'mcp-required']],
  ['google-post', ['google-workspace', 'write', 'mcp-required', 'confirm-file-and-destination']]
])

const preview = { mode: 'local-only', authorized: false, executed: false }
const args = process.argv.slice(2)
const [operation] = args
if (args.length !== 1 || !operations.has(operation)) {
  console.log(JSON.stringify({ ...preview, decision: 'unsupported' }))
  process.exitCode = 1
} else {
  const [service, access, ...checks] = operations.get(operation)
  const write = access === 'write'
  console.log(JSON.stringify({
    ...preview, operation, service, access,
    decision: write ? 'requires-fresh-approval' : 'check-read-scope',
    checks: ['verify-target-and-scope', 'check-host-access', ...checks,
      ...(write ? ['preview-and-confirm'] : [])]
  }))
}
