// The task folder, its lock and atomic replacement. Nothing outside the task folder is written.
import { randomUUID } from 'node:crypto'
import { lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, rmdirSync, unlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { digest, InputError, need } from './files.mjs'

// FORMAT is the shape of the file, RULES the way levels are worked out from it.
const FORMAT = 1
export const RULES = 4
// When FORMAT grows, add a function that turns the old shape into the next one. Old investigations must stay readable.
const upgrades = {}
const WORK = ['.agent', '.local', 'work']
const TASK = /^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u
const pause = ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)

function enter(root, parts, create = false) {
  let dir = root
  for (const part of parts) {
    dir = join(dir, part)
    if (create) {
      try { mkdirSync(dir) } catch (error) { if (error.code !== 'EEXIST') throw error }
    }
    const info = lstatSync(dir, { throwIfNoEntry: false })
    if (!info) return null
    need(info.isDirectory() && !info.isSymbolicLink() && realpathSync.native(dir) === dir, 'unexpected link or alias: ' + parts.join('/'))
  }
  return dir
}

export function checkIgnored(repo) {
  if (!repo.git) return
  need(!repo.text('ls-files', '--', '.agent/.local/'), 'Git already tracks files under .agent/.local/. Stop and ask the user')
  need(repo.raw('check-ignore', '--no-index', '-q', '--', '.agent/.local/'),
    '.agent/.local/ is not ignored by Git. Ask the user to add the line /.agent/.local/ to .gitignore, or to ' +
    repo.text('rev-parse', '--git-path', 'info/exclude') + ' (shared by all worktrees). This script does not change either file')
}

function taskFolder(root, id) {
  need(TASK.test(id ?? '') && !id.endsWith('.'), 'invalid task ID')
  const dir = enter(root, [...WORK, id])
  need(dir, 'no such task: ' + id)
  return dir
}

export function taskIds(root) {
  const dir = enter(root, WORK)
  return dir ? readdirSync(dir).filter(name => TASK.test(name)).sort() : []
}

// Same numbering and progress heading as the other plugins, so either can resume the task.
export function createTask(repo, topic, now = new Date()) {
  const date = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map(n => String(n).padStart(2, '0')).join('')
  need(TASK.test(`${date}_01_${topic}`) && !topic.endsWith('.'), 'topic may contain letters, digits, ".", "_" and "-" only')
  const base = enter(repo.root, WORK, true)
  for (let n = 1; n <= 99; n++) {
    const prefix = `${date}_${String(n).padStart(2, '0')}_`
    if (readdirSync(base).some(name => name.startsWith(prefix))) continue
    const reservation = join(base, prefix + '.lock')
    try { mkdirSync(reservation) } catch (error) { if (error.code === 'EEXIST') continue; throw error }
    try {
      if (readdirSync(base).some(name => name.startsWith(prefix) && name !== prefix + '.lock')) continue
      const dir = join(base, prefix + topic)
      mkdirSync(dir)
      writeFileSync(join(dir, 'progress.md'), `# 作業進捗\n\n- 目的・完了条件　調査（${topic}）の報告書を作る\n` +
        `- 対象ブランチ／基準コミット　${repo.branch ?? 'なし'} / ${repo.head ?? 'なし'}\n- 状態　進行中\n- 完了　なし\n- 未完了　調査と報告\n` +
        `- 決定・制約　調査対象は変更しない\n- 成果物　なし\n- 次の作業　台帳（investigation.json）に問いを登録する\n- 更新日時　${now.toISOString()}\n`, { flag: 'wx' })
      return prefix + topic
    } finally { rmdirSync(reservation) }
  }
  need(false, 'no free task number for today')
}

function locked(dir, name, work) {
  const lock = join(dir, name + '.lock')
  const owner = join(lock, 'pid')
  for (let attempt = 0; ; attempt++) {
    try { mkdirSync(lock); break } catch (error) {
      if (!['EEXIST', 'EPERM', 'EACCES', 'EBUSY'].includes(error.code)) throw error
      if (attempt < 50) { pause(100); continue }
      const age = Math.round((Date.now() - (lstatSync(lock, { throwIfNoEntry: false })?.mtimeMs ?? Date.now())) / 1000)
      let pid = 'unknown'
      try { pid = readFileSync(owner, 'utf8') } catch { /* the owner may just be starting */ }
      need(false, `${name}.lock is held by process ${pid} for ${age} s. Remove the folder only if that process is gone`)
    }
  }
  try {
    writeFileSync(owner, String(process.pid))
    return work()
  } finally {
    try { unlinkSync(owner) } catch { /* not written */ }
    rmdirSync(lock)
  }
}

// Virus scanners may hold a new file for a moment on Windows.
function replace(path, text) {
  const draft = path + '.' + randomUUID().slice(0, 8) + '.tmp'
  writeFileSync(draft, text, { flag: 'wx' })
  for (let attempt = 0; ; attempt++) {
    try { return renameSync(draft, path) } catch (error) {
      if (attempt >= 20 || !['EPERM', 'EACCES', 'EBUSY'].includes(error.code)) { unlinkSync(draft); throw error }
      pause(50 * (attempt + 1))
    }
  }
}

const seal = ledger => digest(JSON.stringify({ ...ledger, seal: undefined }))
// Where a ledger was recorded. One that came with a repository must not open other folders of this machine.
export const homeOf = root => digest(root)
const FILE = 'investigation.json'

export function createLedger(repo, id, { depth, previous = null, joined = false, title = '' }, now = new Date()) {
  const dir = taskFolder(repo.root, id)
  need(!lstatSync(join(dir, FILE), { throwIfNoEntry: false }), 'this task already has a ledger')
  for (const name of ['workspace', 'inputs', 'evidence']) enter(dir, [name], true)
  const ledger = { format: FORMAT, rules: RULES, id, title: title || '', request: '', origin: '', depth, previous, joined,
    created: now.toISOString(), updated: now.toISOString(), base: repo.git ? { branch: repo.branch, commit: repo.head } : null,
    repos: {}, questions: [], claims: [], evidence: [], scans: [], briefs: [], reviews: [], gaps: [], next: [], hits: null }
  ledger.seal = seal(ledger)
  writeFileSync(join(dir, FILE), JSON.stringify(ledger, null, 2) + '\n', { flag: 'wx' })
  return dir
}

export function load(root, id) {
  const dir = taskFolder(root, id)
  const file = join(dir, FILE)
  // Another command may replace the ledger and its hits between the two reads. Then the file has changed, and the next look finds both.
  for (let attempt = 0; ; attempt++) {
    try { return read(dir, file, id) } catch (error) {
      if (!(error instanceof MissingError) || attempt >= 10 || digest(readFileSync(file, 'utf8')) === error.seen) throw error
      pause(20)
    }
  }
}

class MissingError extends InputError {}
function read(dir, file, id) {
  const info = lstatSync(file, { throwIfNoEntry: false })
  need(info, 'this task has no ledger. Run start --task ' + id)
  need(info.isFile() && info.nlink === 1, 'unexpected link: ' + FILE)
  const text = readFileSync(file, 'utf8')
  let ledger
  try { ledger = JSON.parse(text) } catch { need(false, FILE + ' is not valid JSON') }
  need(ledger && typeof ledger === 'object', FILE + ' is not a ledger')
  need(ledger.seal === seal(ledger), FILE + ' was edited by hand. Restore it, or start a new task')
  need(ledger.format <= FORMAT, 'this ledger was written by a newer version of the plugin. Update the plugin on this machine')
  while (ledger.format < FORMAT) ledger = upgrades[ledger.format](ledger)
  let hits = []
  if (ledger.hits) {
    need(/^hits-[0-9a-f]{12}\.jsonl$/.test(ledger.hits), 'invalid hits file name')
    let rows
    try { rows = readFileSync(join(dir, ledger.hits), 'utf8') } catch {
      throw Object.assign(new MissingError(ledger.hits + ' is missing or cannot be read. Restore it, or start a new task'), { seen: digest(text) })
    }
    need(ledger.hits === `hits-${digest(rows).slice(0, 12)}.jsonl`, ledger.hits + ' was edited by hand')
    hits = rows.split('\n').filter(Boolean).map(row => JSON.parse(row))
  }
  return { dir, ledger, hits, read: digest(text) }
}

// Another command saved first. The caller may start over from the new state.
export class ChangedError extends InputError {}

// Hits are stored under a name derived from their content, so the ledger always points to a complete file.
export function save(state, now = new Date()) {
  const { dir, ledger, hits } = state
  const file = join(dir, FILE)
  locked(dir, FILE, () => {
    if (digest(readFileSync(file, 'utf8')) !== state.read) throw new ChangedError('the ledger changed while this command was running. Run it again')
    const old = ledger.hits
    const rows = hits.map(hit => JSON.stringify(hit) + '\n').join('')
    ledger.hits = rows ? `hits-${digest(rows).slice(0, 12)}.jsonl` : null
    if (ledger.hits && ledger.hits !== old) replace(join(dir, ledger.hits), rows)
    ledger.updated = now.toISOString()
    ledger.seal = seal(ledger)
    const text = JSON.stringify(ledger, null, 2) + '\n'
    replace(file, text)
    state.read = digest(text)
    if (old && old !== ledger.hits) unlinkSync(join(dir, old))
  })
}

// Generated files are replaced only while nobody has edited them.
const marker = /\n<!-- generated from investigation\.json ([0-9a-f]{16}) -->\n$/
export function writeGenerated(dir, name, body) {
  const file = join(dir, name)
  const info = lstatSync(file, { throwIfNoEntry: false })
  if (info) {
    need(info.isFile() && info.nlink === 1, 'unexpected link: ' + name)
    const text = readFileSync(file, 'utf8')
    const found = marker.exec(text)
    need(found && digest(text.slice(0, found.index)).startsWith(found[1]), name + ' was edited by hand. Move it aside before generating it again')
  }
  replace(file, `${body}\n<!-- generated from investigation.json ${digest(body).slice(0, 16)} -->\n`)
  return file
}

export function writeNew(dir, name, text) {
  const folder = enter(dir, ['workspace'])
  need(folder, 'the workspace folder is missing')
  try { writeFileSync(join(folder, name), text, { flag: 'wx' }) } catch (error) {
    if (error.code !== 'EEXIST') throw error
    need(false, `workspace/${name} exists already and was not written by this request. Run the command again to get the next number`)
  }
  return join(folder, name)
}

export function addProgress(dir, { status, done, next, artifact }, now = new Date()) {
  const file = join(dir, 'progress.md')
  const info = lstatSync(file, { throwIfNoEntry: false })
  if (!info) return false
  need(info.isFile() && info.nlink === 1, 'unexpected link: progress.md')
  const plain = text => text.replace(/[\x00-\x1f\u2028\u2029]+/g, ' ').replaceAll('](', '] (').trim()
  locked(dir, 'progress.md', () => {
    const text = readFileSync(file, 'utf8')
    const eol = text.includes('\r\n') ? '\r\n' : '\n'
    replace(file, text + ['', '## 更新', '- 状態　' + status, '- 完了　' + plain(done), '- 次の作業　' + plain(next),
      '- 更新日時　' + now.toISOString(), `- 成果物　[成果](${artifact})`, ''].join(eol))
  })
  return true
}
