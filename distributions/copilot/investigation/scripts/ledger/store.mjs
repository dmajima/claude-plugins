// The task folder, its lock and atomic replacement. Nothing outside the task folder is written.
import { randomUUID } from 'node:crypto'
import { lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, rmdirSync, rmSync, unlinkSync, writeFileSync } from 'node:fs'
import { hostname } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { addUpdate, checkTopic, dayIn, firstContents, zoneIn } from '../_shared/work/progress.mjs'
import { Refusal } from '../_shared/work/report.mjs'
import { openStore } from '../_shared/work/storage.mjs'
import { digest, InputError, need } from './files.mjs'
import { HIDDEN } from './mask.mjs'
import { openMemory } from './memory.mjs'
import { READING } from './outline.mjs'

// FORMAT is the shape of the file, RULES the way levels are worked out from it. READING, in outline.mjs, is the way the lines around a quotation are read. A ledger names all three, because an older plugin cannot judge what a newer one wrote.
const FORMAT = 2
export const RULES = 9
// When FORMAT grows, add a function that turns the old shape into the next one. Old investigations must stay readable.
const upgrades = { 1: ledger => ({ ...ledger, format: 2, copies: {}, pages: {} }) }
export const WORK = ['.agent', '.local', 'work']
// Claude Code says so. Other hosts do not tell.
export const inCloud = process.env.CLAUDE_CODE_REMOTE === 'true'
const TASK = /^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u
export const pause = ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)
// Virus scanners may hold a new file for a moment on Windows.
export function patiently(work) {
  for (let attempt = 0; ; attempt++) {
    try { return work() } catch (error) {
      if (attempt >= 20 || !['EPERM', 'EACCES', 'EBUSY'].includes(error.code)) throw error
      pause(50 * (attempt + 1))
    }
  }
}

export function enter(root, parts, create = false) {
  let dir = root
  for (const part of parts) {
    dir = join(dir, part)
    if (create) {
      try { mkdirSync(dir) } catch (error) {
        need(!['EACCES', 'EPERM', 'EROFS', 'ENOSPC', 'ENOTDIR'].includes(error.code), `cannot make the folder ${dir} (${error.code}). Without it there is no ledger`)
        if (error.code !== 'EEXIST') throw error
      }
    }
    const info = lstatSync(dir, { throwIfNoEntry: false })
    if (!info) return null
    need(info.isDirectory() && !info.isSymbolicLink() && realpathSync.native(dir) === dir, `${part} is not an ordinary folder here, but a file, a link or an alias (${parts.join('/')}). Ask the user what it is`)
  }
  return dir
}

// Nothing in here belongs into a commit. The folder says so itself, so neither the settings of the project nor those in .git change, and nobody has to be asked.
// Where a rule of the project is stronger, the work goes on all the same, and the answer is what the user has to hear once.
export function keepOut(repo, id) {
  if (!repo.git) return null
  const task = TASK.test(id ?? '') ? id : `${dayIn(zoneIn(null), new Date())}_01_x`
  // Git has words of its own for a path that leads through a link, and they help nobody. Nothing is written behind one either.
  for (const parts of [[MEMORY], [task, 'workspace']]) enter(repo.root, [...WORK, ...parts])
  // These two are only read, and a quotation does not follow a link. For Git the link is a file of its own.
  const handed = ['inputs', 'evidence'].map(name => lstatSync(join(repo.root, ...WORK, task, name), { throwIfNoEntry: false })?.isSymbolicLink() ? name : name + '/x')
  const tracked = repo.tracksArea()
  need(!tracked, `Git already tracks files under .agent/.local/: ${tracked}, in whatever spelling of that folder. The command git ls-files -- ":(icase).agent" ":(icase)ag*~*" shows them. Stop and ask the user`)
  // A rule may exclude the folder and take a part of it back, or exclude some of the files only. So ask for the folder of the task and for what is written there. Git answers with those that are excluded.
  const places = [...['', 'progress.md', FILE, 'hits-x.jsonl', 'report.md', 'workspace/x', ...handed].map(name => `${task}/${name}`), `${MEMORY}/${task}.json`].map(path => [...WORK, path].join('/'))
  const hidden = () => repo.text('check-ignore', '--no-index', '--', ...places)?.split('\n').length === places.length
  if (hidden()) return null
  const file = join(enter(repo.root, WORK.slice(0, 2), true), '.gitignore')
  try { writeFileSync(file, '# Records of investigations. This folder keeps itself out of every commit. The slash keeps its files open to a search that starts inside.\n/*\n', { flag: 'wx' }) } catch (error) { if (error.code !== 'EEXIST') throw error }
  return hidden() ? null : 'a rule of this repository brings .agent/.local/ back into Git, so these records show up as new files. Ask the user once whether the line /.agent/.local/ may go into .gitignore. The work goes on either way'
}

// Numbers, dates, the progress file and its lock are the ones that all plugins share. A refusal of theirs begins with a code that _shared/work/guide.md explains.
// The command work.mjs beside them is not used: it wants a commit and a branch, and an investigation may begin in a folder without Git, in a new repository and on no branch.
// It may quote what stands in the repository, so signs that hide a text are written out.
const written = text => text.slice(0, 600).replace(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/gu, c => `<U+${c.codePointAt(0).toString(16).toUpperCase().padStart(4, '0')}>`)
const shared = work => { try { return work() } catch (error) { if (error instanceof Refusal) throw new InputError(`${error.reason}: ${written(error.message)}`); throw error } }
// Who holds a lock, for the user who has to find out whether that work still goes on. Whoever starts a command may say it better (--owner).
const OWNER = 'investigation'
// The days of the task numbers are those of the project, or of Japan. A new number must be right, so whoever cannot read which region it is stops and says why.
const zoneFor = files => { try { return zoneIn(files.read('.agent/project.md')) } catch (error) { need(!error.syscall, `.agent/project.md cannot be read (${error.code}), and it may name the region whose days the task numbers count. Ask the user to make it readable, or to close the program that holds it open, then start again`); throw error } }
// Dates that are only shown follow them. Where the region cannot be told, they are those of Japan, and nothing stops.
const zoneOf = root => { try { return zoneIn(openStore(root).read('.agent/project.md')) } catch (error) { if (error instanceof Refusal || error.syscall) return zoneIn(null); throw error } }
// A date for people to read, in those days, whatever the clock of the machine says.
export const calendar = root => { let zone; return iso => dayIn(zone ??= zoneOf(root), new Date(iso)).replace(/(\d\d)(\d\d)$/, '-$1-$2') }
// One line that holds no link: whoever resumes the task takes every link in the progress file for a result.
const plain = text => text.replace(/[\x00-\x1f\u2028\u2029]+/g, ' ').replaceAll('](', '] (').trim()

function taskFolder(root, id) {
  need(TASK.test(id ?? '') && !id.endsWith('.'), 'invalid task ID')
  const dir = enter(root, [...WORK, id])
  need(dir, `no such task: ${id}. Find it with list, and give the folder where the work began as --root`)
  return dir
}

export function taskIds(root) {
  const dir = enter(root, WORK)
  return dir ? readdirSync(dir).filter(name => TASK.test(name)).sort() : []
}

// A copy takes a while. Find what is wrong with the rest of the request before it is taken.
export function checkStart(root, id, topic) {
  if (!id) { shared(() => checkTopic(topic)); if (enter(root, WORK.slice(0, 1))) shared(() => zoneFor(openStore(root))) }
  const dir = id ? taskFolder(root, id) : null
  need(!dir || !lstatSync(join(dir, FILE), { throwIfNoEntry: false }), 'this task already has a ledger')
  return dir
}

// The same numbers, dates and progress file as the other plugins, so either can resume the task. `copied` is the copy that is looked at instead of this folder, and in words where it came from.
// The branch and the commit are those of this folder, because the task is resumed here. Only a folder that has none of its own names those of the copy.
export function createTask(repo, topic, { copied = null, owner = OWNER, now = new Date() } = {}) {
  enter(repo.root, WORK, true)
  return shared(() => {
    const files = openStore(repo.root), work = WORK.join('/'), day = dayIn(zoneFor(files), now), name = checkTopic(topic), { branch, head } = (repo.branch && repo.head) || !copied ? repo : copied.repo
    const goal = plain(`調査（${name}）の報告書を作る${copied ? `。対象は ${copied.place}` : ''}`)
    const { updated } = addUpdate(firstContents({ goal, branch: branch ?? 'なし', head: head ?? 'なし', now }), { status: '進行中', done: '作業フォルダを作った', decision: '調査の対象は変更しない', next: '台帳（investigation.json）に問いを登録する', now })
    for (let n = 1; n <= 99; n++) {
      const target = `${day}_${String(n).padStart(2, '0')}`, task = `${target}_${name}`, reservation = `${target}_.lock`, taken = () => files.list(work).filter(entry => entry.startsWith(target + '_'))
      if (taken().length) continue
      const made = files.exclusive(`${work}/${reservation}`, { owner, target, clock: () => new Date() }, () => {
        if (taken().some(entry => entry !== reservation)) return null
        files.folder(`${work}/${task}`)
        files.create(`${work}/${task}/progress.md`, updated)
        return { task }
      }, () => null)
      if (made) return made.task
    }
    need(false, `no free task number for ${day}`)
  })
}

// A command that was stopped leaves its lock behind. Whether its process is still there can only be told on the same machine.
const readOwner = lock => { try { return readFileSync(join(lock, 'pid'), 'utf8') } catch { return '' } }
const isLost = owner => {
  const [pid, ...host] = owner.split(' ')
  if (!/^\d+$/.test(pid) || host.join(' ') !== hostname()) return false
  try { process.kill(Number(pid), 0); return false } catch (error) { return error.code === 'ESRCH' }
}
export function locked(dir, name, work) {
  const lock = join(dir, name + '.lock')
  const owner = join(lock, 'pid')
  for (let attempt = 0; ; attempt++) {
    try { mkdirSync(lock); break } catch (error) {
      if (!['EEXIST', 'EPERM', 'EACCES', 'EBUSY'].includes(error.code)) throw error
      if (attempt < 50 && !(attempt % 10 === 9 && isLost(readOwner(lock)))) { pause(100); continue }
      const held = readOwner(lock)
      if (attempt < 50) {
        // Only one of those who wait can move it away.
        const aside = `${lock}-${randomUUID().slice(0, 8)}`
        try { renameSync(lock, aside) } catch { continue }
        if (readOwner(aside) !== held) { try { renameSync(aside, lock) } catch { /* somebody has taken it again */ } continue }
        try { unlinkSync(join(aside, 'pid')); rmdirSync(aside) } catch { /* an empty folder beside it does no harm */ }
        continue
      }
      const age = Math.round((Date.now() - (lstatSync(lock, { throwIfNoEntry: false })?.mtimeMs ?? Date.now())) / 1000)
      need(false, `${name}.lock is held by process ${held.split(' ')[0] || 'unknown'} for ${age} s. Remove the folder only if that process is gone`)
    }
  }
  try {
    writeFileSync(owner, `${process.pid} ${hostname()}`)
    return work()
  } finally {
    try { unlinkSync(owner) } catch { /* not written */ }
    rmdirSync(lock)
  }
}

function replace(path, text) {
  const draft = path + '.' + randomUUID().slice(0, 8) + '.tmp'
  writeFileSync(draft, text, { flag: 'wx' })
  try { patiently(() => renameSync(draft, path)) } catch (error) { unlinkSync(draft); throw error }
}

// What was hidden is remembered beside the task folders, and not in them, because this file must not be handed on with one of them.
const MEMORY = '.fingerprints'
function readMemory(dir, id) {
  const folder = enter(dirname(dir), [MEMORY]), file = folder && join(folder, id + '.json'), info = file && lstatSync(file, { throwIfNoEntry: false })
  if (!info) return openMemory()
  need(info.isFile() && info.nlink === 1, 'unexpected link: ' + file)
  try { return openMemory(JSON.parse(readFileSync(file, 'utf8'))) } catch { need(false, `${file} cannot be read. It tells what must stay hidden. Restore it, or delete it when it is lost for good`) }
}
const writeMemory = (dir, id, memory) => replace(join(enter(dirname(dir), [MEMORY], true), id + '.json'), JSON.stringify(memory) + '\n')

const seal = ledger => digest(JSON.stringify({ ...ledger, seal: undefined }))
// Where a ledger was recorded. One that came with a repository must not open other folders of this machine.
export const homeOf = root => digest(root)
const FILE = 'investigation.json'

export const baseOf = repo => repo.git ? { branch: repo.branch, commit: repo.head } : null
export function createLedger(repo, id, { depth, previous = null, joined = false, title = '', about = repo, copies = {}, pages = {}, memory, keys }, now = new Date()) {
  checkStart(repo.root, id)
  const dir = taskFolder(repo.root, id)
  for (const name of ['workspace', 'inputs', 'evidence']) enter(dir, [name], true)
  const ledger = { format: FORMAT, rules: RULES, reading: READING, id, title: title || '', request: '', origin: '', depth, previous, joined,
    created: now.toISOString(), updated: now.toISOString(), base: baseOf(about),
    home: homeOf(repo.root), keys: keys ?? [], repos: {}, copies, pages, questions: [], claims: [], evidence: [], scans: [], briefs: [], reviews: [], gaps: [], next: [], hits: null }
  ledger.seal = seal(ledger)
  // What the investigation before this one has hidden stays hidden here. An older one with the same number is gone, and nobody needs its fingerprints any more.
  if (memory && !memory.isEmpty) writeMemory(dir, id, memory); else { const folder = enter(dirname(dir), [MEMORY]); if (folder) rmSync(join(folder, id + '.json'), { force: true }) }
  writeFileSync(join(dir, FILE), JSON.stringify(ledger, null, 2) + '\n', { flag: 'wx' })
  return dir
}

export function load(root, id) {
  const dir = taskFolder(root, id)
  const file = join(dir, FILE)
  // Another command may replace the ledger and its hits between the two reads. Then the file has changed, and the next look finds both.
  for (let attempt = 0; ; attempt++) {
    try { return { ...read(dir, file, id), day: calendar(root) } } catch (error) {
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
  let ledger, strange
  // A ledger can come with a repository. What it hands to Git as a version must be one, and no option.
  try { ledger = JSON.parse(text, (key, value) => { if (key === 'commit' && value && !/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(value)) strange = true; return value }) } catch { need(false, FILE + ' is not valid JSON') }
  need(ledger && typeof ledger === 'object' && !strange, FILE + ' is not a ledger')
  need(ledger.seal === seal(ledger), FILE + ' was edited by hand. Restore it, or start a new task')
  need(ledger.id === id, `${FILE} belongs to the task ${String(ledger.id).slice(0, 100)}. Give the folder that name again`)
  need(ledger.format <= FORMAT && !(ledger.rules > RULES) && !(ledger.reading > READING), 'this ledger was written by a newer version of the plugin. Update the plugin on this machine')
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
  // Before there were fingerprints, a ledger did not name any. What it has hidden is known nowhere, and the empty name stands for that.
  ledger.keys ??= [...ledger.evidence.map(e => e.excerpt), ...hits.map(hit => hit.text)].some(words => words?.includes(HIDDEN)) ? [''] : []
  return { dir, ledger, hits, memory: readMemory(dir, id), read: digest(text) }
}

// Another command saved first. The caller may start over from the new state.
export class ChangedError extends InputError {}

// Hits are stored under a name derived from their content, so the ledger always points to a complete file.
export function save(state, now = new Date()) {
  const { dir, ledger, hits } = state
  const file = join(dir, FILE)
  locked(dir, FILE, () => {
    if (digest(readFileSync(file, 'utf8')) !== state.read) throw new ChangedError('the ledger changed while this command was running. Run it again')
    // The ledger names every key that was used for it. On another machine it is another one.
    if (state.memory?.isDirty) { writeMemory(dir, ledger.id, state.memory); ledger.keys = [...new Set([...ledger.keys, state.memory.name])] }
    const old = ledger.hits
    const rows = hits.map(hit => JSON.stringify(hit) + '\n').join('')
    ledger.hits = rows ? `hits-${digest(rows).slice(0, 12)}.jsonl` : null
    if (ledger.hits && ledger.hits !== old) replace(join(dir, ledger.hits), rows)
    ledger.updated = now.toISOString()
    ledger.reading = READING
    ledger.seal = seal(ledger)
    const text = JSON.stringify(ledger, null, 2) + '\n'
    replace(file, text)
    state.read = digest(text)
    // The ledger is saved by now. A list that another program holds open may stay, and nothing reads it any more.
    if (old && old !== ledger.hits) try { patiently(() => unlinkSync(join(dir, old))) } catch { /* it does no harm */ }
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
  // Whoever hands a task over may leave this folder out.
  const folder = enter(dir, ['workspace'], true)
  try { writeFileSync(join(folder, name), text, { flag: 'wx' }) } catch (error) {
    if (error.code !== 'EEXIST') throw error
    need(false, `workspace/${name} exists already and was not written by this request. Run the command again to get the next number`)
  }
  return join(folder, name)
}

// The answer is the lock, when it stays behind although the work is done, and nothing otherwise.
export function addProgress(dir, { status, done, next, artifact }, { owner = OWNER, now = new Date() } = {}) {
  return shared(() => {
    const files = openStore(resolve(dir, '../../../..')), target = basename(dir), file = [...WORK, target, 'progress.md'].join('/'), lock = file + '.lock'
    if (!files.stat(file)) return null
    for (const began = Date.now(); ; pause(100)) {
      const waited = Date.now() - began
      let saved
      try {
        saved = files.exclusive(lock, { owner, target, clock: () => new Date() }, () => {
          const old = files.read(file)
          return files.replace(file, digest(old), addUpdate(old.toString('utf8'), { status, done: plain(done), next: plain(next), now, artifact }).updated) && {}
        }, () => null)
      } catch (error) {
        // An editor or a virus scanner may hold the file itself open. On Windows nobody can replace it for so long.
        if (!['EPERM', 'EACCES', 'EBUSY'].includes(error.code)) throw error
        need(waited < 10000, `another program holds progress.md open, or it may not be written (${error.code}). The other files of this command are complete. Close that program, then run the command again`)
        continue
      }
      if (saved) return saved.lockLeft ?? null
      // Whoever updates the task with work.mjs holds the same lock, and only for a moment.
      if (waited >= 5000) throw new Refusal('PROGRESS_LOCKED', files.blocker(lock, new Date()).text)
    }
  })
}
