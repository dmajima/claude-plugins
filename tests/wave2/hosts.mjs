import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { loadPackages } from '../native/loader.mjs'
import { sandbox } from '../wave0/sandbox.mjs'

const all = {
  coding: { skill: 'project-conventions', markers: ['共通の規約解決', 'references/conventions-resolution.md'] },
  maintenance: { skill: 'cleanup-workspace', markers: ['cleanup-preview.mjs', '共通の整理手順'] },
  'project-harness': { skill: 'harness-project', markers: ['共通ハーネス', 'harness.mjs', 'work.mjs'], hooks: 1, sessionStart: true }
}
const candidate = process.argv.includes('--candidate')
const hosts = {}
for (const host of ['codex', 'claude']) hosts[host] = await loadPackages('wave2', all, host, candidate)
function execute(host, dir, plugin, script, ...args) {
  const { cwd, env, installed } = hosts[host]
  const path = join(installed[plugin], 'references/scripts', script + '.mjs')
  return JSON.parse(execFileSync(process.execPath, [path, ...args, '--root', dir], { env, cwd, encoding: 'utf8' }))
}
const parent = sandbox('installed-')
for (const first of Object.keys(hosts)) {
  const other = first === 'codex' ? 'claude' : 'codex'
  const target = join(parent, '日本語 sample ' + first)
  mkdirSync(target)
  const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args],
    { cwd: target, env: hosts[first].env, encoding: 'utf8' }).trim()
  git('init', '-q', '-b', 'trial')
  git('-c', 'user.name=Example', '-c', 'user.email=a@example.invalid', 'commit', '--allow-empty', '-qm', 'initial')
  const harness = (host, ...args) => execute(host, target, 'project-harness', 'harness', ...args)
  const work = (host, ...args) => execute(host, target, 'project-harness', 'work', ...args)
  harness(first, 'init', '--host', first, '--apply')
  harness(first, 'check', '--host', first)
  assert.ok(!existsSync(join(target, other === 'codex' ? 'AGENTS.md' : 'CLAUDE.md')))
  const refs = join(target, '.agent/references/conventions')
  mkdirSync(refs, { recursive: true })
  writeFileSync(join(refs, 'csharp.md'), 'この案件ではファイルスコープ名前空間を使う。')
  writeFileSync(join(refs, 'README.md'), '# 開発規約\n\n[C#](csharp.md)\n')
  harness(other, 'check')
  const readRules = host => execute(host, target, 'coding', 'conventions/read', '--language', 'csharp')
  const rules = readRules(first)
  assert.ok(rules.documents.some(d => d.text.includes('ファイルスコープ名前空間')))
  const { task, sha } = work(first, 'start', '--topic', '規約', '--goal', 'C# 規約を確認', '--apply')
  const base = join(target, '.agent/.local/work')
  writeFileSync(join(base, task, '確認.md'), '規約を読みました。')
  const next = work(first, 'update', '--task', task, '--sha', sha, '--status', '引き継ぎ待ち',
    '--artifact', '確認.md', '--done', '規約', '--next', '成果確認', '--apply')
  const resume = work(other, 'resume', '--task', task)
  assert.deepEqual(readRules(other), rules)
  assert.equal(resume.sha, next.sha)
  assert.equal(readFileSync(join(base, task, resume.artifacts[0]), 'utf8'), '規約を読みました。')
  const report = execute(other, target, 'maintenance', 'cleanup-preview', '--days', '0')
  assert.deepEqual(report.candidates, [])
  assert.deepEqual(report.protected, [{ name: task, reason: 'handoff' }])
  work(other, 'update', '--task', task, '--sha', resume.sha, '--status', '完了',
    '--done', '成果を確認', '--next', 'なし', '--apply')
  assert.match(work(first, 'resume', '--task', task).contents, /成果を確認/)
  assert.deepEqual(readdirSync(base), [task])
  assert.equal(git('ls-files', '.agent/.local'), '')
  console.log('PASS installed scripts', first, '→', other, '→', first)
}
