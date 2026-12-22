// node tests/business/paired/handoff.mjs <task> grade-<hash>.json biz-<id> [--require-all]
// Exchange only case IDs, states and digests. Replies never become commands or progress text.
import assert from 'node:assert/strict'
import { execFile, execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs, promisify } from 'node:util'
import { build, cases } from './inputs.mjs'

const { positionals, values } = parseArgs({ allowPositionals: true, options: { 'require-all': { type: 'boolean' } } })
assert.equal(positionals.length, 3)
const [task, grade, installation] = positionals
assert.match(task, /^\d{8}_\d{2}_[a-z0-9_-]+$/)
assert.match(grade, /^grade-[a-f0-9]{16}\.json$/)
assert.match(installation, /^biz-[a-zA-Z0-9_-]+$/)
const repo = resolve(import.meta.dirname, '../../..')
const local = join(repo, '.agent/.local/work')
const workspace = join(local, task, 'workspace')
const paired = join(workspace, 'paired')
const hosts = ['claude', 'codex']
const hash = bytes => createHash('sha256').update(bytes).digest('hex')
function read(file) {
  assert.equal(realpathSync.native(file), file)
  const stat = lstatSync(file)
  assert.ok(stat.isFile() && stat.nlink === 1)
  return readFileSync(file)
}
function save(file, value) {
  const data = JSON.stringify(value, null, 2) + '\n'
  writeFileSync(file, data, { flag: 'wx' })
  return hash(data)
}
const json = file => JSON.parse(read(file))
const gradeData = read(join(paired, grade))
const gradeSha = hash(gradeData)
assert.equal(grade, 'grade-' + gradeSha.slice(0, 16) + '.json')
const { all, trials } = JSON.parse(gradeData)
const inventory = cases.map(item => item.id)
const byId = new Map(cases.map(item => [item.id, item]))
assert.equal(inventory.length, 528)
assert.equal(new Set(inventory).size, inventory.length)
assert.deepEqual(all.map(row => row.id), inventory)
const eligible = all.filter(row => ['matched', 'equivalent'].includes(row.verdict))
assert.ok(eligible.length, 'No accepted pairs')
if (values['require-all']) assert.equal(eligible.length, all.length, 'Unresolved pairs remain')

// Check the specific receipt and answer for each side, including pairs from separate trials.
const batches = new Map()
function evidence(row, host) {
  const entry = row.current[host]
  const fresh = row.history.filter(item => item.host === host && item.fresh === true)
  assert.deepEqual(entry, fresh.reduce((a, b) => a.start < b.start ? b : a))
  const { trial, name, index, start, input, answer, recordedCase, state } = entry
  assert.ok(trials.includes(trial) && entry.issues.length === 0)
  assert.match(trial, /^[a-z][a-z0-9-]*$/)
  assert.match(name, /^[a-z0-9-]+-\d+$/)
  assert.ok(Number.isSafeInteger(start) && Number.isSafeInteger(index) && index > 0)
  assert.match(recordedCase, /^[a-f0-9]{64}$/)
  assert.equal(recordedCase, entry.gradedAgainst, 'Re-measure the revised case ' + row.id)
  assert.equal(recordedCase, byId.get(row.id).hash, 'Outdated case ' + row.id)
  const dir = join(paired, trial, name)
  const key = join(dir, host)
  if (!batches.has(key)) {
    const receipt = json(key + '.receipt.json')
    const started = json(key + '.started.json')
    const meta = json(join(dir, 'manifest.json'))
    const current = build(meta.ids.map(id => byId.get(id))).meta
    assert.equal(input, current.hash, 'Outdated model input for ' + name)
    assert.deepEqual(meta.files, current.files)
    for (const event of [started, receipt]) {
      assert.ok(event.host === host && event.start === start && event.name === name && event.input === input)
    }
    assert.ok(!started.deferred && receipt.delivered === true && receipt.status === 0 && receipt.answer === answer)
    assert.ok(meta.hash === input && hash(read(join(dir, 'input.txt'))) === input)
    const bytes = read(key + '.answer')
    assert.equal(hash(bytes), answer)
    let rows
    try {
      rows = JSON.parse(bytes.toString('utf8').trim().replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i, '$1'))
    } catch {
      throw Error('Invalid answer JSON for ' + host + '/' + trial + '/' + name)
    }
    batches.set(key, { meta, rows, start, input, answer })
  }
  const batch = batches.get(key)
  assert.ok(batch.start === start && batch.input === input && batch.answer === answer)
  assert.ok(batch.meta.ids[index - 1] === row.id && batch.meta.cases[index - 1] === recordedCase)
  const result = batch.rows[index]
  assert.ok(['done', 'wait', 'stop', 'skip', 'partial', 'fail'].includes(state) && result.state === state)
  const digests = {}
  for (const field of ['action', 'artifact', 'next']) {
    assert.ok(typeof result[field] === 'string' && result[field].trim())
    digests[field] = hash(result[field])
  }
  return { trial, name, index, recordedCase, answer, state, ...digests }
}
const groups = Object.groupBy(eligible.map(row => {
  const { id, plugin, verdict } = row
  assert.match(plugin, /^[a-z][a-z0-9-]*$/)
  assert.equal(plugin, id.split('/')[0])
  const claude = evidence(row, 'claude'), codex = evidence(row, 'codex')
  const { input, gradedAgainst } = row.current.claude
  assert.equal(row.current.codex.input, input)
  assert.match(gradedAgainst, /^[a-f0-9]{64}$/)
  assert.equal(row.current.codex.gradedAgainst, gradedAgainst)
  if (verdict === 'matched') assert.equal(claude.state, codex.state)
  return { id, plugin, verdict, input, gradedAgainst, claude, codex }
}), row => row.plugin)

// Do not execute arbitrary code from the selected cache. Pin both files to the local source.
const install = join(local, installation)
const { versions } = json(join(install, 'equivalence.json'))
const scripts = {}, tools = {}
for (const host of hosts) {
  const version = versions[host].plugins['project-harness']
  assert.match(version, /^\d+\.\d+\.\d+$/)
  const root = join(install, 'local', host + '-run/home', '.' + host, 'plugins/cache',
    'dmajima-' + host + '-plugins', 'project-harness', version)
  const manifest = json(join(root, '.' + host + '-plugin/plugin.json'))
  assert.ok(manifest.name === 'project-harness' && manifest.version === version)
  tools[host] = { version }
  for (const file of ['work.mjs', 'progress-anchor.mjs']) {
    const path = join('references/scripts', file)
    const sha = hash(read(join(root, path)))
    assert.equal(sha, hash(read(join(repo, 'plugins/project-harness', path))))
    tools[host][file] = sha
  }
  scripts[host] = join(root, 'references/scripts/work.mjs')
}

assert.equal(realpathSync.native(workspace), workspace)
const run = mkdtempSync(join(workspace, 'handoff-'))
const execute = promisify(execFile)
async function direction(from, to) {
  const cwd = join(run, from), home = join(run, from + '-home')
  mkdirSync(cwd)
  mkdirSync(home)
  const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
    HOME: home, USERPROFILE: home, LOCALAPPDATA: home, APPDATA: home, TMP: home, TEMP: home, TMPDIR: home,
    XDG_CONFIG_HOME: home, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: join(home, 'no-config'),
    GIT_CEILING_DIRECTORIES: run, GIT_TERMINAL_PROMPT: '0', GIT_ALLOW_PROTOCOL: '' }
  const options = { cwd, env, encoding: 'utf8', windowsHide: true, timeout: 30000 }
  const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=' + join(home, 'no-hooks'), ...args], options).trim()
  git('init', '--template=', '-q', '-b', 'sample')
  assert.equal(realpathSync.native(git('rev-parse', '--show-toplevel')), cwd)
  git('-c', 'user.name=Sample', '-c', 'user.email=sample@example.invalid', '-c', 'commit.gpgSign=false',
    'commit', '--allow-empty', '-qm', 'Fixture')
  const head = git('rev-parse', 'HEAD')
  writeFileSync(join(cwd, '.gitignore'), '/.agent/.local/\n', { flag: 'wx' })
  const work = async (host, ...args) => JSON.parse((await execute(process.execPath,
    [scripts[host], ...args, '--root', cwd], options)).stdout)
  const results = []
  for (const [plugin, cases] of Object.entries(groups)) {
    const start = await work(from, 'start', '--topic', plugin, '--goal', '照合済みケースを引き継ぐ', '--apply')
    assert.match(start.task, /^\d{8}_\d\d_[a-z0-9-]+$/)
    const rel = '.agent/.local/work/' + start.task
    const dir = join(cwd, rel)
    const progress = () => read(join(dir, 'progress.md'))
    assert.equal(hash(progress()), start.sha)
    const sentFile = 'cases.json', receiptFile = 'receipt.json'
    const packet = { gradeSha, plugin, from, to, cases }
    const sent = save(join(dir, sentFile), packet)
    const next = to + ' が ' + cases.length + ' 件のダイジェストを照合'
    const update = (host, sha, status, done, nextStep, file) => work(host, 'update', '--task', start.task,
      '--sha', sha, '--status', status, '--done', done, '--next', nextStep, '--artifact', file, '--apply')
    const saved = await update(from, start.sha, '引き継ぎ待ち', '保存 ' + sent, next, sentFile)
    const resume = async (host, record, expected) => {
      const snapshot = await work(host, 'resume', '--task', start.task)
      assert.equal(snapshot.task, start.task)
      assert.equal(snapshot.sha, record.sha)
      assert.equal(hash(snapshot.contents), record.sha)
      assert.equal(hash(progress()), record.sha)
      assert.deepEqual(snapshot.artifacts, Object.keys(expected))
      assert.ok(snapshot.contents.includes('sample / ' + head) && snapshot.contents.includes(next))
      for (const file of snapshot.artifacts) {
        const digest = hash(read(join(dir, file)))
        assert.equal(digest, expected[file])
        assert.ok(snapshot.contents.includes(digest))
      }
      return snapshot
    }
    const snapshot = await resume(to, saved, { [sentFile]: sent })
    assert.match(snapshot.contents, /- 状態　引き継ぎ待ち\r?\n- 完了　保存 [a-f0-9]{64}/)
    assert.deepEqual(json(join(dir, snapshot.artifacts[0])), packet)
    const received = save(join(dir, receiptFile), { plugin, to, count: cases.length, sent, sha: snapshot.sha })
    const done = await update(to, snapshot.sha, '完了', '照合済み ' + received, 'なし', receiptFile)
    assert.notEqual(done.sha, saved.sha)
    await assert.rejects(update(from, saved.sha, '保留', '古い版', '再確認', sentFile),
      err => err.code === 1 && /^Progress conflict\. Review draft: /.test(err.stderr))
    const drafts = readdirSync(dir).filter(file => /^progress\.md\.[a-f0-9-]+\.draft$/.test(file))
    assert.equal(drafts.length, 1)
    assert.match(read(join(dir, drafts[0])).toString(), /古い版/)
    const final = await resume(from, done, { [sentFile]: sent, [receiptFile]: received })
    assert.match(final.contents, /- 状態　完了\r?\n- 完了　照合済み [a-f0-9]{64}\r?\n- 次の作業　なし/)
    const files = ['progress.md', ...final.artifacts, ...drafts].map(name => rel + '/' + name)
    assert.deepEqual(git('check-ignore', '--no-index', '--', ...files).split(/\r?\n/), files)
    assert.equal(git('ls-files', '--', '.agent/.local/'), '')
    results.push({ plugin, task: start.task, count: cases.length, sent, received, start: start.sha,
      transferred: saved.sha, completed: done.sha, staleRejected: true, ignored: files })
  }
  assert.equal(git('rev-parse', 'HEAD'), head)
  return { from, to, head, results }
}

const directions = await Promise.all(hosts.map((host, i) => direction(host, hosts[1 - i])))
const verdicts = Object.fromEntries(Object.entries(Object.groupBy(all, row => row.verdict)).map(([v, rows]) => [v, rows.length]))
const report = join(run, 'result.json')
save(report, { task, installation, grade, gradeSha, tools, total: all.length, accepted: eligible.length,
  verdicts, plugins: Object.keys(groups).length, directions })
console.log(report)
console.log('Verified in both directions:', eligible.length, '/', all.length, 'cases across', Object.keys(groups).length, 'plugins')
