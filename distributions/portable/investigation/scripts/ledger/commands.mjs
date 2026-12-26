// What the two entries can do. They write only inside .agent/.local/work/ of the given root, and a rule beside it that keeps the folder out of Git.
// Text and search words are read from a notes file, never from the command line.
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { amend, leftIn } from './amend.mjs'
import { issueBrief } from './brief.mjs'
import { inside } from './capture.mjs'
import { checkPlace, folderOf, isFolder, openCopy, placeCopy, sourceOf, staysHere, takeCopy } from './copies.mjs'
import { openTo, parseNotes } from './fields.mjs'
import { decode, InputError, isEnvFile, locate, need } from './files.mjs'
import { openRepository } from './git.mjs'
import { heirsOf } from './heirs.mjs'
import { listCommits, showCommit, showSince } from './history.mjs'
import { basisOf, evaluate, isLeft, leansOn, LEVELS, restsOn } from './level.mjs'
import { readAddress } from './links.mjs'
import { cover, isMixture, knownSecrets } from './mask.mjs'
import { applyNotes } from './notes.mjs'
import { isAlive } from './place.mjs'
import { compareScans, hintsOf, inspectAll } from './recheck.mjs'
import { renderExternal, renderReport } from './report.mjs'
import { listFiles, sealed, unread } from './scan.mjs'
import { keyword } from './secrets.mjs'
import { placesOf } from './spans.mjs'
import { addProgress, baseOf, calendar, ChangedError, checkStart, createLedger, createTask, homeOf, inCloud, keepOut, load, pause, RULES, save, taskIds, writeGenerated, writeNew } from './store.mjs'
import { inEnglish, SKIP_WORDS, some, span, speaksOfHome, STATUS_NAMES, versionOf } from './words.mjs'

const allowed = {
  start: ['topic', 'task', 'depth', 'previous', 'from', 'at', 'history', 'owner'], copy: ['task', 'from', 'as', 'at', 'history'], add: ['task', 'notes'], history: ['task', 'repo', 'path', 'lines', 'find', 'at', 'commit', 'limit', 'since'], show: ['task', 'q', 'state', 'limit'], brief: ['task', 'for', 'targets', 'lens', 'q'],
  report: ['task', 'for', 'owner'], recheck: ['task'], list: []
}
// Runs before anything is saved or said.
let check = () => {}
const keep = state => { check(); save(state) }
// Whatever leaves this program passes here: no value that is known goes out, wherever it came from.
let veil = text => text
const print = (...lines) => { check(); say(...lines) }, say = (...lines) => console.log(veil(lines.flat().filter(line => line !== null && line !== undefined).join('\n')))
const matches = (value, pattern, name) => { need(value === undefined || pattern.test(value), 'invalid --' + name); return value }
const slashes = path => path.replaceAll('\\', '/')
// The host and a short name for the session, as in claude-code:3f2a. It stands in a lock while that is held, and helps the user when one stays behind.
const ownerIn = ({ owner }) => matches(owner, /^[\p{L}\p{N}][\p{L}\p{N}:._-]{0,59}$/u, 'owner. Write the host and a short name for the session, such as claude-code:3f2a')
const stateOf = q => `${q.id} ${q.status}${q.level ? ' ' + q.level : ''}${q.written ? ' (as written in documents, not checked in the system)' : ''}`

// A ledger can come with a repository. It must not make this command read other folders of the machine, or go to an address that it names.
function adopt(home, { ledger }) {
  const names = Object.keys(ledger.repos), copies = Object.values(ledger.copies)
  const strange = names.length + copies.length > 0 && (ledger.home !== homeOf(home.root) || (home.git && home.text('ls-files', '--', `.agent/.local/work/${ledger.id}/`)))
  // Whatever is registered from here on was registered here.
  ledger.home = homeOf(home.root)
  if (!strange) return []
  ledger.repos = {}
  ledger.pages = {}
  for (const copy of copies) copy.foreign = true
  return names.length ? [`this ledger was not recorded in this folder, so the other folders it names are not opened: ${names.join(', ')}. Register them again under "repos" to use them`] : []
}

const nameOf = name => name || 'target'
const describeCopy = (name, { copy, head, branch, taken, shallow }, day) => `${nameOf(name)} is a copy of ${copy.from}, ${branch ?? copy.at ?? 'detached'} ${head.slice(0, 10)}, taken on ${day(taken)}${branch ? '' : /^refs\/(?!tags\/)/.test(copy.at ?? '') ? '. This name can move on. Take the copy again to see where it is now' : '. A fixed version, which does not move on'}${shallow ? '. Without the history before it' : ''}`

// For a moment there is none, while another command puts a newer one in its place.
function patientCopy(dir, record) {
  for (let attempt = 0; ; attempt++) {
    try { const copy = openCopy(dir, record); if (copy || attempt === 3) return copy } catch (error) { if (attempt === 3) throw error }
    pause(150)
  }
}

// Whoever reads the conversation has seen it already. That is for the user to hear.
const amendedIn = (ids, files) => `${ids.length ? `a value that is hidden now also stood in ${ids.join(', ')}, and is hidden there as well` : 'a value that is hidden now was written down before'}${files.length ? `. It still stands in ${some(files)}. Make a report again, and take it out of the other files` : ''}`
// Another machine recorded this ledger or the one before it, or the fingerprints are gone.
const isForgotten = ({ ledger, memory }) => ledger.keys.some(name => name !== memory.name), FORGOTTEN = 'what this ledger has hidden is remembered only where it was recorded (.agent/.local/work/.fingerprints/ there). Here such a value is hidden only where a name or the settings tell that it is one, and nobody can tell whether it changed'
function openTask(root, id, { writes = false } = {}) {
  const home = openRepository(root)
  if (writes) keepOut(home, id)
  const state = load(home.root, id), { ledger } = state, notices = adopt(home, state), copies = new Map(Object.entries(ledger.copies).map(([name, record]) => [name, patientCopy(state.dir, record)]))
  const lost = [...copies].filter(([, copy]) => !copy).map(([name]) => `the copy of ${ledger.copies[name].from} is gone. Take it again: ${staysHere(ledger.copies[name].from) ? 'ledger.mjs' : 'fetch.mjs'} copy --task ${id}${ledger.copies[name].foreign ? ` --from ${ledger.copies[name].from}${ledger.copies[name].at ? ' --at ' + ledger.copies[name].at : ''}` : ''}${name ? ' --as ' + name : ''}${ledger.copies[name].foreign ? '. This ledger was not recorded here, so look at that address first' : ''}`)
  // Half of the old copy and half of the new one make a wrong answer. This error lets the command begin again.
  check = () => { if ([...copies.values()].some(copy => copy && !copy.steady())) throw new ChangedError('a copy was taken again while this command was reading it. Run it again') }
  need(copies.get('') !== null, lost[0])
  notices.push(...lost, ...[...copies].filter(([, copy]) => copy).map(([name, copy]) => describeCopy(name, copy, state.day)))
  // Everything speaks about the files of the copy, when there is one. The task folder stays where the work began.
  const repo = copies.get('') ?? home, repos = new Map([['', repo], ...[...copies].filter(([name, copy]) => name && copy)])
  for (const [name, path] of Object.entries(ledger.repos)) {
    try { repos.set(name, openRepository(path)) } catch (error) { if (!(error instanceof InputError) && error.code !== 'ENOENT') throw error }
  }
  const refresh = () => {
    state.places = inspectAll(state, repos)
    state.states = new Map([...state.places].map(([key, place]) => [key, place.blind ? 'blind' : place.state]))
  }
  refresh()
  if (ledger.rules !== RULES) notices.push(`recorded under level rules ${ledger.rules}. Levels are worked out again under rules ${RULES} and may differ from the old report`)
  // What the settings of today give away, and what was hidden before. A word that the user has declared public may be shown.
  let words
  let names
  // Where a recorded line of this file held a hidden value, another one may have taken its place. That is a guess, so it is hidden there only, and not learned (`tied`) for other places.
  const finders = new Map(), again = (text, path, sure) => {
    if (!path) return []
    if (!finders.has(path)) finders.set(path, heirsOf([...ledger.evidence.filter(e => e.path === path && e.excerpt).flatMap(e => e.excerpt.split('\n')), ...state.hits.filter(hit => hit.path === path).map(hit => hit.text)]))
    return finders.get(path)(text, sure)
  }
  const isName = state.memory.isName = word => (names ??= namesIn(state.dir, repos)).has(word)
  const known = { memory: state.memory, get words() { return words ??= knownSecrets(envFiles(state.dir, repos)) }, spans: (text, path, tied) => openTo(ledger.questions, text => { const sure = [...placesOf(known.words, text, isName), ...state.memory.spans(text)]; return tied ? sure : [...sure, ...again(text, path, sure)] })(text) }
  veil = text => cover(text, known.spans(text))
  // The settings may know more by now than when something was recorded. No command shows any of it, not even a part, and the ledger does not keep it either.
  const inSettings = openTo(ledger.questions, text => placesOf(known.words, text, isName)), amended = amend(state, inSettings, [...known.words.keys()])
  if (amended.length) { for (const [value, isWeak] of known.words) state.memory.keep(value, isWeak); keep(state) }
  const task = { repo, state, repos, refresh, notices, amended, known, forget: () => { words = undefined }, get missed() { return [amended.length ? amendedIn(amended, leftIn(state.dir, inSettings)) : null, isForgotten(state) ? FORGOTTEN : null].filter(Boolean) } }
  notices.push(...task.missed)
  return task
}

// What became of every quotation since it was recorded, in words, and those that no longer say the same
function quotationsOf({ ledger, places }) {
  const told = new Map(), changed = new Map()
  for (const e of ledger.evidence) {
    const now = places.get(e.id)
    if (now.state === 'same' && !now.manual && !now.taken && !now.note) continue
    const place = e.path ? `${inRepo(e)}${e.path}${e.lines ? ':' + span(e.lines) : ''}` : e.url ?? e.who ?? e.commit.slice(0, 10), here = now.lines && `${inRepo(e)}${now.path ?? e.path}:${span(now.lines)}`
    if (now.manual) { told.set(e.id, `${e.id} by hand: ${place}${e.accessed ? ` (read on ${e.accessed})` : ''}`); continue }
    if (now.taken && now.state === 'same') { told.set(e.id, `${e.id} as taken: ${place} (${now.note ?? `${e.kind}, ${e.origin ?? e.where}`})`); continue }
    told.set(e.id, `${e.id} ${now.state === 'away' ? 'not compared' : now.state}: ${place}${here && here !== place && !['changed', 'ambiguous'].includes(now.state) ? ` -> ${here}` : ''}${now.note ? ` (${now.note})` : ''}`)
    if (['changed', 'missing', 'ambiguous', 'around'].includes(now.state)) changed.set(e.id, `${e.id} ${now.state === 'around' ? 'stands in changed surroundings' : now.state}`)
  }
  return { told, changed }
}

// The names of folders and files, and what the settings hold under an ordinary name, such as DB_DATABASE. A password that is the same word gives nothing away there.
function namesIn(dir, repos) {
  const names = new Set()
  for (const repo of repos.values()) for (const path of [repo.root, ...listFiles(repo).files]) for (const name of path.split(/[\\/]/)) names.add(name).add(name.replace(/\.\w+$/, ''))
  for (const file of envFiles(dir, repos)) for (const row of (decode(readFileSync(file))?.text ?? '').split(/\r?\n/)) { const [, name, value] = /^\s*(?:export\s+)?([\w.]+)\s*=\s*["']?([^\s"'#]+)/.exec(row) ?? []; if (value && !keyword.test(name) && !isMixture(value)) names.add(value) }
  return names
}

// Their values may turn up in a log or a sentence, wherever the file with the value lies.
function envFiles(dir, repos) {
  const handed = ['inputs', 'evidence'].filter(name => existsSync(join(dir, name))).flatMap(name => readdirSync(join(dir, name), { recursive: true, withFileTypes: true }))
  return [...[...repos.values()].flatMap(repo => listFiles(repo).files.filter(isEnvFile).flatMap(path => { try { return locate(repo.root, path).full } catch { return [] } })), ...handed.filter(entry => entry.isFile() && isEnvFile(entry.name)).map(entry => join(entry.parentPath, entry.name))]
}

// Whoever takes up an investigation, or speaks about it, needs its words and its places, with the numbers of today. Those of an old report, or of its lines, are easily mistaken for them.
const quote = ({ text }) => text.length > 200 ? text.slice(0, 200) + '…' : text
function placeOf(key, { ledger, places }) {
  const e = ledger.evidence.find(item => item.id === key), s = ledger.scans.find(item => item.id === key), now = places.get(key)
  if (!e) return s ? `${key} search for "${s.find ?? s.regex}"` : key
  return `${key} ${e.path ? `${e.repo ? `[${e.repo}] ` : ''}${now.path ?? e.path}${e.lines ? ':' + span(now.lines && isAlive(now.state) ? now.lines : e.lines) : ''}` : e.url ?? e.who ?? e.commit.slice(0, 10)}${now.state === 'away' ? ' (not compared)' : isAlive(now.state) ? '' : ` (${now.state})`}`
}

function summary({ state }, { isFull = false } = {}) {
  const { claims, questions } = evaluate(state.ledger, state.hits, state.states)
  const lines = []
  for (const result of questions) {
    const q = state.ledger.questions.find(item => item.id === result.id)
    lines.push(`${q.id} [${q.type}] ${stateOf(result).slice(q.id.length + 1)}${result.todo.length ? ' | todo: ' + result.todo.map(inEnglish).join('; ') : ''}${result.held.length ? ' | held down: ' + result.held.map(inEnglish).join('; ') : ''}`)
    if (isFull) lines.push('  ' + quote(q))
    for (const c of state.ledger.claims.filter(item => item.q === q.id)) {
      const r = claims.get(c.id)
      // What was wrong with the old wording is settled. Naming it again would look like work that is left.
      lines.push(r.replacedBy ? `  ${c.id} replaced by ${r.replacedBy}` : `  ${c.id} ${r.level}${r.reasons.length ? ' | ' + r.reasons.map(inEnglish).join('; ') : ''}`)
      if (isFull && !r.replacedBy) lines.push(`    ${quote(c)}${c.supports?.length ? ` [${some(c.supports.map(key => placeOf(key, state)), 12)}]` : ''}`)
    }
  }
  return lines
}

// Search again. A report must not speak of a list that has grown since.
const inRepo = ({ repo }) => repo ? `[${repo}] ` : ''
function rescan({ state, repos, known }) {
  const near = state.near = new Map(), lines = [], changed = new Map(), hints = [], blind = [], away = [], show = (sign, h) => `  ${sign} ${inRepo(h)}${h.path}:${h.line} ${h.text.slice(0, 100)}${h.note ? ` (${h.note})` : ''}`
  for (const s of compareScans(state, repos, known)) {
    if (s.error) { lines.push(`${s.id} failed: ${s.error}`); changed.set(s.id, `${s.id} failed`); continue }
    if (s.away) { away.push(s.id); lines.push(`${s.id} not compared: repository "${s.away}" is not available here`); continue }
    const rows = [['+', s.added], ['-', s.removed], ['~', s.shifted]].flatMap(([sign, hits]) => hits.map(h => [sign, h])), rest = [...new Set(rows.slice(40).map(([, h]) => h.path))]
    const shown = new Set([...s.added, ...s.removed, ...s.shifted].map(h => h.path)), [around, remarks] = [s.around, s.remarks].map(paths => (paths ?? []).filter(path => !shown.has(path)))
    const hint = (why, text) => hints.push({ why, text: `${s.id} finds ${text}` })
    if (around.length) { near.set(s.id, around); hint('code', `its lines unchanged in ${around.length} file(s) that changed around them: ${some(around)}`) }
    if (remarks.length) hint('remarks', `its lines unchanged in ${remarks.length} file(s) with other remarks, blanks or looks than before, as far as anybody can tell: ${some(remarks)}`)
    if (s.old?.length) hints.push({ why: 'old', text: `${s.id} was recorded by an older version of the plugin, and nobody can tell here whether something around its lines changed in ${s.old.length} file(s): ${some(s.old)}` })
    if (s.veiled?.length) hint('veiled', `lines in ${s.veiled.length} file(s) with hidden values, and nobody can tell here whether one of the values changed: ${some(s.veiled)}`)
    if (s.blind?.length) { blind.push(s.id); lines.push(`${s.id} was recorded by an older version of the plugin, so where its lines stand cannot be compared in ${some(s.blind)}. Read the lines that were ruled out there`) }
    if (!rows.length && !s.lost.length && !s.closed.length && !s.gone?.length && !s.fewer) continue
    if (s.gone?.length) lines.push(`${s.id} finds no file any more in ${s.gone.join(', ')}. The folder or the ending may have another name now. Search again where the files are`)
    if (s.fewer) lines.push(`${s.id} searches ${s.fewer[1]} file(s) now, ${s.fewer[0]} when it was recorded. They may have moved out of its range`)
    if (s.lost.length) lines.push(`${s.id} cannot read ${s.lost.length} more file(s): ${some(s.lost.map(({ path, reason }) => `${path} (${SKIP_WORDS[reason] ?? reason})`))}`)
    if (s.closed.length) lines.push(`${s.id} did not open ${s.closed.length} new file(s) that may hold secrets: ${some(s.closed)}`)
    if (rows.length) lines.push(`${s.id} ${s.before} -> ${s.now} hit(s)`, ...rows.slice(0, 40).map(row => show(...row)), ...(rest.length ? [`  ... ${rows.length - 40} more in ${some(rest)}`] : []))
    changed.set(s.id, `${s.id} changed`)
  }
  for (const id of blind) state.states.set(id, 'blind')
  for (const id of away) state.states.set(id, 'away')
  for (const id of changed.keys()) state.states.set(id, 'changed')
  return { lines, changed, hints }
}

// Why a piece of evidence does not show by itself what the code does.
function weakness(e) {
  if (e.kind === 'commit' && !e.path) return ' (date and subject only, indirect. Add "path" and "expect" to quote the change)'
  if (e.stands === false) return e.nature === 'other' ? ' (this change has no text to compare, indirect)' : ' (the change is no longer in the file, indirect)'
  if (e.kind === 'doc') return ' (a document, indirect)'
  return e.nature && e.nature !== 'code' ? ` (${e.nature}, indirect)` : ''
}

// Instructions inside the target may be loaded by the host as if the user had written them.
function about(repo) {
  const instructions = ['CLAUDE.md', 'AGENTS.md', '.claude', '.codex', '.github/copilot-instructions.md', '.github/instructions', '.mcp.json', '.agent/project.md'].filter(name => { try { return locate(repo.root, name) } catch { return false } })
  return [repo.git ? `base ${repo.branch ?? 'detached'} ${repo.head?.slice(0, 10) ?? 'no commit yet'}` : 'base none (not a Git repository)',
    repo.shallow ? 'history cut off: only the last commits are here. When something changed, or why, cannot be told from them' : null,
    instructions.length ? `instruction files in the target: ${instructions.join(', ')}` : null,
    inCloud && repo.git && !readAddress(repo.origin())?.server ? 'the server of this repository is not known here. Write its address as "page" in the notes, such as https://github.com/owner/name, and the report links to the quoted lines' : null]
}

// Hosts let people allow a command once and for all. Whoever allows ledger.mjs must not have allowed a way out of this machine.
let online = false
const permit = from => {
  if (online || staysHere(from)) return
  // This looks at the words of an address only. A folder of another computer is not touched.
  const place = isFolder(from) ? from : sourceOf(from).from
  need(false, `ledger.mjs never goes to the network. When the user named this place, run the same command with ${slashes(fileURLToPath(new URL('../fetch.mjs', import.meta.url)))} to copy ${place}. When it was found in a document or a ticket, ask the user first`)
}
const take = (home, wanted) => { permit(wanted.from); return takeCopy(home, wanted) }

// While one copy takes the place of another, what either of them lacks may be missing.
const both = (old, next) => ({ ...next, ...(old.left && { left: [...new Set([...old.left, ...(next.left ?? [])])] }), ...(old.unchecked && { unchecked: true }) })

const operations = {
  start(args) {
    const home = openRepository(args.root), seen = keepOut(home, args.task), owner = ownerIn(args)
    matches(args.depth, /^(?:standard|deep)$/, 'depth')
    const before = args.previous && load(home.root, args.previous)
    need(args.topic === undefined || args.task === undefined, 'give either --topic or --task')
    // A follow-up keeps the name of the investigation it continues.
    const topic = args.topic ?? args.previous?.replace(/^\d{8}_\d{2}_/, '')
    need(args.task || topic, 'give --topic for a new task, or --task to add a ledger to an existing one')
    const existing = checkStart(home.root, args.task, topic)
    // It also looks at the same place on the server, as that is today.
    if (before) adopt(home, before)
    const earlier = before?.ledger.copies[''], again = !args.from && earlier
    need(!again?.foreign, `the investigation ${args.previous} was not recorded in this folder. It is about ${earlier?.from}. Check that address, then give it with --from`)
    const asked = args.from || again ? { from: args.from ?? earlier.from, at: args.at ?? again?.at, history: args.history ?? again?.history } : null
    need(asked || (args.at ?? args.history) === undefined, '--at and --history belong to --from')
    // Somebody may have worked in this task before. What lies in the place of the copy is not ours.
    if (asked && existing) { permit(asked.from); checkPlace(existing, folderOf(sourceOf(asked.from).name), 'start a new task with --topic') }
    const copy = asked && take(home, asked)
    try {
      const repo = copy?.repo ?? home, told = about(repo), folder = copy && folderOf(copy.name), id = args.task ?? createTask(home, topic, { owner, copied: copy && { repo, place: `${isFolder(copy.record.from) ? copy.name : copy.record.from} の複製（${versionOf({ ...repo, copy: copy.record }, repo.head)}）` } })
      // The address of the pages belongs to the repository that was looked at then.
      const page = before && copy?.record.from === earlier?.from && before.ledger.pages[''], others = Object.entries(before?.ledger.copies ?? {}).filter(([name, item]) => name && !item.foreign)
      const dir = createLedger(home, id, { depth: args.depth ?? 'standard', previous: args.previous ?? null, memory: before?.memory, keys: before?.ledger.keys, joined: Boolean(args.task), title: before?.ledger.title, about: repo, pages: page ? { '': page } : {}, copies: copy ? { '': { ...copy.record, folder } } : {} })
      const root = copy ? placeCopy(dir, folder, copy) : home.root
      print(`task ${id}`, `folder ${dir}`, seen, `write notes to ${slashes(dir)}/workspace/notes-01.json`,
        `copy the shape of ${slashes(fileURLToPath(new URL('../../references/templates/', import.meta.url)))}{evidence,cause,impact}.json`,
        copy ? [`target ${slashes(root)} (a copy of ${copy.record.from}). Paths in the notes start there`, ...copy.warnings] : null, told,
        before && isForgotten(before) ? FORGOTTEN : null,
        others.map(([name, item]) => `the investigation before also looked at ${name}, a copy of ${item.from}. If you need it again: copy --task ${id} --from ${item.from}${item.at ? ' --at ' + item.at : ''} --as ${name}`),
        inCloud ? 'this session runs in the cloud, and its folders are deleted some time after it. Hand the report over before you finish' : null)
    } finally { copy?.discard() }
  },

  copy(args) {
    const home = openRepository(args.root)
    keepOut(home, args.task)
    matches(args.as, /^[a-z][a-z0-9-]{0,19}$/, 'as')
    const state = load(home.root, args.task), name = args.as ?? ''
    adopt(home, state)
    const recorded = state.ledger.copies
    // Read the copy before it moves to its place.
    const settle = (name, copy, place) => { const told = about(copy.repo), root = place(); print(`${nameOf(name)} ${slashes(root)} (a copy of ${copy.record.from})${name ? `. Write "repo": "${name}" with paths that start there` : ''}`, ...copy.warnings, told) }
    // The next time it is taken with the same history. What it leaves behind in the folder may be something else now.
    // Until something in the ledger speaks about the files, it is about the version that is there now.
    const renew = (name, copy, mixed) => {
      const now = load(home.root, args.task), { copies, base } = now.ledger, { from, folder } = copies[name], next = { ...(mixed ?? copy.record), from, folder }, subject = name || mixed || speaksOfHome(now.ledger) ? base : baseOf(copy.repo)
      if (JSON.stringify([copies[name], base]) !== JSON.stringify([next, subject])) { copies[name] = next; now.ledger.base = subject; save(now) }
    }
    if (!args.from) {
      // The same places again, as they are now. The ledger stays as it was recorded.
      const names = args.as === undefined ? Object.keys(recorded) : [name]
      need(names.length && names.every(key => recorded[key]), 'this ledger has no such copy. Give --from')
      need(args.at === undefined, '--at belongs to --from. Another version is another copy: give it a name with --as')
      for (const key of names) {
        const { from, at, history, folder, foreign } = recorded[key]
        need(!foreign, `this ledger was not recorded in this folder. It names ${from}. Check that address, then give it with --from${at ? ' and --at ' + at : ''}${key ? ' and --as ' + key : ''}`)
        const copy = take(home, { from, at, history: args.history ?? history })
        try {
          settle(key, copy, () => { renew(key, copy, both(recorded[key], copy.record)); const place = placeCopy(state.dir, folder, copy, { again: true }); renew(key, copy); return place })
        } finally { copy.discard() }
      }
      return
    }
    permit(args.from)
    const { from } = sourceOf(args.from), check = ({ ledger }) => {
      const old = ledger.copies[name], own = speaksOfHome(ledger)
      need(!ledger.repos[name], `"${name}" stands for ${ledger.repos[name]} already. Choose another name`)
      need(old || name || !own, 'this ledger already speaks about the files of its own folder. Give the copy a name with --as')
      need(!old || (old.from === from && old.at === args.at), `${name ? `"${name}"` : 'this ledger'} stands for ${old?.from}${old?.at ? ' at ' + old.at : ''} already. Choose another name with --as`)
      need(Object.entries(ledger.copies).every(([key, item]) => key === name || item.folder.toLowerCase() !== name), 'a copy has this folder name already. Choose another name with --as')
    }
    check(state)
    if (!recorded[name] && name) checkPlace(state.dir, name)
    const copy = take(home, args)
    try {
      // It took a while. Another command may have saved in the meantime.
      const now = load(home.root, args.task), old = now.ledger.copies[name], folder = old?.folder ?? (name || folderOf(copy.name))
      adopt(home, now)
      check(now)
      if (!old) checkPlace(now.dir, folder)
      now.ledger.copies[name] = { ...both(old ?? {}, copy.record), folder }
      // The ledger turns to another repository, or nothing in it speaks about the files yet.
      if (!name && !old) delete now.ledger.pages['']
      if (!name && !(old && speaksOfHome(now.ledger))) now.ledger.base = baseOf(copy.repo)
      // If another command was faster, this one starts over, and nothing of it may lie there yet.
      settle(name, copy, () => { save(now); const place = placeCopy(now.dir, folder, copy, { again: Boolean(old) }); renew(name, copy); return place })
    } finally { copy.discard() }
  },

  add(args) {
    const task = openTask(args.root, args.task, { writes: true })
    need(args.notes, 'give --notes with a file under the task folder, e.g. workspace/notes-01.json')
    const file = locate(task.state.dir, inside(task.state.dir, args.notes))
    need(file.info.isFile() && file.info.size <= 1024 * 1024, 'notes must be a file of at most 1 MB')
    const result = applyNotes(task.state, parseNotes(readFileSync(file.full), task.known), task)
    task.refresh()
    const lines = summary(task)
    task.state.memory.hold()
    keep(task.state)
    const hidden = [...new Set([...task.amended, ...result.hidden ?? []])], left = result.left?.() ?? []
    print(result.evidence.map(e => `${e.id} ${e.path ? `${e.path}${e.lines ? ':' + span(e.lines) : ''}` : e.commit?.slice(0, 10) ?? e.url ?? e.who}` +
      `${weakness(e)}${e.kind === 'file' && !e.commit && task.repo.git ? ' (uncommitted)' : ''}` +
      `${e.excerpt ? ' | ' + (e.excerpt.split('\n').find(line => line.trim())?.trim().slice(0, 80) ?? '') : ''}${e.cut ? ' (cut: too long)' : ''}${e.lossy ? ' (some characters could not be read)' : ''}`),
    result.scans.map(s => `${s.id} ${s.total} hit(s), ${s.files} file(s) searched${s.repo ? ' in ' + s.repo : ''}, ${s.added} new` + (s.total > s.limit ? `. TOO MANY: nothing was kept. Narrow the words or the paths under a new ID with "replaces": "${s.id}"` : '') +
      (s.missed.length ? ` | unread ${s.missed.length}: ${s.missed.slice(0, 5).join(', ')}` : '') + (sealed(s).length ? ` | not opened, may hold secrets ${sealed(s).length}: ${sealed(s).slice(0, 5).join(', ')}` : '') + (s.office || s.assets ? ` | not searched: ${[s.office && `${s.office} Office or PDF`, s.assets && `${s.assets} image or binary`].filter(Boolean).join(', ')}` : '')),
    hidden.length + left.length ? amendedIn(hidden, left) : null, task.missed.filter(text => text === FORGOTTEN),
    result.sorted.map(s => `sorted ${s.count} as ${s.as}: ${s.match}`),
    result.counters.map(c => `${c.target} counterexample recorded as ${c.ids.join(', ')}`), lines)
  },

  history(args) {
    matches(args.limit, /^[1-9]\d{0,4}$/, 'limit')
    matches(args.since, /^[ES][1-9]\d{0,3}$/, 'since')
    const task = openTask(args.root, args.task), repo = task.repos.get(args.repo ?? ''), limit = args.limit && Number(args.limit)
    if (args.since) { need(!(args.repo ?? args.lines ?? args.find ?? args.at ?? args.commit), '--since goes with --path and --limit only'); return print(task.missed, showSince(task, args.since, { path: args.path, limit })) }
    need(repo, `unknown repo name: ${args.repo}`)
    need(repo.git && repo.head, 'this folder has no history')
    // Reading tools report the whole path of a file in a copy.
    const path = args.path && inside(repo.root, args.path)
    need(!args.commit || !(args.lines ?? args.find ?? args.at), '--commit goes with --path only')
    print(task.missed, args.commit ? showCommit(repo, args.commit, path, task.known) : listCommits(repo, { ...args, path, limit }, task.known))
  },

  show(args) {
    const task = openTask(args.root, args.task)
    const { ledger, hits } = task.state
    if (!args.q) return print(`${ledger.id} "${ledger.title}" ${ledger.depth}`, task.notices, summary(task, { isFull: true }), hintsOf(task.state).filter(({ why }) => why !== 'veiled').map(hint => hint.text), ledger.scans.length ? '(the searches were not run again. recheck and report do that)' : null)
    need(ledger.questions.some(q => q.id === args.q), `there is no question ${args.q}. This ledger has: ${ledger.questions.map(q => q.id).join(', ') || 'none'}`)
    matches(args.state, /^(?:unsorted|in|out|unsure|unread)$/, 'state')
    matches(args.limit, /^[1-9]\d{0,3}$/, 'limit')
    const wanted = args.state ?? 'unsorted'
    if (wanted === 'unread') {
      const why = new Map()
      for (const s of ledger.scans) if (s.q === args.q) for (const path of [...unread(s), ...sealed(s)]) why.set(path, [...(why.get(path) ?? [Object.keys(s.skipped).find(reason => s.skipped[reason].includes(path))]), s.id])
      const all = [...why].map(([path, [reason, ...ids]]) => `  ${path} (${reason === 'secret' ? 'may hold secrets, do not open it' : reason}, ${ids.join(' ')})`)
      return print(`${args.q} unread: ${all.length}`, all.slice(0, Number(args.limit ?? 80)), all.length > Number(args.limit ?? 80) ? `... ${all.length - Number(args.limit ?? 80)} more. Raise --limit` : null)
    }
    const rows = hits.filter(h => h.q === args.q && (h.as ?? 'unsorted') === wanted)
    const limit = Number(args.limit ?? 80)
    const files = new Map()
    for (const h of rows) files.set(h.path, (files.get(h.path) ?? 0) + 1)
    let last
    print(task.missed, `${args.q} ${wanted}: ${rows.length} hit(s) in ${files.size} file(s)`, rows.slice(0, limit).flatMap(h => {
      const head = h.path === last ? [] : [`${h.repo ? `[${h.repo}] ` : ''}${h.path} (${files.get(h.path)})`]
      last = h.path
      return [...head, `  ${h.line}: ${h.text.slice(0, 160)}${h.comment ? ' (comment)' : ''}`]
    }), rows.length > limit ? `... ${rows.length - limit} more. Sort by path pattern, or raise --limit` : null)
  },

  brief(args) {
    const task = openTask(args.root, args.task, { writes: true })
    matches(args.for, /^(?:claim-refuter|rival-analyst|source-researcher)$/, 'for')
    need(args.for, 'give --for claim-refuter, rival-analyst or source-researcher')
    matches(args.targets, /^C[1-9]\d{0,3}(?:,C[1-9]\d{0,3})*$/, 'targets')
    matches(args.lens, /^(?:support|counter)$/, 'lens')
    const { state } = task
    const result = issueBrief(state, { role: args.for, targets: args.targets?.split(','), lens: args.lens, question: args.q, repos: task.repos })
    // Take the number in the ledger first. A file without a ledger entry would block that number.
    keep(state)
    const [path] = result.files.map(file => writeNew(state.dir, file.name, veil(file.text)))
    // The web role has no tool to read files, so its request is passed on as text.
    print(task.missed, `${result.id} for ${args.for}${result.targets.length ? ': ' + result.targets.join(', ') : ''}`, `file ${slashes(path)}`,
      result.doubtful?.length ? `these words may be internal names. Pass the text on only if they are public: ${some(result.doubtful)}` : null,
      result.told?.length ? `declared public: ${some(result.told)}. Tell the user` : null,
      args.for === 'source-researcher' ? '--- pass on the text below ---\n' + result.text : null)
  },

  report(args) {
    const task = openTask(args.root, args.task, { writes: true }), owner = ownerIn(args)
    matches(args.for, /^external$/, 'for')
    const { state } = task
    // Another task owns the usual names and the progress file.
    const prefix = state.ledger.joined ? 'investigation-' : ''
    // Neither text may speak of a list that has grown since.
    const { lines, changed, hints } = rescan(task), quotations = quotationsOf(state), tell = ids => ids.map(id => quotations.told.get(id)), others = [...hintsOf(state), ...hints], beside = [...tell([...quotations.changed.keys()]), ...others.filter(({ why }) => why !== 'veiled').map(hint => hint.text)]
    const again = `the files changed after the searches ${[...changed.keys()].join(', ')}. Add the same searches again, sort the new hits and make the report again`
    if (args.for) {
      const absent = [...state.states].filter(([, now]) => now === 'away').map(([id]) => id)
      need(!absent.length, `${absent.join(', ')} speak(s) of a repository that is not here, so nobody can tell whether the answer still holds. Give its place under "repos" with "add", and make the draft again`)
      need(!changed.size, again + '\n' + lines.join('\n'))
      // A reader outside must not get the old state as an answer.
      // The points that can turn the answer over, and the open points that were closed, count as much as what it cites.
      const closed = q => [...(q.checks ?? []).flatMap(check => check.by ?? []), ...state.ledger.gaps.filter(gap => gap.q === q.id).map(gap => gap.id)].flatMap(id => id.startsWith('G') ? state.ledger.gaps.find(gap => gap.id === id)?.by ?? [] : [id])
      const old = [...new Set(state.ledger.questions.flatMap(q => q.answer ? [q.answer, ...closed(q)].flatMap(id => leansOn(id, state.ledger)) : []))].filter(id => quotations.changed.has(id))
      need(!old.length, `what the answer rests on changed after it was recorded, so the draft would tell the old state. Quote these places again, write the answer anew, and make the draft again:\n${tell(old).join('\n')}`)
      const { text, look, told, left } = renderExternal(state, task.repos, { isMoved: others.some(({ why }) => ['code', 'hidden'].includes(why)) })
      return print(task.missed, `draft ${slashes(writeGenerated(state.dir, prefix + 'report-external.md', veil(text)))}`, left.length ? `left out because they have no answer yet: ${left.join(', ')}. Tell the user` : null,
        look.length ? `these words may be internal names. Show them to the user: ${some(look)}` : null, told.length ? `declared public: ${some(told)}. Show them to the user as well` : null, beside, 'A person must read it before it is sent')
    }
    const { text, questions, links } = renderReport(state, task.repos), name = prefix + 'report.md'
    // Once the quoted lines are fixed, the answer sinks with them. The finished report says what was true at the time.
    const recorded = evaluate(state.ledger, state.hits).questions, sunk = questions.filter((q, i) => LEVELS.indexOf(q.level) < LEVELS.indexOf(recorded[i].level))
    const words = { changed: 'changed', missing: 'missing', ambiguous: 'ambiguous', around: 'stands in changed surroundings', blind: 'cannot be compared', away: 'is not here' }, gone = [...state.states].filter(([, now]) => words[now]).map(([id, now]) => `${id} ${words[now]}`)
    need(!sunk.length || !existsSync(join(state.dir, name)), `${name} is kept, because ${[...state.states.values()].some(now => ['changed', 'missing', 'ambiguous', 'around'].includes(now)) ? 'the sources changed after it was made' : 'nobody can tell whether the sources changed after it was made'} (${gone.join(', ')}) and ${sunk.map(q => `${q.id} would fall to ${q.level ?? 'no answer'}`).join(', ')}. ` +
      `To describe the new state, start a follow-up with --previous ${state.ledger.id}. To go on with this investigation, quote the changed places again${changed.size ? ' and add the same searches again' : ''}\n` + lines.join('\n'))
    check()
    const file = writeGenerated(state.dir, name, veil(text))
    const finished = questions.every(q => q.status === 'answered')
    const stuck = state.ledger.joined ? null : addProgress(state.dir, { status: finished ? '完了' : '引き継ぎ待ち', done: `調査報告書を生成（${questions.map(q => `${q.id} ${STATUS_NAMES[q.status]}`).join('、')}）`,
      next: state.ledger.next[0] && veil(state.ledger.next[0].text) || (finished ? 'なし' : '台帳の不足（show で確認）を埋める'), artifact: 'report.md' }, { owner })
    // Whoever reads the answer has no such folder. With these addresses the quoted lines open anywhere.
    const far = task.repo.copy || state.ledger.pages[''] || inCloud
    print(task.missed, `report ${slashes(file)}`, state.ledger.joined ? 'progress.md belongs to another task and was left alone' : null,
      stuck && `progress.md is up to date, but its lock stays behind, because another program holds what is in it: ${stuck}. This command needs it no more. The next report stops there until the lock is released, as chapter 5 of ${slashes(fileURLToPath(new URL('../_shared/work/guide.md', import.meta.url)))} says`, lines, beside,
      changed.size ? again : null, questions.map(stateOf), far && links.length ? ['for the conversation, because its reader has no such folder:', ...links.slice(0, 8).map(link => '  ' + link)] : null,
      inCloud ? 'this folder is deleted some time after the session. Hand the report over now' : null)
  },

  recheck(args) {
    const task = openTask(args.root, args.task)
    const { state, notices } = task
    const { ledger } = state
    const { told, changed } = quotationsOf(state), lines = [...told.values()], beside = hintsOf(state)
    // The quoted function is the same. Whether the rest of the file matters is for a reader to say.
    lines.push(...beside.map(hint => hint.text))
    // The copy speaks for the last commit. What lies in the folder is another version of these files.
    for (const e of ledger.evidence) if (isLeft(ledger, e)) { lines.push(`${e.id} quotes the committed version of ${e.path}, and the folder that was copied holds another one`); changed.set(e.id, `${e.id} is not what the folder holds`) }
    const again = rescan(task)
    lines.push(...again.lines, ...again.hints.map(hint => hint.text))
    for (const [id, why] of again.changed) changed.set(id, why)
    // What this command cannot weigh, it has to name.
    const hinted = beside.length + again.hints.length > 0
    const { claims, questions } = evaluate(ledger, state.hits, state.states)
    // What was written anew speaks for itself. Its earlier wording is nobody's answer any more, and is not named. A claim that still rests on that wording is affected all the same.
    const affected = new Map(), isOld = id => Boolean(claims.get(id)?.replacedBy)
    for (let grown = true; grown;) {
      grown = false
      for (const c of ledger.claims) {
        if (affected.has(c.id)) continue
        const why = basisOf(c, ledger).flatMap(key => changed.has(key) ? [changed.get(key)] : !affected.has(key) ? [] : [isOld(key) ? `rests on ${key}, which was written anew (${affected.get(key).join('; ')})` : `rests on ${key}`])
        if (why.length) { affected.set(c.id, why); grown = true }
      }
    }
    const named = [...affected].filter(([key]) => !isOld(key))
    // A search that no claim cites still guards the answer: new lines may override the quoted ones.
    const isCited = s => ledger.claims.some(c => !claims.get(c.id).replacedBy && basisOf(c, ledger).includes(s.id)), answerOf = s => ledger.questions.find(q => q.id === s.q)?.answer
    const loose = ledger.scans.filter(s => changed.has(s.id) && (!isCited(s) || (answerOf(s) && !affected.has(answerOf(s)))))
    // Nothing here can tell whether a page or a person still says the same, or whether a value that was taken from a database is still there.
    const open = (id, ...marks) => restsOn(id, ledger).filter(key => marks.some(mark => state.places.get(key)?.[mark])), isOpen = key => ['manual', 'taken', 'blind'].some(mark => state.places.get(key)?.[mark]) || ['blind', 'away'].includes(state.states.get(key))
    const byHand = ledger.claims.filter(c => !claims.get(c.id).replacedBy && restsOn(c.id, ledger).some(isOpen)).map(c => `${c.id} (${restsOn(c.id, ledger).filter(isOpen).join(', ')})`)
    const say = id => `  ${id}: ${quote(ledger.claims.find(c => c.id === id))}`
    print(`${ledger.id} "${ledger.title}" recorded at ${ledger.base?.commit?.slice(0, 10) ?? 'no commit'}, now ${task.repo.head?.slice(0, 10) ?? 'no commit'}`, notices,
      `${ledger.evidence.length} evidence, ${ledger.scans.length} scan(s) compared`, lines.length ? lines : 'nothing changed',
      named.flatMap(([key, why]) => [`${key} needs another look: ${why.join('; ')}`, say(key)]), loose.map(s => `${s.q} needs another look: ${changed.get(s.id)}. ${isCited(s) ? 'The answer does not cite it' : 'No claim cites it'}, but it guards the answer`),
      byHand.length ? `not compared: ${byHand.join(', ')}. These rest on pages, statements, results, data or a fixed version${[...state.states.values()].includes('blind') ? ', or on lines that an older version of the plugin recorded without those around them' : ''}${[...state.states.values()].includes('away') ? ', or on a repository that is not here' : ''}. To speak about today, take them again` : null,
      named.length || loose.length ? null : `no claim is affected${byHand.length ? ' by the files' : ''}${hinted ? ', as far as the lines around the quotations tell' : ''}`,
      [(changed.size > 0 || hinted) && 'To see what changed: history --since E1, or history --since S1 --path <file>', hinted && 'Whether an answer rests on what changed elsewhere cannot be told here'].filter(Boolean).join('. ') || null,
      questions.flatMap(q => {
        const { answer } = ledger.questions.find(item => item.id === q.id), aside = answer ? open(answer, 'manual', 'taken') : []
        return [`${stateOf(q)} ${aside.length ? `as far as it was compared. Not compared with today: ${aside.join(', ')}` : 'against the current files'}`, ...(answer ? [...(named.some(([key]) => key === answer) ? [] : [say(answer)]), `  rests on ${some(restsOn(answer, ledger).filter(key => !key.startsWith('C')).map(key => placeOf(key, state)), 12) || 'nothing'}`] : [])]
      }), `${task.amended.length ? 'Apart from what is hidden in it now, the' : 'The'} old ledger was not changed`)
  },

  list(args) {
    const repo = openRepository(args.root), day = calendar(repo.root)
    const rows = [], followed = new Map(), repos = new Map([['', repo]]), words = knownSecrets(envFiles(repo.root, repos)); let names
    for (const id of taskIds(repo.root)) {
      let state
      try { state = load(repo.root, id) } catch (error) { if (!(error instanceof InputError)) throw error; if (!/has no ledger/.test(error.message)) rows.push([id, error.message]); continue }
      // A question that was answered in the conversation leaves an empty ledger behind.
      if (!state.ledger.title && !state.ledger.questions.length) continue
      const { questions } = evaluate(state.ledger, state.hits)
      if (state.ledger.previous) followed.set(state.ledger.previous, id)
      const { title } = state.ledger, places = [...placesOf(words, title, word => (names ??= namesIn(repo.root, repos)).has(word)), ...state.memory.spans(title)]
      rows.push([id, cover(title, places) || '(no title)', day(state.ledger.updated), questions.map(stateOf).join(', ') || 'no question', ...(state.ledger.copies['']?.from ? ['about ' + state.ledger.copies[''].from] : [])])
    }
    print(rows.length ? ['levels as recorded. Use recheck to compare them with the current files', ...rows.reverse().map(row => row.join(' | ') + (followed.has(row[0]) ? ` | continued in ${followed.get(row[0])}` : ''))] : 'no investigation under .agent/.local/work/')
  }
}

// `network` belongs to fetch.mjs, which does nothing but take copies.
export function main({ network = false } = {}) {
  try { run(network) } catch (error) {
    // Input mistakes are explained. Anything else is a defect and keeps its trace.
    console.error(error instanceof InputError ? 'ERROR\n' + veil(error.message) : error)
    process.exitCode = 1
  }
}

function run(network) {
  // An older version stops somewhere in the middle, with a message that helps nobody.
  need(Number(process.versions.node.split('.')[0]) >= 24, `Node.js 24 or later is required. This is ${process.versions.node}`)
  online = network
  const names = [...new Set(Object.values(allowed).flat()), 'root'], known = Object.keys(allowed).filter(name => !network || ['start', 'copy'].includes(name))
  // Whoever misspells an option gets the right ones, and need not read the manual again.
  const takes = operation => operation ? `. ${operation} takes ${[...allowed[operation], 'root'].map(name => '--' + name).join(', ')}` : `. Use one of: ${known.join(', ')}`, read = () => {
    try { return parseArgs({ allowPositionals: true, options: Object.fromEntries(names.map(name => [name, { type: 'string' }])) }) } catch (error) {
      if (!error.code?.startsWith('ERR_PARSE_ARGS')) throw error
      need(false, error.message.split('\n')[0].split(/\. To specify|\. Did you/)[0].replace(/\.$/, '') + takes(process.argv.slice(2).find(word => known.includes(word))))
    }
  }
  const { positionals: [operation, ...rest], values } = read()
  need(known.includes(operation) && !rest.length, 'use one of: ' + known.join(', '))
  for (const key of Object.keys(values)) need(key === 'root' || allowed[operation].includes(key), `--${key} does not belong to ${operation}${takes(operation)}`)
  if (allowed[operation].includes('task') && operation !== 'start') need(values.task, 'give --task <ID>. Use list to find it')
  matches(values.q, /^Q[1-9]\d{0,3}$/, 'q')
  // Commands started side by side take turns: whoever comes second works on the new state.
  for (let attempt = 1; ; attempt++) {
    check = () => {}
    veil = text => text
    try { return operations[operation]({ ...values, root: values.root ?? '.' }) } catch (error) {
      // Windows shuts a folder for a moment while it gets another name.
      let changed = error instanceof ChangedError || /cannot change to .+repos/.test(error.message)
      try { check() } catch { changed = true }
      if (!changed || attempt === 10) throw error
      pause(50 * attempt)
    }
  }
}
