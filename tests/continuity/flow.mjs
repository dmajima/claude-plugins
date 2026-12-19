// Exercise each host alone and exchange one real task in both directions, with no global Git config.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { convert } from '../wave0/html.mjs'
import { loadPackages } from '../native/loader.mjs'

const parent = sandbox('continuity-')
const hostTest = process.argv.includes('--hosts')
const python = process.argv[2] && resolve(process.argv[2])
if (python) assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
const packages = {
  'convert-doc': { skill: 'doc-convert-html', markers: ['作業と再開', 'references/procedures.md'] },
  'project-harness': { skill: 'harness-project', markers: ['共通ハーネス', 'harness.mjs', 'work.mjs'], hooks: 1, sessionStart: true }
}
const hosts = ['codex', 'claude']
const profiles = {}
for (const host of hosts) {
  if (hostTest) profiles[host] = await loadPackages('continue', packages, host, true)
  else profiles[host] = { installed: Object.fromEntries(Object.keys(packages).map(n => [n, join(repo, 'plugins', n)])) }
}
let expected
for (const first of hosts) {
  const other = hosts.find(host => host !== first)
  const cwd = join(parent, '対象 ' + first)
  mkdirSync(cwd)
  const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: parent,
    USERPROFILE: parent, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: join(parent, 'no-config') }
  const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], { cwd, env, encoding: 'utf8' }).trim()
  const save = (path, text) => writeFileSync(join(cwd, path), text)
  const load = path => readFileSync(join(cwd, path), 'utf8')
  const commit = () => {
    git('add', '--', 'code.txt')
    git('-c', 'user.name=Example', '-c', 'user.email=a@example.invalid', 'commit', '-qm', 'sample')
  }
  git('init', '-q', '-b', 'sample')
  save('code.txt', 'one')
  commit()
  const head = git('rev-parse', 'HEAD')
  const run = (host, script, ...args) => {
    const file = join(profiles[host].installed['project-harness'], 'references/scripts', script + '.mjs')
    const result = spawnSync(process.execPath, [file, ...args, '--root', cwd],
      { cwd, env: profiles[host].env ?? env, encoding: 'utf8' })
    if (result.status !== 0) throw Error(result.stderr)
    return JSON.parse(result.stdout)
  }
  const init = (host, apply = true) => run(host, 'harness', 'init', '--host', host, ...(apply ? ['--apply'] : []))
  const work = (host, ...args) => run(host, 'work', ...args)
  const state = '.agent/references/.sync-state.json'
  const preview = init(first, false)
  assert.ok(!existsSync(join(cwd, state)))
  assert.deepEqual(init(first).files, preview.files)
  assert.ok(!existsSync(join(cwd, other === 'claude' ? 'CLAUDE.md' : 'AGENTS.md')))
  assert.equal(run(first, 'harness', 'check', '--host', first).baseline, head)
  const { task, sha } = work(first, 'start', '--topic', '変換', '--goal', '資料を変換する', '--apply')
  const base = join(cwd, '.agent/.local/work')
  const target = join(base, task)
  const artifact = python ? '仕様 サンプル.html' : '結果.md'
  if (python) {
    const digest = convert(profiles[first].installed['convert-doc'], target, python)
    expected ??= digest
    assert.equal(digest, expected)
  } else writeFileSync(join(target, artifact), '完了')
  const saved = work(first, 'update', '--task', task, '--sha', sha, '--done', '変換', '--status', '引き継ぎ待ち',
    '--artifact', artifact, '--next', '検収', '--apply')
  assert.equal(work(first, 'resume', '--task', task).sha, saved.sha)
  const original = load(state)
  init(other)
  assert.deepEqual(init(first).files, [])
  assert.deepEqual(init(other).files, [])
  for (const file of ['CLAUDE.md', 'AGENTS.md']) assert.equal(load(file).match(/(?:@|\]\()\.agent\/project\.md/g).length, 1)
  assert.equal(run(other, 'harness', 'check', '--host', 'both').baseline, head)
  assert.equal(load(state), original)
  const resume = work(other, 'resume', '--task', task)
  assert.equal(resume.sha, saved.sha)
  assert.deepEqual(resume.artifacts, [artifact])
  assert.match(readFileSync(join(target, resume.artifacts[0]), 'utf8'), /完了/)
  work(other, 'update', '--task', task, '--sha', resume.sha, '--done', '検収済み', '--status', '完了', '--next', 'なし', '--apply')
  assert.match(work(first, 'resume', '--task', task).contents, /検収済み/)
  assert.deepEqual(readdirSync(base), [task])
  git('add', '.agent')
  assert.equal(git('ls-files', '.agent/.local'), '')
  assert.equal(git('ls-files', state), state)
  console.log('PASS project setup, single-host and handoff', first, '→', other, '→', first)
}
