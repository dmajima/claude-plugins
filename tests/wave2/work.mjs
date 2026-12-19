import assert from 'node:assert/strict'
import { execFile, execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { promisify } from 'node:util'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const home = sandbox('work-')
const root = join(home, '作業 試験')
const script = join(repo, 'plugins/project-harness/references/scripts/work.mjs')
const options = { cwd: root, encoding: 'utf8',
  env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, GIT_CONFIG_NOSYSTEM: '1', HOME: home } }
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], options).trim()
function invoke(args, fail) {
  const result = spawnSync(process.execPath, [script, ...args], options)
  assert.equal(result.status, fail ? 1 : 0, result.stderr)
  if (fail) { assert.match(result.stderr, fail); return }
  return JSON.parse(result.stdout)
}
mkdirSync(root)
writeFileSync(join(root, '.gitignore'), '/.agent/.local/\n')
git('init', '-q', '-b', 'trial')
git('add', '.')
git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'initial')
const base = git('rev-parse', 'HEAD')
const work = join(root, '.agent/.local/work')
const start = ['start', '--goal', '表を読む', '--root', root, '--topic']
assert.ok(invoke([...start, '確認']).preview)
assert.ok(invoke([...start, 'a'.repeat(80)]).preview)
for (const topic of ['bad.', 'a'.repeat(81)]) invoke([...start, topic], /Invalid topic/)
invoke([...start, '../outside', '--apply'], /Invalid topic/)
const link = join(home, 'alias')
symlinkSync(root, link, process.platform === 'win32' ? 'junction' : 'dir')
invoke(['start', '--goal', 'test', '--topic', 'test', '--root', link, '--apply'], /root link/)
for (const rule of ['progress.md', '/.agent/.local/\n!/.agent/.local/\nprogress.md']) {
  writeFileSync(join(root, '.gitignore'), rule + '\n')
  invoke([...start, '確認', '--apply'], /check-ignore/)
}
writeFileSync(join(root, '.gitignore'), '/.agent/.local/\n')
assert.ok(!existsSync(work))
const jobs = await Promise.all(['会議', '資料', '会議', '試験'].map(topic =>
  promisify(execFile)(process.execPath, [script, ...start, topic, '--apply'], options)))
const ids = jobs.map(j => JSON.parse(j.stdout).task)
assert.equal(new Set(ids.map(id => id.slice(0, 11))).size, jobs.length)
mkdirSync(work, {recursive:true})
const zero = '20260101_00_sample'
mkdirSync(join(work, zero))
invoke(['resume', '--task', zero], /Specify an existing task/)
const task = ids[0]
const dir = join(work, task)
const progress = join(dir, 'progress.md')
const read = () => readFileSync(progress, 'utf8')
const resume = ['resume', '--task', task]
invoke(['resume'], /Specify/)
invoke(['resume', '--task', '../outside'], /Specify/)
const snapshot = invoke(resume)
assert.ok(snapshot.contents.includes(base))
const artifact = '実測 結果 (初稿) #20%25.md'
writeFileSync(join(dir, artifact), '検証済')
const update = ['update', '--task', task, '--done', '測定', '--next', '報告', '--status', '引き継ぎ待ち']
const proposal = [...update, '--sha', snapshot.sha, '--artifact', artifact]
assert.ok(invoke(proposal).preview)
assert.equal(read(), snapshot.contents)
const next = invoke([...proposal, '--apply'])
assert.deepEqual(invoke(resume).artifacts, [artifact])
assert.ok(!existsSync(join(root, '.agent/project.md')) && !existsSync(join(root, '.agent/references')))
const updated = read()
assert.ok(updated.startsWith(snapshot.contents))
invoke([...proposal, '--apply'], /conflict/)
mkdirSync(progress + '.lock')
invoke([...update, '--sha', next.sha, '--apply'], /conflict/)
assert.equal(read(), updated)
assert.equal(readdirSync(dir).filter(f => f.endsWith('.draft')).length, 2)
const legacy = `# 旧見出し\r\n対象　trial / 基準コミット ${base}\r\n`
const prior = join(work, ids[1], 'progress.md')
const contradictory = legacy + '- 対象ブランチ／基準コミット　other / ' + base + '\r\n'
writeFileSync(prior, contradictory)
invoke(['update', '--task', ids[1], '--done', '確認', '--next', 'なし', '--status', '完了',
  '--sha', '0'.repeat(64), '--apply'], /exactly one task branch/)
assert.equal(readFileSync(prior, 'utf8'), contradictory)
writeFileSync(prior, legacy)
const old = invoke(['resume', '--task', ids[1]])
invoke(['update', '--task', ids[1], '--done', '確認', '--next', 'なし', '--status', '完了', '--sha', old.sha, '--apply'])
assert.ok(readFileSync(prior, 'utf8').startsWith(legacy + '\r\n'))
for (const ref of ['../escape', 'missing', 'C:/outside', '%2e%2e/other', '/absolute']) {
  writeFileSync(prior, legacy + '[資料](' + ref + ')')
  invoke(['resume', '--task', ids[1]], /Invalid|Missing/)
}
git('switch', '-qc', 'other')
invoke(resume, /branch/)
git('add', '-f', '--', '.agent/.local/work/' + task + '/progress.md')
invoke(resume, /tracked local/)
console.log('PASS work: concurrent numbering, resume, stale and busy writes, old headings, path and branch guards')
