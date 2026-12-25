// Exchange a local pair between real installed copies without rendering the HTML.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { loadPackages } from '../native/loader.mjs'
import { sandbox } from '../wave0/sandbox.mjs'

const candidate = process.argv.includes('--candidate')
const packages = { 'project-harness': {
  skill: 'local-design', markers: ['設計書とモックの引き継ぎ', 'references/scripts/local-design.mjs'],
  hooks: 1, sessionStart: true
} }
const hosts = {}
for (const host of ['codex', 'claude']) {
  hosts[host] = await loadPackages('bridge', packages, host, candidate)
  for (const path of ['.claude/design-bridge.json', '.claude/.local/plugins/design-bridge']) {
    assert.ok(!existsSync(join(hosts[host].cwd, path)))
  }
}

const root = join(sandbox('design-pair-'), '画面 試験')
const task = '20261213_01_画面'
const screen = 'S001_login'
const base = '.agent/.local/work/' + task
const mock = join(root, 'mocks', screen + '.html')
for (const dir of ['specs/screens', 'mocks', base]) mkdirSync(join(root, dir), { recursive: true })
const git = (...args) => execFileSync('git', args, { cwd: root, env: hosts.codex.env, encoding: 'utf8' }).trim()
git('init', '-q')
writeFileSync(join(root, '.gitignore'), '/.agent/.local/\n')
writeFileSync(join(root, 'specs/screens', screen + '.md'), '# ログイン画面\n\n「続ける」で次の画面に進む。\n')
const html = '<!doctype html><html lang="ja"><title>ログイン</title><button>続ける</button></html>\n'
writeFileSync(mock, html)
const progress = join(root, base, 'progress.md')
writeFileSync(progress, '# 画面確認\n- 状態　進行中\n')
function run(host, mode, revision, ...args) {
  const { cwd, env, installed } = hosts[host]
  const tool = join(installed['project-harness'], 'references/scripts/local-design.mjs')
  return JSON.parse(execFileSync(process.execPath, [tool, mode, '--root', root, '--task', task,
    '--screen', screen, '--revision', revision, ...args], { cwd, env, encoding: 'utf8' }))
}
for (const [author, receiver, revision] of [['codex', 'claude', '1'], ['claude', 'codex', '2']]) {
  if (revision === '2') {
    writeFileSync(mock, html.replace('<button>', '<button type="submit">'))
    assert.equal(run(author, 'status', '1').files.mock.state, 'changed')
  }
  const plan = run(author, 'snapshot', revision)
  const saved = run(author, 'snapshot', revision, '--apply', '--expect', plan.sha256,
    '--expect-progress', plan.progressSha256)
  writeFileSync(progress, `\n[設計の引き継ぎ](${saved.handoff}) ${saved.sha256}\n`, { flag: 'a' })
  const result = run(receiver, 'verify', revision, '--expect', saved.sha256)
  assert.equal(result.verified, true)
  assert.equal(result.handoff, saved.handoff)
  assert.equal(run(receiver, 'status', revision).files.spec.state, 'unchanged')
  assert.deepEqual(readFileSync(join(root, base, result.folder, 'mock.html.txt')), readFileSync(mock))
  console.log('PASS design handoff', author, '→', receiver, revision)
}
assert.equal(git('ls-files', '--', '.agent/.local/'), '')
assert.deepEqual(readdirSync(join(root, '.agent/.local/work')), [task])
assert.ok(!existsSync(join(root, '.claude')) && !existsSync(join(root, '.codex')))
console.log('PASS independent local design revisions', root)
