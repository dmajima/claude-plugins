// Local progress ledger. No host state, network, automatic migration or Git writes.
import { execFileSync } from 'node:child_process'
import { createHash, randomUUID } from 'node:crypto'
import { lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync,
  renameSync, rmdirSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { readProgress, safe } from './progress-anchor.mjs'

const work = '.agent/.local/work'
const hash = data => createHash('sha256').update(data).digest('hex')
const states = ['進行中', '保留', '引き継ぎ待ち', '完了']
const validTask = /^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u

function check(ok, reason) {
  if (!ok) throw Error(reason)
}

function line(text, name) {
  check(text?.trim() && !/[\x00-\x1f\u2028\u2029]|\]\(/.test(text), `Expected plain text --${name}`)
  return text.trim()
}

function run() {
  const { positionals, values: args } = parseArgs({
    allowPositionals: true, options: {
      ...Object.fromEntries(['root', 'task', 'topic', 'goal', 'sha', 'done', 'next', 'status', 'artifact']
        .map(key => [key, { type: 'string' }])), apply: { type: 'boolean' }
    }
  })
  const [command] = positionals
  check(positionals.length === 1 && ['start', 'resume', 'update'].includes(command), 'Use start, resume or update')
  const allowed = { start: ['topic', 'goal', 'apply'], resume: ['task'],
    update: ['task', 'sha', 'done', 'next', 'status', 'artifact', 'apply'] }
  check(Object.keys(args).every(k => k === 'root' || allowed[command].includes(k)), 'Unexpected option')
  const git = (...params) => execFileSync('git', params, { cwd: root, encoding: 'utf8' }).trim()
  const root = resolve(args.root ?? execFileSync('git', ['rev-parse', '--show-toplevel'],
    { encoding: 'utf8' }).trim())
  check(root === realpathSync.native(root), 'Unexpected root link or alias')
  check(realpathSync.native(git('rev-parse', '--show-toplevel')) === root, 'Expected Git root')
  // A task created by another plugin may predate any project documentation.
  // Git identity, exclusion and progress checks below remain mandatory.
  const branch = git('branch', '--show-current')
  check(branch && !git('ls-files', '--', '.agent/.local/'), 'Detached HEAD or tracked local files')
  const head = git('rev-parse', '--verify', 'HEAD')
  const base = safe(root, work, true)
  git('check-ignore', '--no-index', '-q', '--', '.agent/.local/')
  const now = new Date()
  if (command === 'start') {
    const topic = args.topic ?? ''
    const goal = line(args.goal, 'goal')
    const date = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map(v => String(v).padStart(2, '0')).join('')
    check(validTask.test(`${date}_01_${topic}`) && !topic.endsWith('.'), 'Invalid topic')
    if (args.apply) mkdirSync(base, { recursive: true })
    const contents = `# 作業進捗\n\n- 目的・完了条件　${goal}\n- 対象ブランチ／基準コミット　${branch} / ${head}\n` +
      `- 状態　進行中\n- 完了　なし\n- 未完了　${goal}\n- 決定・制約　指定の作業範囲を守る\n` +
      `- 成果物　なし\n- 次の作業　入力と規約を確認\n- 更新日時　${now.toISOString()}\n`
    for (let i = 1; i <= 99; i++) {
      const prefix = `${date}_${String(i).padStart(2, '0')}_`
      const task = prefix + topic
      if (lstatSync(base, { throwIfNoEntry: false }) && readdirSync(base).some(p => p.startsWith(prefix))) continue
      if (!args.apply) return { preview: true, task, contents }
      // Reserve the number, not only the topic, across cooperating creators.
      const reservation = join(base, prefix + '.lock')
      try { mkdirSync(reservation) } catch (e) { if (e.code === 'EEXIST') continue; throw e }
      try {
        if (readdirSync(base).some(p => p.startsWith(prefix) && p !== prefix + '.lock')) continue
        const dir = safe(root, work + '/' + task, true)
        mkdirSync(dir)
        writeFileSync(join(dir, 'progress.md'), contents, { flag: 'wx' })
        return { task, sha: hash(contents) }
      } finally { rmdirSync(reservation) }
    }
    throw Error('No available number')
  }

  const task = args.task
  check(validTask.test(task ?? '') && !task.endsWith('.') && readdirSync(base).includes(task), 'Specify an existing task')
  const dir = safe(root, work + '/' + task)
  const file = safe(dir, 'progress.md')
  const data = readFileSync(file)
  const { contents, artifacts } = readProgress(data, dir, branch, git)
  const sha = hash(data)
  if (command === 'resume') return { task, sha, contents, artifacts }
  check(/^[a-f0-9]{64}$/.test(args.sha ?? '') && states.includes(args.status), 'Expected SHA-256 and status')
  const added = ['## 更新', '- 状態　' + args.status, '- 完了　' + line(args.done, 'done'),
    '- 次の作業　' + line(args.next, 'next'), '- 更新日時　' + now.toISOString()]
  if (args.artifact) {
    check(lstatSync(safe(dir, args.artifact)).isFile(), 'Invalid artifact')
    const href = args.artifact.split('/').map(part =>
      encodeURIComponent(part).replaceAll('(', '%28').replaceAll(')', '%29')).join('/')
    added.push(`- 成果物　[成果](${href})`)
  }
  const nl = contents.includes('\r\n') ? '\r\n' : '\n'
  const changes = added.join(nl) + nl
  if (!args.apply) return { preview: true, task, sha, changes, conflict: sha !== args.sha }
  const draft = file + '.' + randomUUID() + '.draft'
  const lock = file + '.lock'
  const conflict = () => {
    writeFileSync(draft, changes, { flag: 'wx' })
    throw Error(`Progress conflict. Review draft: ${draft}`)
  }
  try { mkdirSync(lock) } catch (e) { if (e.code === 'EEXIST') return conflict(); throw e }
  try {
    const updated = contents + nl + changes
    if (args.sha !== sha || hash(readFileSync(safe(dir, 'progress.md'))) !== sha) return conflict()
    writeFileSync(draft, updated, { flag: 'wx', mode: lstatSync(file).mode })
    check(hash(readFileSync(safe(dir, 'progress.md'))) === sha, `Progress changed. Review draft: ${draft}`)
    renameSync(draft, file)
    return { task, sha: hash(updated), status: args.status }
  } finally { rmdirSync(lock) }
}

try { console.log(JSON.stringify(run())) } catch (e) {
  console.error(e.message)
  process.exitCode = 1
}
