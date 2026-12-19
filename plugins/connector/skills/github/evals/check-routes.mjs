// Synthetic capability observations. No host tools, credentials, file IO or network.
import assert from 'node:assert/strict'
import { planGitHub, replyId } from '../references/scripts/operations/plan.mjs'

const ready = (...capabilities) => ({ state: 'ready', capabilities })
const host = ready('metadata', 'files', 'diff')
const cli = ready('metadata', 'threads', 'thread-comments', 'resolve')
const input = { operation: 'metadata', phase: 'fresh', host, cli }
function check(options, route, decision) {
  const plan = planGitHub({ ...input, ...options })
  assert.deepEqual([plan.route, plan.decision, plan.authorized, plan.executed], [route, decision, false, false])
}
check({ cli: undefined }, 'host', 'check-read-scope')
check({ operation: 'diff', cliChosen: true }, 'host', 'check-read-scope')
check({ operation: 'diff', host: ready('metadata', 'diff') }, null, 'missing-capability')
check({ operation: 'threads', host: ready('metadata', 'threads') }, null, 'missing-capability')
check({ operation: 'threads', cliChosen: true }, 'gh', 'check-read-scope')
check({ operation: 'resolve', cliChosen: 'true' }, null, 'missing-capability')
check({ operation: 'resolve', cliChosen: true }, 'gh', 'requires-fresh-approval')
check({ operation: 'resolve', host: cli }, 'host', 'requires-fresh-approval')
check({ operation: 'unresolve', host: cli }, null, 'missing-capability')
check({ operation: 'comment', host: ready('metadata', 'comments', 'comment') }, 'host', 'requires-fresh-approval')
check({ operation: 'reply', host: ready('metadata', 'comments', 'comment') }, null, 'missing-capability')
check({ operation: 'pending', host: ready('metadata', 'files', 'diff', 'reviews', 'review-comments', 'submit') }, null, 'missing-capability')
check({ operation: 'pending', host: ready('metadata', 'files', 'diff', 'reviews', 'review-comments', 'pending') }, 'host', 'requires-fresh-approval')
check({ operation: 'submit', host: ready('metadata', 'files', 'diff', 'reviews', 'review-comments', 'pending') }, null, 'missing-capability')
check({ operation: 'submit', host: ready('metadata', 'files', 'diff', 'reviews', 'review-comments', 'submit') }, 'host', 'requires-fresh-approval')
check({ operation: 'inline', host: ready('metadata', 'files', 'diff', 'threads', 'thread-comments', 'inline') }, 'host', 'requires-fresh-approval')
for (const [state, reason] of [['unauthenticated', 'credentials_missing'], ['denied', 'auth_failed'], ['unknown', 'unverified']]) {
  check({ host: { state }, cliChosen: true }, null, reason)
  check({ host: { state: 'unavailable' }, cliChosen: true, cli: { state } }, null, reason)
}
for (const phase of [undefined, 'changed-head', 'incomplete', 'unknown-result', 'resumed']) {
  check({ phase, operation: 'resolve', cliChosen: true }, null, 'reconcile-first')
}
for (const operation of ['comment', 'reply', 'inline', 'pending', 'submit', 'resolve', 'unresolve']) {
  for (const phase of ['redirect', 'rate-limited', 'server-error', 'timeout', 'partial-success']) {
    check({ operation, phase, cliChosen: true }, null, 'reconcile-first')
  }
}
check({ operation: '__proto__' }, null, 'unsupported')
check({ host: ready(null), cliChosen: true }, null, 'unverified')
check({ operation: 'commits', host: ready('metadata','commits') }, 'host', 'check-read-scope')
check({ operation: 'files', host: ready('metadata','files') }, 'host', 'check-read-scope')
// The expected capability sets are independent of the planner.
const operations = {
  metadata: ['read', 'metadata'],
  files: ['read', 'metadata', 'files'],
  commits: ['read', 'metadata', 'commits'],
  diff: ['read', 'metadata', 'files', 'diff'],
  threads: ['read', 'metadata', 'threads', 'thread-comments'],
  comments: ['read', 'metadata', 'comments'],
  comment: ['write', 'metadata', 'comments', 'comment'],
  reply: ['write', 'metadata', 'threads', 'thread-comments', 'reply'],
  inline: ['write', 'metadata', 'files', 'diff', 'threads', 'thread-comments', 'inline'],
  pending: ['write', 'metadata', 'files', 'diff', 'reviews', 'review-comments', 'pending'],
  submit: ['write', 'metadata', 'files', 'diff', 'reviews', 'review-comments', 'submit'],
  resolve: ['write', 'metadata', 'threads', 'thread-comments', 'resolve'],
  unresolve: ['write', 'metadata', 'threads', 'thread-comments', 'unresolve']
}
for (const [operation, [access, ...required]] of Object.entries(operations)) {
  const complete = ready(...required)
  const request = { operation, host: complete, cli: undefined }
  const decision = access === 'read' ? 'check-read-scope' : 'requires-fresh-approval'
  const plan = planGitHub({ ...input, ...request })
  assert.deepEqual([plan.access, plan.required], [access, required], operation)
  check(request, 'host', decision)
  check({ ...request, phase: 'resumed', cli: complete, cliChosen: true }, null, 'reconcile-first')
  for (const missing of required) {
    const partial = ready(...required.filter(id => id !== missing))
    check({ operation, host: partial, cli: complete }, null, 'missing-capability')
    check({ operation, host: partial, cli: partial, cliChosen: true }, null, 'missing-capability')
    check({ operation, host: partial, cli: complete, cliChosen: true }, 'gh', decision)
  }
}
const invalid = planGitHub({ operation: 'do-not-echo' })
assert.ok(!JSON.stringify(invalid).includes('do-not-echo'))
const first = { id: 'comment-node', replyTo: null }
const exact = '9007199254740993'
const direct = { ...first, fullDatabaseId: exact }
const record = { node_id: 'comment-node', id: exact }
assert.equal(replyId(direct), exact)
assert.equal(replyId(first, [record]), exact)
assert.equal(replyId(direct, [record]), exact)
assert.equal(replyId(first, [{ ...record, id: 42 }]), '42')
assert.equal(replyId(first), null)
assert.equal(replyId({ ...direct, replyTo: { id: 'root' } }), null)
for (const value of [Number(exact), '1e6', 0, -2, '9223372036854775808']) {
  assert.equal(replyId({ ...first, fullDatabaseId: value }), null)
}
for (const rows of [[], [record, record], [{ ...record, node_id: 'thread' }],
  [{ ...record, id: 42 }], [{ ...record, in_reply_to_id: 5 }]]) {
  assert.equal(replyId(direct, rows), null)
}
console.log('PASS GitHub capability selection, approval boundary and restart conditions (offline)')
