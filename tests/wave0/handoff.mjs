// An isolated contract test, not an installer or a migration tool.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash, randomUUID } from 'node:crypto'
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, realpathSync,
  renameSync, rmdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from './sandbox.mjs'

// Only the marketplace ignores the whole local harness. A consuming project
// must still track its specifications and ignore just the local records.
if (existsSync(join(repo, '.git'))) {
  const index = (...args) => execFileSync('git', args, { cwd: repo, encoding: 'utf8' }).trim()
  assert.equal(index('ls-files', '--', '.agent/'), '')
  for (const path of ['.agent/project.md', '.agent/references/example.md', '.agent/.local/work/progress.md']) {
    assert.match(index('check-ignore', '--no-index', '-v', '--', path), /^\.gitignore:\d+:\/\.agent\/\t/)
  }
}

const root = sandbox('handoff-')
const sample = join(root, '試験 repo')
const local = '.agent/.local/work'
const task = '20261213_01_html'
const work = join(sample, local)
const dir = join(work, task)
const file = join(dir, 'progress.md')
const read = path => readFileSync(path, 'utf8')
const sha = path => createHash('sha256').update(readFileSync(path)).digest('hex')
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], {
  cwd: sample, encoding: 'utf8',
  env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: root, GIT_CONFIG_NOSYSTEM: '1' }
}).trim()
mkdirSync(sample)
git('init', '-q', '-b', 'sample')
const generated = process.argv.includes('--generated')
const harness = ['.agent/project.md', '.agent/references/README.md']
if (generated) {
  git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '--allow-empty', '-qm', 'initial')
  const script = join(repo, 'plugins/project-harness/references/scripts/harness.mjs')
  const created = JSON.parse(execFileSync(process.execPath, [script, 'init', '--root', sample, '--host', 'both', '--apply']))
  harness.push(...created.files.filter(p => p.startsWith('.agent/references/') && p.endsWith('.md') && !harness.includes(p)))
} else {
  mkdirSync(join(sample, '.agent/references'), { recursive: true })
  const fixture = join(repo, 'tests/fixtures/harness')
  for (const path of ['.gitignore', ...harness]) {
    copyFileSync(join(fixture, path.replace(/^\.agent\//, '')), join(sample, path))
  }
  for (const entry of ['AGENTS.md', 'CLAUDE.md']) {
    writeFileSync(join(sample, entry), 'Read .agent/project.md\n')
  }
}
if (!generated) writeFileSync(join(sample, '.agent/references/.sync-state.json'), '{"fixture":true}\n')
git('add', '.')
const baseline = git('write-tree')
git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'sample')
mkdirSync(work, { recursive: true })
mkdirSync(dir)
assert.throws(() => mkdirSync(dir), { code: 'EEXIST' })
writeFileSync(join(dir, '成果.html'), '<h1>確認</h1>')
const original = `# 旧見出し
目的・完了条件　成果を双方で確認
対象　sample / 基準コミット ${git('rev-parse', 'HEAD')}
完了　出力 [成果](成果.html)
未完了　確認
決定・制約　ローカル限定
次の作業　成果を読む
更新日時　${new Date().toISOString()}
`
writeFileSync(file, original)
git('add', '.')
assert.equal(git('write-tree'), baseline)
assert.match(git('check-ignore', '-v', '--no-index', `${local}/${task}/progress.md`), /^\.gitignore:\d+:\/\.agent\/\.local\/\t/)
assert.equal(git('ls-files', '.agent/.local'), '')
assert.deepEqual(git('ls-files', '.agent').split('\n'), [...harness, '.agent/references/.sync-state.json'].sort())
const other = join(root, 'checkout')
git('checkout-index', '--all', '--prefix=' + other.replaceAll('\\', '/') + '/')
assert.ok(existsSync(join(other, '.agent/project.md')))
assert.ok(!existsSync(join(other, local)))

function resume(entry, id) {
  assert.match(read(join(sample, entry)), /\.agent\/project\.md/)
  assert.match(read(join(sample, '.agent/project.md')), /references\/README\.md/)
  assert.match(read(join(sample, '.agent/references/README.md')), /SHA-256/)
  const candidates = readdirSync(work)
  if (!id && candidates.length !== 1) throw Error('ambiguous')
  id ??= candidates[0]
  if (!candidates.includes(id) || realpathSync(join(work, id)) !== join(work, id)) throw Error('invalid task')
  const path = join(work, id, 'progress.md')
  assert.equal(realpathSync(path), path)
  const content = read(path)
  assert.ok(content.includes(`${git('branch', '--show-current')} / 基準コミット ${git('rev-parse', 'HEAD')}`))
  const artifact = content.match(/\[成果\]\(([^)]+)\)/)[1]
  assert.equal(artifact, '成果.html')
  const html = join(work, id, artifact)
  assert.equal(realpathSync(html), html)
  assert.equal(read(html), '<h1>確認</h1>')
  return { path, digest: createHash('sha256').update(content).digest('hex'), content }
}

function append(snapshot, note) {
  const lock = snapshot.path + '.lock'
  const tmp = snapshot.path + '.' + randomUUID() + '.draft'
  writeFileSync(tmp, snapshot.content + note + ' ' + new Date().toISOString() + '\n', { flag: 'wx' })
  try { mkdirSync(lock) } catch (e) { if (e.code === 'EEXIST') return tmp; throw e }
  try {
    if (sha(snapshot.path) !== snapshot.digest) return tmp
    renameSync(tmp, snapshot.path)
  } finally { rmdirSync(lock) }
}

const first = resume('CLAUDE.md', task)
assert.equal(append(first, 'Claude → Codex'), undefined)
const second = resume('AGENTS.md', task)
assert.match(second.content, /Claude → Codex/)
assert.equal(append(second, 'Codex → Claude'), undefined)
assert.match(resume('CLAUDE.md', task).content, /Codex → Claude/)
assert.ok(read(file).startsWith(original))
assert.deepEqual(readdirSync(work), [task])
const saved = sha(file)
assert.match(read(append(first, 'stale')), /stale/)
mkdirSync(file + '.lock')
assert.match(read(append(resume('AGENTS.md', task), 'busy')), /busy/)
assert.equal(sha(file), saved)
symlinkSync(other, join(work, '20261213_02_other'), 'junction')
assert.throws(() => resume('AGENTS.md'), /ambiguous/)
for (const id of ['20261213_02_other', '../outside', other, 'missing']) {
  assert.throws(() => resume('AGENTS.md', id), /invalid task/)
}
assert.equal(git('ls-files', '.agent/.local'), '')
console.log('PASS Git boundary, isolated checkout, both handoffs, conflicts and path checks', root)
