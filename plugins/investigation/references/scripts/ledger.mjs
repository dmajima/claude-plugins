// Investigation ledger. Writes only inside .agent/.local/work/<task>/ of the given root.
// Text and search words are read from a notes file, never from the command line.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { issueBrief } from './ledger/brief.mjs'
import { InputError, locate, need } from './ledger/files.mjs'
import { openRepository } from './ledger/git.mjs'
import { evaluate } from './ledger/level.mjs'
import { knownSecrets } from './ledger/mask.mjs'
import { applyNotes, inside, parseNotes } from './ledger/notes.mjs'
import { compareScans, inspectAll } from './ledger/recheck.mjs'
import { renderExternal, renderReport } from './ledger/report.mjs'
import { addProgress, checkIgnored, createLedger, createTask, load, save, taskIds, writeGenerated } from './ledger/store.mjs'
import { inEnglish, localDate, span, STATUS_NAMES } from './ledger/words.mjs'

const allowed = {
  start: ['topic', 'task', 'depth', 'previous'], add: ['task', 'notes'], show: ['task', 'q', 'state', 'limit'], brief: ['task', 'for', 'targets', 'lens', 'q'],
  report: ['task', 'for'], recheck: ['task'], list: []
}
const print = (...lines) => console.log(lines.flat().filter(line => line !== null && line !== undefined).join('\n'))
const matches = (value, pattern, name) => { need(value === undefined || pattern.test(value), 'invalid --' + name); return value }

function openTask(root, id) {
  const repo = openRepository(root)
  checkIgnored(repo)
  const state = load(repo.root, id)
  const known = knownSecrets(repo.root)
  const repos = new Map([['', repo]])
  for (const [name, path] of Object.entries(state.ledger.repos)) {
    try { repos.set(name, openRepository(path)) } catch (error) { if (!(error instanceof InputError) && error.code !== 'ENOENT') throw error }
  }
  const refresh = () => {
    state.places = inspectAll(state, repos, known)
    state.states = new Map([...state.places].map(([key, place]) => [key, place.state]))
  }
  refresh()
  return { repo, state, known, repos, refresh }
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

const operations = {
  start(args) {
    const repo = openRepository(args.root)
    checkIgnored(repo)
    matches(args.depth, /^(?:standard|deep)$/, 'depth')
    if (args.previous) load(repo.root, args.previous)
    need((args.topic === undefined) !== (args.task === undefined), 'give --topic for a new task, or --task to add a ledger to an existing one')
    const id = args.task ?? createTask(repo, args.topic)
    const dir = createLedger(repo, id, { depth: args.depth ?? 'standard', previous: args.previous ?? null })
    // Instructions inside the target may be loaded by the host as if the user had written them.
    const instructions = ['CLAUDE.md', 'AGENTS.md', '.claude', '.codex', '.mcp.json', '.agent/project.md'].filter(name => { try { return locate(repo.root, name) } catch { return false } })
    print(`task ${id}`, `folder ${dir}`, `write notes to ${dir.replaceAll('\\', '/')}/workspace/notes-01.json`,
      `copy the shape of ${fileURLToPath(new URL('../templates/', import.meta.url)).replaceAll('\\', '/')}{evidence,cause,impact}.json`,
      repo.git ? `base ${repo.branch ?? 'detached'} ${repo.head?.slice(0, 10) ?? 'no commit yet'}` : 'base none (not a Git repository)',
      instructions.length ? `instruction files in the target: ${instructions.join(', ')}` : null)
  },

  add(args) {
    const task = openTask(args.root, args.task)
    need(args.notes, 'give --notes with a file under the task folder, e.g. workspace/notes-01.json')
    const file = locate(task.state.dir, inside(task.state.dir, args.notes))
    need(file.info.isFile() && file.info.size <= 1024 * 1024, 'notes must be a file of at most 1 MB')
    const result = applyNotes(task.state, parseNotes(readFileSync(file.full), task.known), task)
    task.refresh()
    const lines = summary(task)
    save(task.state)
    print(result.evidence.map(e => `${e.id} ${e.path ? `${e.path}${e.lines ? ':' + span(e.lines) : ''}` : e.commit?.slice(0, 10) ?? e.url ?? e.who}` +
      `${e.nature && e.nature !== 'code' ? ` (${e.nature}, indirect)` : ''}${e.kind === 'file' && !e.commit && task.repo.git ? ' (uncommitted)' : ''}` +
      `${e.excerpt ? ' | ' + (e.excerpt.split('\n').find(line => line.trim())?.trim().slice(0, 80) ?? '') : ''}`),
    result.scans.map(s => `${s.id} ${s.total} hit(s) in ${s.files} file(s), ${s.added} new` + (s.total > s.limit ? '. TOO MANY: nothing was kept. Narrow the words or the paths under a new ID' : '') +
      (s.missed.length ? ` | unread ${s.missed.length}: ${s.missed.slice(0, 5).join(', ')}` : '')),
    result.sorted.map(s => `sorted ${s.count} as ${s.as}: ${s.match}`),
    result.counters.map(c => `${c.target} counterexample recorded as ${c.ids.join(', ')}`), lines)
  },

  show(args) {
    const task = openTask(args.root, args.task)
    const { ledger, hits } = task.state
    if (!args.q) return print(`${ledger.id} "${ledger.title}" ${ledger.depth}`, summary(task))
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
    const task = openTask(args.root, args.task)
    matches(args.for, /^(?:claim-refuter|rival-analyst|source-researcher)$/, 'for')
    need(args.for, 'give --for claim-refuter, rival-analyst or source-researcher')
    matches(args.targets, /^C[1-9]\d{0,3}(?:,C[1-9]\d{0,3})*$/, 'targets')
    matches(args.lens, /^(?:support|counter)$/, 'lens')
    const { state } = task
    const result = issueBrief(state, { role: args.for, targets: args.targets?.split(','), lens: args.lens, question: args.q, repo: task.repo })
    save(state)
    // The web role has no tool to read files, so its request is passed on as text.
    print(`${result.id} for ${args.for}${result.targets.length ? ': ' + result.targets.join(', ') : ''}`, `file ${result.path.replaceAll('\\', '/')}`,
      args.for === 'source-researcher' ? '--- pass on the text below ---\n' + result.text : null)
  },

  report(args) {
    const task = openTask(args.root, args.task)
    matches(args.for, /^external$/, 'for')
    const { state, repo } = task
    if (args.for) {
      const { text } = renderExternal(state, repo)
      return print(`draft ${writeGenerated(state.dir, 'report-external.md', text).replaceAll('\\', '/')}`, 'A person must read it before it is sent')
    }
    const { text, questions } = renderReport(state, repo)
    const file = writeGenerated(state.dir, 'report.md', text)
    const finished = questions.every(q => q.status === 'answered')
    addProgress(state.dir, { status: finished ? '完了' : '引き継ぎ待ち', done: `調査報告書を生成（${questions.map(q => `${q.id} ${STATUS_NAMES[q.status]}`).join('、')}）`,
      next: state.ledger.next[0]?.text ?? (finished ? 'なし' : '台帳の不足（show で確認）を埋める'), artifact: 'report.md' })
    print(`report ${file.replaceAll('\\', '/')}`, questions.map(q => `${q.id} ${q.status}${q.level ? ' ' + q.level : ''}`))
  },

  recheck(args) {
    const task = openTask(args.root, args.task)
    const { state } = task
    const scans = compareScans(state, task.repos, task.known)
    const affected = new Map()
    const mark = (key, why) => { for (const c of state.ledger.claims) if ([...(c.supports ?? []), ...(c.against ?? [])].includes(key)) affected.set(c.id, [...(affected.get(c.id) ?? []), why]) }
    const lines = []
    for (const e of state.ledger.evidence) {
      const now = state.places.get(e.id)
      if (now.state === 'same' && !now.manual && !now.note) continue
      const place = e.path ? `${e.path}${e.lines ? ':' + span(e.lines) : ''}` : e.url ?? e.who ?? e.commit.slice(0, 10)
      if (now.manual) { lines.push(`${e.id} by hand: ${place}${e.accessed ? ` (read on ${e.accessed})` : ''}`); continue }
      lines.push(`${e.id} ${now.state}: ${place}${now.state === 'moved' ? ` -> ${now.path ?? e.path}:${span(now.lines)}` : ''}${now.note ? ` (${now.note})` : ''}`)
      if (['changed', 'missing', 'ambiguous'].includes(now.state)) mark(e.id, `${e.id} ${now.state}`)
    }
    for (const s of scans) {
      if (s.error) { lines.push(`${s.id} failed: ${s.error}`); mark(s.id, `${s.id} failed`); continue }
      if (!s.added.length && !s.removed.length) continue
      lines.push(`${s.id} ${s.before} -> ${s.now} hit(s)`, ...s.added.slice(0, 20).map(h => `  + ${h.path}:${h.line ?? '?'} ${h.text.slice(0, 100)}`), ...s.removed.slice(0, 20).map(h => `  - ${h.path} ${h.text.slice(0, 100)}`))
      mark(s.id, `${s.id} changed`)
    }
    const spread = new Map(affected)
    for (let grown = true; grown;) {
      grown = false
      for (const c of state.ledger.claims) for (const part of c.supports ?? []) if (spread.has(part) && !spread.has(c.id)) { spread.set(c.id, [`rests on ${part}`]); grown = true }
    }
    const { questions } = evaluate(state.ledger, state.hits, state.states)
    print(`${state.ledger.id} "${state.ledger.title}" recorded at ${state.ledger.base?.commit?.slice(0, 10) ?? 'no commit'}, now ${task.repo.head?.slice(0, 10) ?? 'no commit'}`,
      `${state.ledger.evidence.length} evidence, ${state.ledger.scans.length} scan(s) compared`, lines.length ? lines : 'nothing changed',
      spread.size ? [...spread].map(([key, why]) => `${key} needs another look: ${why.join('; ')}`) : 'no claim is affected',
      questions.map(q => `${q.id} ${q.status}${q.level ? ' ' + q.level : ''} against the current files`), 'The old ledger was not changed')
  },

  list(args) {
    const repo = openRepository(args.root)
    const rows = []
    for (const id of taskIds(repo.root)) {
      let state
      try { state = load(repo.root, id) } catch (error) { if (!(error instanceof InputError)) throw error; if (!/has no ledger/.test(error.message)) rows.push(`${id} | ${error.message}`); continue }
      const { questions } = evaluate(state.ledger, state.hits)
      rows.push(`${id} | ${state.ledger.title || '(no title)'} | ${localDate(state.ledger.updated)} | ${questions.map(q => `${q.id} ${q.status}${q.level ? ' ' + q.level : ''}`).join(', ') || 'no question'}`)
    }
    print(rows.length ? rows.reverse() : 'no investigation under .agent/.local/work/')
  }
}

function main() {
  const names = [...new Set(Object.values(allowed).flat()), 'root']
  const { positionals: [operation, ...rest], values } = parseArgs({ allowPositionals: true, options: Object.fromEntries(names.map(name => [name, { type: 'string' }])) })
  need(Object.hasOwn(allowed, operation ?? '') && !rest.length, 'use one of: ' + Object.keys(allowed).join(', '))
  for (const key of Object.keys(values)) need(key === 'root' || allowed[operation].includes(key), `--${key} does not belong to ${operation}`)
  if (allowed[operation].includes('task') && operation !== 'start') need(values.task, 'give --task <ID>. Use list to find it')
  matches(values.q, /^Q[1-9]\d{0,3}$/, 'q')
  operations[operation]({ ...values, root: values.root ?? '.' })
}

try { main() } catch (error) {
  // Input mistakes are explained. Anything else is a defect and keeps its trace.
  console.error(error instanceof InputError || error.code?.startsWith?.('ERR_PARSE_ARGS') ? 'ERROR\n' + error.message : error)
  process.exitCode = 1
}
