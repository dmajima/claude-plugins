import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const plugin = process.argv[2] ? resolve(process.argv[2]) : join(repo, 'plugins/connector')
const query = 'references/scripts/graphql/review-threads.graphql'
const connectorQuery = readFileSync(join(plugin, 'skills/github', query), 'utf8').replaceAll('\r\n', '\n')
assert.equal(connectorQuery, readFileSync(join(repo, 'plugins/deep-code-review/skills/pr-review', query), 'utf8').replaceAll('\r\n', '\n'))
assert.match(connectorQuery, /comments\(first: 50\)[^]*?nodes\s*\{\s*id\s+fullDatabaseId\s+replyTo\s*\{\s*id\s*\}/)
const script = join(plugin, 'references/scripts/local-preflight.mjs')
const cwd = sandbox('preflight-')
const guard = join(cwd, 'offline.cjs')
writeFileSync(guard, `
  const deny = () => process.exit(90)
  globalThis.fetch = deny
  require('node:net').Socket.prototype.connect = deny
  require('node:child_process').ChildProcess.prototype.spawn = deny
`)
const fixture = 'dummy-never-forward'
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: cwd, USERPROFILE: cwd,
  MOCK_SECRET: fixture, MOCK_PREVIOUS_APPROVAL: 'true' }
function test(args, supported = true) {
  const result = spawnSync(process.execPath, ['--require', guard, script, ...args],
    { cwd, env, encoding: 'utf8', timeout: 5000, windowsHide: true })
  assert.equal(result.status, supported ? 0 : 1, result.stderr)
  assert.equal(result.stderr, '')
  assert.ok(!result.stdout.includes(fixture))
  const out = JSON.parse(result.stdout)
  assert.equal(out.mode, 'local-only')
  assert.equal(out.authorized, false)
  assert.equal(out.executed, false)
  if (!supported) assert.deepEqual(Object.keys(out).sort(), ['authorized', 'decision', 'executed', 'mode'])
  return out
}

// The local policy must cover the original service operations, even in a stripped Codex copy.
const commands = readdirSync(join(repo, 'plugins/connector/commands')).filter(f => f.endsWith('.md'))
assert.equal(commands.length, 18)
const services = new Set()
for (const file of commands) {
  const id = file.slice(0, -3)
  const result = test([id])
  const read = /-(read|read-pr|sheet)$/.test(id)
  assert.equal(result.operation, id)
  assert.equal(result.decision, read ? 'check-read-scope' : 'requires-fresh-approval')
  assert.equal(result.access, read ? 'read' : 'write')
  assert.equal(result.checks.includes('preview-and-confirm'), !read)
  assert.equal(result.checks.includes('mcp-required'), /^(google|slack)-/.test(id))
  if (id === 'azure-approve-pr') assert.ok(result.checks.includes('confirm-pr-and-vote'))
  if (id === 'ailead-read') assert.ok(result.checks.includes('public-share-only'))
  if (/^projectboard-(post|update)$/.test(id)) assert.ok(result.checks.includes('verify-after-write'))
  if (['azure-create-pr', 'azure-post', 'backlog-post'].includes(id)) assert.ok(result.checks.includes('render-check'))
  services.add(result.service)
}
assert.equal(services.size, 7)
for (const args of [[], ['ailead-post'], ['github-delete'], ['__proto__'], ['slack-post', '--approved'],
  ['azure-post', '--non-interactive'], ['google-post', fixture], [fixture], ['backlog-read', 'backlog-post']]) {
  assert.equal(test(args, false).decision, 'unsupported')
}
assert.deepEqual(readdirSync(cwd), ['offline.cjs'])
console.log('PASS connector: 7 services, 18 operations, no network, writes, approval reuse or secret echo')
