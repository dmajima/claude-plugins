// Investigation ledger. Writes only inside .agent/.local/work/<task>/ of the given root.
// Text and search words are read from a notes file, never from the command line.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { issueBrief } from './ledger/brief.mjs'
import { inside } from './ledger/capture.mjs'
import { parseNotes } from './ledger/fields.mjs'
import { InputError, locate, need } from './ledger/files.mjs'
import { openRepository } from './ledger/git.mjs'
import { basisOf, evaluate } from './ledger/level.mjs'
import { knownSecrets } from './ledger/mask.mjs'
import { applyNotes } from './ledger/notes.mjs'
import { compareScans, inspectAll } from './ledger/recheck.mjs'
import { renderExternal, renderReport } from './ledger/report.mjs'
import { addProgress, ChangedError, checkIgnored, createLedger, createTask, load, RULES, save, taskIds, writeGenerated, writeNew } from './ledger/store.mjs'
import { inEnglish, localDate, span, STATUS_NAMES } from './ledger/words.mjs'

const allowed = {
  start: ['topic', 'task', 'depth', 'previous'], add: ['task', 'notes'], show: ['task', 'q', 'state', 'limit'], brief: ['task', 'for', 'targets', 'lens', 'q'],
  report: ['task', 'for'], recheck: ['task'], list: []
}
const print = (...lines) => console.log(lines.flat().filter(line => line !== null && line !== undefined).join('\n'))
const matches = (value, pattern, name) => { need(value === undefined || pattern.test(value), 'invalid --' + name); return value }
const slashes = path => path.replaceAll('\\', '/')
const stateOf = q => `${q.id} ${q.status}${q.level ? ' ' + q.level : ''}`

function openTask(root, id, { writes = false } = {}) {
  const repo = openRepository(root)
  if (writes) checkIgnored(repo)
  const state = load(repo.root, id)
  const known = knownSecrets(repo.root)
  const repos = new Map([['', repo]])
  for (const [name, path] of Object.entries(state.ledger.repos)) {
    try { repos.set(name, openRepository(path)) } catch (error) { if (!(error instanceof InputError) && error.code !== 'ENOENT') throw error }
  }
  const refresh = () => {
    state.places = inspectAll(state, repos)
    state.states = new Map([...state.places].map(([key, place]) => [key, place.state]))
  }
  refresh()
  const notice = state.ledger.rules === RULES ? null : `recorded under level rules ${state.ledger.rules}. Levels are worked out again under rules ${RULES} and may differ from the old report`
  return { repo, state, known, repos, refresh, notice }
}

function summary({ state }) {
  const { claims, questions } = evaluate(state.ledger, state.hits, state.states)
  const lines = []
  for (const result of questions) {
    const q = state.ledger.questions.find(item => item.id === result.id)
    lines.push(`${q.id} [${q.type}] ${result.status}${result.level ? ' ' + result.level : ''}${result.todo.length ? ' | todo: ' + result.todo.map(inEnglish).join('; ') : ''}`)
    for (const c of state.ledger.claims.filter(item => item.q === q.id)) {
      const r = claims.get(c.id)
      lines.push(`  ${c.id} ${r.level}${r.replacedBy ? ` (replaced by ${r.replacedBy})` : ''}${r.reasons.length ? ' | ' + r.reasons.map(inEnglish).join('; ') : ''}`)
    }
  }
  return lines
}

// Search again. A report must not speak of a list that has grown since.
function rescan({ state, repos, known }) {
  const lines = [], changed = new Map()
  for (const s of compareScans(state, repos, known)) {
    if (s.error) { lines.push(`${s.id} failed: ${s.error}`); changed.set(s.id, `${s.id} failed`); continue }
    if (!s.added.length && !s.removed.length && !s.lost.length) continue
    if (s.lost.length) lines.push(`${s.id} can no longer read ${s.lost.length} file(s): ${s.lost.slice(0, 5).join(', ')}`)
    if (s.added.length || s.removed.length) lines.push(`${s.id} ${s.before} -> ${s.now} hit(s)`, ...s.added.slice(0, 20).map(h => `  + ${h.path}:${h.line} ${h.text.slice(0, 100)}`), ...s.removed.slice(0, 20).map(h => `  - ${h.path} ${h.text.slice(0, 100)}`))
    changed.set(s.id, `${s.id} changed`)
  }
  for (const id of changed.keys()) state.states.set(id, 'changed')
  return { lines, changed }
}

// Why a piece of evidence does not show by itself what the code does.
function weakness(e) {
  if (e.kind === 'commit' && !e.path) return ' (date and subject only, indirect. Add "path" and "expect" to quote the change)'
  if (e.stands === false) return ' (the change is no longer in the file, indirect)'
  return e.nature && e.nature !== 'code' ? ` (${e.nature}, indirect)` : ''
}

const operations = {
  start(args) {
    const repo = openRepository(args.root)
    checkIgnored(repo)
    matches(args.depth, /^(?:standard|deep)$/, 'depth')
    const title = args.previous && load(repo.root, args.previous).ledger.title
    need(args.topic === undefined || args.task === undefined, 'give either --topic or --task')
    // A follow-up keeps the name of the investigation it continues.
    const topic = args.topic ?? args.previous?.replace(/^\d{8}_\d{2}_/, '')
    need(args.task || topic, 'give --topic for a new task, or --task to add a ledger to an existing one')
    const id = args.task ?? createTask(repo, topic)
    const dir = createLedger(repo, id, { depth: args.depth ?? 'standard', previous: args.previous ?? null, joined: Boolean(args.task), title })
    // Instructions inside the target may be loaded by the host as if the user had written them.
    const instructions = ['CLAUDE.md', 'AGENTS.md', '.claude', '.codex', '.mcp.json', '.agent/project.md'].filter(name => { try { return locate(repo.root, name) } catch { return false } })
    print(`task ${id}`, `folder ${dir}`, `write notes to ${slashes(dir)}/workspace/notes-01.json`,
      `copy the shape of ${slashes(fileURLToPath(new URL('../templates/', import.meta.url)))}{evidence,cause,impact}.json`,
      repo.git ? `base ${repo.branch ?? 'detached'} ${repo.head?.slice(0, 10) ?? 'no commit yet'}` : 'base none (not a Git repository)',
      instructions.length ? `instruction files in the target: ${instructions.join(', ')}` : null)
  },

  add(args) {
    const task = openTask(args.root, args.task, { writes: true })
    need(args.notes, 'give --notes with a file under the task folder, e.g. workspace/notes-01.json')
    const file = locate(task.state.dir, inside(task.state.dir, args.notes))
    need(file.info.isFile() && file.info.size <= 1024 * 1024, 'notes must be a file of at most 1 MB')
    const result = applyNotes(task.state, parseNotes(readFileSync(file.full), task.known), task)
    task.refresh()
    const lines = summary(task)
    save(task.state)
    print(result.evidence.map(e => `${e.id} ${e.path ? `${e.path}${e.lines ? ':' + span(e.lines) : ''}` : e.commit?.slice(0, 10) ?? e.url ?? e.who}` +
      `${weakness(e)}${e.kind === 'file' && !e.commit && task.repo.git ? ' (uncommitted)' : ''}` +
      `${e.excerpt ? ' | ' + (e.excerpt.split('\n').find(line => line.trim())?.trim().slice(0, 80) ?? '') : ''}${e.cut ? ' (cut: too long)' : ''}${e.lossy ? ' (some characters could not be read)' : ''}`),
    result.scans.map(s => `${s.id} ${s.total} hit(s) in ${s.files} file(s), ${s.added} new` + (s.total > s.limit ? '. TOO MANY: nothing was kept. Narrow the words or the paths under a new ID' : '') +
      (s.missed.length ? ` | unread ${s.missed.length}: ${s.missed.slice(0, 5).join(', ')}` : '') + (s.office || s.assets ? ` | not searched: ${[s.office && `${s.office} Office or PDF`, s.assets && `${s.assets} image or binary`].filter(Boolean).join(', ')}` : '')),
    result.sorted.map(s => `sorted ${s.count} as ${s.as}: ${s.match}`),
    result.counters.map(c => `${c.target} counterexample recorded as ${c.ids.join(', ')}`), lines)
  },

  show(args) {
    const task = openTask(args.root, args.task)
    const { ledger, hits } = task.state
    if (!args.q) return print(`${ledger.id} "${ledger.title}" ${ledger.depth}`, task.notice, summary(task))
    matches(args.state, /^(?:unsorted|in|out|unsure)$/, 'state')
    matches(args.limit, /^[1-9]\d{0,3}$/, 'limit')
    const wanted = args.state ?? 'unsorted'
    const rows = hits.filter(h => h.q === args.q && (h.as ?? 'unsorted') === wanted)
    const limit = Number(args.limit ?? 80)
    const files = new Map()
    for (const h of rows) files.set(h.path, (files.get(h.path) ?? 0) + 1)
    let last
    print(`${args.q} ${wanted}: ${rows.length} hit(s) in ${files.size} file(s)`, rows.slice(0, limit).flatMap(h => {
      const head = h.path === last ? [] : [`${h.repo ? `[${h.repo}] ` : ''}${h.path} (${files.get(h.path)})`]
      last = h.path
      return [...head, `  ${h.line}: ${h.text.slice(0, 160)}`]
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
    save(state)
    const [path] = result.files.map(file => writeNew(state.dir, file.name, file.text))
    // The web role has no tool to read files, so its request is passed on as text.
    print(`${result.id} for ${args.for}${result.targets.length ? ': ' + result.targets.join(', ') : ''}`, `file ${slashes(path)}`,
      result.doubtful?.length ? `these words may be internal names. Pass the text on only if they are public: ${result.doubtful.slice(0, 20).join(', ')}` : null,
      args.for === 'source-researcher' ? '--- pass on the text below ---\n' + result.text : null)
  },

  report(args) {
    const task = openTask(args.root, args.task, { writes: true })
    matches(args.for, /^external$/, 'for')
    const { state, repo } = task
    // Another task owns the usual names and the progress file.
    const prefix = state.ledger.joined ? 'investigation-' : ''
    // Neither text may speak of a list that has grown since.
    const { lines, changed } = rescan(task)
    const again = `the files changed after the searches ${[...changed.keys()].join(', ')}. Add the same searches again, sort the new hits and make the report again`
    if (args.for) {
      need(!changed.size, again + '\n' + lines.join('\n'))
      const { text, look, left } = renderExternal(state, task.repos)
      return print(`draft ${slashes(writeGenerated(state.dir, prefix + 'report-external.md', text))}`, left.length ? `left out because they have no answer yet: ${left.join(', ')}. Tell the user` : null,
        look.length ? `these words may be internal names. Show them to the user: ${look.slice(0, 20).join(', ')}` : null, 'A person must read it before it is sent')
    }
    const { text, questions } = renderReport(state, repo)
    const file = writeGenerated(state.dir, prefix + 'report.md', text)
    const finished = questions.every(q => q.status === 'answered')
    if (!state.ledger.joined) addProgress(state.dir, { status: finished ? '完了' : '引き継ぎ待ち', done: `調査報告書を生成（${questions.map(q => `${q.id} ${STATUS_NAMES[q.status]}`).join('、')}）`,
      next: state.ledger.next[0]?.text ?? (finished ? 'なし' : '台帳の不足（show で確認）を埋める'), artifact: 'report.md' })
    print(`report ${slashes(file)}`, state.ledger.joined ? 'progress.md belongs to another task and was left alone' : null, lines,
      changed.size ? again : null, questions.map(stateOf))
  },

  recheck(args) {
    const task = openTask(args.root, args.task)
    const { state, notice } = task
    const { ledger } = state
    const changed = new Map(), lines = []
    for (const e of ledger.evidence) {
      const now = state.places.get(e.id)
      if (now.state === 'same' && !now.manual && !now.note) continue
      const place = e.path ? `${e.path}${e.lines ? ':' + span(e.lines) : ''}` : e.url ?? e.who ?? e.commit.slice(0, 10)
      if (now.manual) { lines.push(`${e.id} by hand: ${place}${e.accessed ? ` (read on ${e.accessed})` : ''}`); continue }
      lines.push(`${e.id} ${now.state}: ${place}${now.state === 'moved' ? ` -> ${now.path ?? e.path}:${span(now.lines)}` : ''}${now.note ? ` (${now.note})` : ''}`)
      if (['changed', 'missing', 'ambiguous'].includes(now.state)) changed.set(e.id, `${e.id} ${now.state}`)
    }
    const again = rescan(task)
    lines.push(...again.lines)
    for (const [id, why] of again.changed) changed.set(id, why)
    const affected = new Map()
    for (let grown = true; grown;) {
      grown = false
      for (const c of ledger.claims) {
        if (affected.has(c.id)) continue
        const why = basisOf(c, ledger).flatMap(key => changed.has(key) ? [changed.get(key)] : affected.has(key) ? [`rests on ${key}`] : [])
        if (why.length) { affected.set(c.id, why); grown = true }
      }
    }
    // A search that no claim cites still guards the answer: new lines may override the quoted ones.
    const loose = ledger.scans.filter(s => changed.has(s.id) && !ledger.claims.some(c => basisOf(c, ledger).includes(s.id)))
    const { questions } = evaluate(ledger, state.hits, state.states)
    print(`${ledger.id} "${ledger.title}" recorded at ${ledger.base?.commit?.slice(0, 10) ?? 'no commit'}, now ${task.repo.head?.slice(0, 10) ?? 'no commit'}`, notice,
      `${ledger.evidence.length} evidence, ${ledger.scans.length} scan(s) compared`, lines.length ? lines : 'nothing changed',
      [...affected].map(([key, why]) => `${key} needs another look: ${why.join('; ')}`), loose.map(s => `${s.q} needs another look: ${changed.get(s.id)}. Open the added and removed lines`),
      affected.size || loose.length ? null : 'no claim is affected', questions.map(q => `${stateOf(q)} against the current files`), 'The old ledger was not changed')
  },

  list(args) {
    const repo = openRepository(args.root)
    const rows = [], followed = new Map()
    for (const id of taskIds(repo.root)) {
      let state
      try { state = load(repo.root, id) } catch (error) { if (!(error instanceof InputError)) throw error; if (!/has no ledger/.test(error.message)) rows.push([id, error.message]); continue }
      // A question that was answered in the conversation leaves an empty ledger behind.
      if (!state.ledger.title && !state.ledger.questions.length) continue
      const { questions } = evaluate(state.ledger, state.hits)
      if (state.ledger.previous) followed.set(state.ledger.previous, id)
      rows.push([id, state.ledger.title || '(no title)', localDate(state.ledger.updated), questions.map(stateOf).join(', ') || 'no question'])
    }
    print(rows.length ? ['levels as recorded. Use recheck to compare them with the current files', ...rows.reverse().map(row => row.join(' | ') + (followed.has(row[0]) ? ` | continued in ${followed.get(row[0])}` : ''))] : 'no investigation under .agent/.local/work/')
  }
}

function main() {
  // An older version stops somewhere in the middle, with a message that helps nobody.
  need(Number(process.versions.node.split('.')[0]) >= 22, `Node.js 22 or later is required. This is ${process.versions.node}`)
  const names = [...new Set(Object.values(allowed).flat()), 'root']
  const { positionals: [operation, ...rest], values } = parseArgs({ allowPositionals: true, options: Object.fromEntries(names.map(name => [name, { type: 'string' }])) })
  need(Object.hasOwn(allowed, operation ?? '') && !rest.length, 'use one of: ' + Object.keys(allowed).join(', '))
  for (const key of Object.keys(values)) need(key === 'root' || allowed[operation].includes(key), `--${key} does not belong to ${operation}`)
  if (allowed[operation].includes('task') && operation !== 'start') need(values.task, 'give --task <ID>. Use list to find it')
  matches(values.q, /^Q[1-9]\d{0,3}$/, 'q')
  // Commands started side by side take turns: whoever comes second works on the new state.
  for (let attempt = 1; ; attempt++) {
    try { return operations[operation]({ ...values, root: values.root ?? '.' }) } catch (error) { if (!(error instanceof ChangedError) || attempt === 10) throw error }
  }
}

try { main() } catch (error) {
  // Input mistakes are explained. Anything else is a defect and keeps its trace.
  console.error(error instanceof InputError || error.code?.startsWith?.('ERR_PARSE_ARGS') ? 'ERROR\n' + error.message : error)
  process.exitCode = 1
}
