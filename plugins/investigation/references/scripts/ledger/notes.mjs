// Check every field of the notes, then apply all of them or none.
import { cleanPath, contentOf, decode, InputError, LIMITS, locate, natureOf, need, parseRange, readFile, sliceLines, toLines, unify } from './files.mjs'
import { openRepository } from './git.mjs'
import { contentOfClaim, hostOf } from './level.mjs'
import { hasSecret, mask } from './mask.mjs'
import { findBlock, surroundings } from './recheck.mjs'
import { MAX_HITS, mergeHits, search, sortHits, toMatcher, unread } from './scan.mjs'
import { digest } from './store.mjs'

const str = max => v => typeof v === 'string' && v.trim() && v.length <= max ? null : `must be text of 1 to ${max} characters`
const id = letters => v => typeof v === 'string' && new RegExp(`^[${letters}][1-9]\\d{0,3}$`).test(v) ? null : `must be an ID such as ${letters[0]}1`
const one = (...names) => v => names.includes(v) ? null : 'must be one of: ' + names.join(', ')
const flag = v => typeof v === 'boolean' ? null : 'must be true or false'
const day = v => /^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$/.test(v) ? null : 'must be a date such as 2026-01-31'
const range = v => typeof v === 'string' || Number.isInteger(v) || (Array.isArray(v) && v.length === 2 && v.every(Number.isInteger)) ? null : 'must look like "120-145"'
const host = v => typeof v === 'string' && /^(?:https?:\/\/)?[a-z0-9.-]+\.[a-z]{2,}(?:\/[\w./-]*)?$/i.test(v) ? null : 'must be a host such as example.com or github.com/owner'

const source = {
  kind: one('file', 'commit', 'run', 'log', 'data', 'web', 'person'), fact: str(600), path: str(500), lines: range, expect: str(200), at: str(200),
  repo: str(20), encoding: str(20), commit: str(200), command: str(1000), where: str(500), approved: str(300), origin: str(300),
  url: str(1000), title: str(300), quote: str(1000), accessed: day, published: day, version: str(100), who: str(100), when: str(50)
}
const rules = {
  title: str(120), request: str(8000), origin: str(300), depth: one('standard', 'deep'),
  repos: [{ name: v => /^[a-z][a-z0-9-]{0,19}$/.test(v) ? null : 'must be a short lower-case name', root: str(500) }],
  questions: [{ id: id('Q'), type: one('explain', 'cause', 'impact', 'compare'), text: str(500), checks: [{ id: id('K'), text: str(300), by: [id('CG')] }],
    answer: id('C'), plain: str(6000), diagram: str(6000), terms: [{ term: str(80), meaning: str(300) }], official: [host],
    matrix: { criteria: [{ id: id('X'), text: str(300), must: flag }], options: [{ id: id('O'), text: str(200), version: str(100), official: [host] }],
      cells: [{ c: id('X'), o: id('O'), text: str(500), by: [id('EC')], unknown: str(300) }], pick: id('O'), flips: [str(300)] } }],
  evidence: [{ id: id('E'), ...source }],
  scans: [{ id: id('S'), q: id('Q'), find: str(300), regex: str(500), ignoreCase: flag, word: flag, in: [str(300)], not: [str(300)], repo: str(20) }],
  sort: [{ q: id('Q'), match: str(300), text: str(300), as: one('in', 'out', 'unsure'), label: str(120), reason: str(300), repo: str(20), unsorted: flag }],
  claims: [{ id: id('C'), q: id('Q'), role: one('fact', 'cause', 'absent', 'complete', 'choice', 'documented'), text: str(1500), supports: [id('ESC')],
    against: [id('E')], settled: [{ against: id('E'), by: [id('E')], why: str(500) }], rivals: [id('C')], depends: [str(300)],
    lower: { to: one('likely', 'guess'), why: str(300) }, check: str(500), replaces: id('C') }],
  reviews: [{ brief: id('B'), target: id('C'), verdict: one('upheld', 'weakened', 'refuted', 'undecided'), tried: [str(500)], opened: [str(500)], counter: [source], note: str(2000) }],
  gaps: [{ id: id('G'), q: id('Q'), text: str(500), needs: str(500), effect: str(500) }],
  next: [{ text: str(500), to: str(60) }]
}
const required = { questions: ['type', 'text'], claims: ['q', 'text'], evidence: ['fact'], scans: ['q'], sort: ['q', 'match', 'as'], reviews: ['brief', 'target', 'verdict'],
  gaps: ['q', 'text', 'needs'], next: ['text'], repos: ['name', 'root'] }
const needs = { file: ['path', 'lines', 'expect'], commit: ['commit'], run: ['path', 'lines', 'expect', 'command', 'where', 'approved'], log: ['path', 'lines', 'expect', 'origin'],
  data: ['path', 'lines', 'expect', 'origin'], web: ['url', 'title', 'quote', 'accessed'], person: ['who', 'when', 'quote'] }

// Every field name a user may write. The instructions must explain each of them.
const names = rule => typeof rule === 'function' ? [] : Array.isArray(rule) ? names(rule[0]) : Object.entries(rule).flatMap(([key, item]) => [key, ...names(item)])
export const FIELDS = [...new Set(names(rules))]

// Accept slips that cannot be misread: one value where a list belongs, and a list of one where a value belongs.
function tidy(rule, value) {
  if (typeof rule === 'function') return Array.isArray(value) && value.length === 1 ? value[0] : value
  if (Array.isArray(rule)) return value === undefined || value === null ? value : [value].flat().map(item => tidy(rule[0], item))
  if (!value || typeof value !== 'object' || Array.isArray(value)) return value
  return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, Object.hasOwn(rule, key) ? tidy(rule[key], item) : item]))
}

function validate(rule, value, at, errors) {
  if (typeof rule === 'function') {
    const message = rule(value)
    if (message) errors.push(`${at}: ${message}`)
  } else if (Array.isArray(rule)) {
    if (!Array.isArray(value)) errors.push(`${at}: must be a list`)
    else value.forEach((item, i) => validate(rule[0], item, `${at}[${i}]`, errors))
  } else if (value === null || typeof value !== 'object' || Array.isArray(value)) errors.push(`${at}: must be an object`)
  else {
    for (const [key, item] of Object.entries(value)) {
      const name = at ? `${at}.${key}` : key
      if (Object.hasOwn(rule, key)) validate(rule[key], item, name, errors)
      else errors.push(`${name}: unknown field. Allowed: ${Object.keys(rule).join(', ')}`)
    }
  }
}

function findSecrets(value, at, known, errors) {
  if (typeof value === 'string') {
    if (hasSecret(value, known)) errors.push(`${at}: looks like a secret value. Describe it without the value`)
  } else if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) findSecrets(item, Array.isArray(value) ? `${at}[${key}]` : at ? `${at}.${key}` : key, known, errors)
  }
}

export function parseNotes(bytes, known) {
  let notes
  // Windows shells may save the file as UTF-16 or Shift_JIS.
  try { notes = JSON.parse(decode(bytes)?.text ?? '') } catch (error) { throw new InputError('notes are not valid JSON: ' + error.message) }
  const errors = []
  notes = tidy(rules, notes)
  validate(rules, notes, '', errors)
  findSecrets(notes, '', known, errors)
  need(!errors.length, errors.join('\n'))
  return notes
}

function quoteLines(lines, [from, to], expect, first, limit) {
  const last = first + lines.length - 1
  need(to <= last, `lines ${from}-${to} are past the end (the last line is ${last})`)
  need(to - from + 1 <= limit, `quote at most ${limit} lines. Narrow the range to what the fact needs`)
  const part = lines.slice(from - first, to - first + 1)
  need(part.some(line => line.trim()), 'the range is blank')
  if (!part.join('\n').includes(expect)) {
    const near = lines.flatMap((line, i) => line.includes(expect.split('\n')[0]) ? [i + first] : []).slice(0, 5)
    need(false, `"${expect.slice(0, 60)}" is not in lines ${from}-${to}` + (near.length ? `. It is on line ${near.join(', ')}` : ' or anywhere nearby'))
  }
  need(expect.trim().length >= 3 || part.length === 1, 'expect must be at least 3 characters')
}

// Reading tools report absolute paths. Accept them when they point into the expected folder.
export function inside(base, path) {
  const [root, full] = [base, String(path ?? '')].map(text => text.replaceAll('\\', '/'))
  const starts = process.platform === 'win32' ? full.toLowerCase().startsWith(root.toLowerCase() + '/') : full.startsWith(root + '/')
  const task = /^(?:\.\/)?\.agent\/\.local\/work\/[^/]+\/(.+)$/.exec(full)
  return starts ? full.slice(root.length + 1) : task && root.endsWith('/' + full.split('/work/')[1].split('/')[0]) ? task[1] : path
}

// Copy the quotation from the source. The notes only say where to look.
export function capture(spec, { repos, dir, known }) {
  const kind = spec.kind ?? 'file'
  for (const field of needs[kind]) need(spec[field] !== undefined, `${field} is required for kind ${kind}`)
  const base = { kind, fact: spec.fact }
  if (kind === 'web') {
    need(/^https?:\/\//i.test(spec.url) && hostOf(spec.url), 'url must start with http:// or https://')
    const { url, title, quote, accessed, published, version } = spec
    return { ...base, url, title, quote, accessed, ...(published && { published }), ...(version && { version }) }
  }
  if (kind === 'person') return { ...base, who: spec.who, when: spec.when, quote: spec.quote }

  const repo = repos.get(spec.repo ?? '')
  need(kind !== 'file' && kind !== 'commit' || repo, 'unknown repo name: ' + spec.repo)
  const origin = spec.repo ? { repo: spec.repo } : {}
  if (kind === 'commit') {
    need(repo.git, 'this root is not a Git repository')
    const commit = repo.commitOf(spec.commit)
    const [date, subject = ''] = (decode(repo.raw('show', '-s', '--format=%cI%n%s', commit))?.text ?? '').trimEnd().split('\n')
    const record = { ...base, ...origin, commit, date, subject: mask(subject, { known }).text }
    if (!spec.path) return record
    const path = cleanPath(inside(repo.root, spec.path))
    const patch = repo.raw('show', '--format=', '--no-ext-diff', '--no-textconv', '--no-color', '-U2', commit, '--', path)
    need(patch?.length, `commit ${commit.slice(0, 8)} does not change ${path}`)
    const lines = toLines(mask(contentOf(path, patch).text, { path, known }).text)
    const hit = spec.expect ? lines.findIndex(line => line.includes(spec.expect)) : 0
    need(hit >= 0, `"${spec.expect}" is not in the change to ${path}`)
    return { ...record, path, excerpt: lines.slice(Math.max(0, hit - 12), hit + 24).join('\n').slice(0, LIMITS.chars) }
  }

  const wanted = parseRange(spec.lines)
  const [from, to] = wanted
  if (kind !== 'file') {
    const wish = cleanPath(inside(dir, spec.path))
    need(/^(?:inputs|evidence)\//.test(wish), 'put the file under inputs/ or evidence/ of the task first')
    const file = locate(dir, wish)
    const bytes = readFile(file.full, LIMITS.taskBytes)
    const wide = bytes[0] >= 0xfe && bytes[1] >= 0xfe
    const slice = wide ? { bytes, first: 1 } : sliceLines(bytes, from, to)
    const decoded = decode(slice.bytes, spec.encoding)
    need(decoded, 'cannot decode this file. Give "encoding"')
    const text = unify(decoded.text)
    quoteLines(toLines(text), wanted, spec.expect, slice.first, kind === 'run' ? LIMITS.lines : LIMITS.logLines)
    const shown = toLines(mask(text, { path: file.path, people: true, known }).text)
    const extra = kind === 'run' ? { command: spec.command, where: spec.where, approved: spec.approved } : { origin: spec.origin }
    return { ...base, path: file.path, lines: wanted, expect: spec.expect, ...extra, encoding: decoded.encoding, digest: digest(bytes),
      excerpt: shown.slice(from - slice.first, to - slice.first + 1).join('\n').slice(0, LIMITS.chars) }
  }

  let path, content, commit = null, pinned = false
  if (spec.at) {
    path = cleanPath(inside(repo.root, spec.path))
    need(repo.git, 'this root is not a Git repository')
    commit = repo.commitOf(spec.at)
    const bytes = repo.blob(commit, path)
    need(bytes, `${path} is not a file in ${spec.at}`)
    content = contentOf(path, bytes, spec.encoding)
    pinned = true
  } else {
    const file = locate(repo.root, inside(repo.root, spec.path))
    path = file.path
    const bytes = readFile(file.full, LIMITS.fileBytes)
    content = contentOf(path, bytes, spec.encoding)
    if (repo.git && repo.isCommitted(path, decode(bytes, spec.encoding).text, content.encoding)) commit = repo.head
  }
  const lines = toLines(content.text)
  quoteLines(lines, wanted, spec.expect, 1, LIMITS.lines)
  const shown = toLines(mask(content.text, { path, known }).text)
  const excerpt = shown.slice(from - 1, to)
  need(excerpt.join('\n').length <= LIMITS.chars, `quote at most ${LIMITS.chars} characters. Narrow the range`)
  return { ...base, ...origin, path, lines: wanted, expect: spec.expect, nature: natureOf(path, lines.slice(from - 1, to)), encoding: content.encoding, commit,
    ...(pinned && { pinned, at: spec.at }), copies: findBlock(shown, excerpt).length, ...surroundings(shown, from, to), excerpt: excerpt.join('\n') }
}

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
const sameFields = (a, b) => same(Object.entries(a).sort(), Object.entries(b).sort())
const covers = (next, old) => (old ?? []).every(item => (next ?? []).some(other => same(other, item)))

export function applyNotes(state, notes, context) {
  const { ledger } = state
  const { repos, known } = context
  const errors = []
  const report = { evidence: [], scans: [], sorted: [], counters: [] }
  const attempt = (at, work) => {
    try { return work() } catch (error) {
      if (!(error instanceof InputError)) throw error
      errors.push(...error.message.split('\n').map(line => `${at}: ${line}`))
    }
  }
  const find = (list, key) => ledger[list].find(item => item.id === key)
  const judged = new Set(ledger.reviews.map(r => r.target))
  const inJudged = key => ledger.claims.some(c => judged.has(c.id) && [...(c.supports ?? []), ...(c.against ?? []), ...(c.settled ?? []).flatMap(s => s.by)].includes(key))
  const complete = (list, item, at) => {
    for (const field of required[list]) if (item[field] === undefined) errors.push(`${at}.${field}: is required`)
  }

  for (const field of ['title', 'request', 'origin']) if (notes[field]) ledger[field] = notes[field]
  if (notes.depth) {
    if (ledger.depth === 'deep' && notes.depth === 'standard') errors.push('depth: cannot be lowered. Start a new task instead')
    else ledger.depth = notes.depth
  }
  notes.repos?.forEach((item, i) => attempt(`repos[${i}]`, () => {
    complete('repos', item, `repos[${i}]`)
    if (!item.name || !item.root) return
    const repo = openRepository(item.root)
    repos.set(item.name, repo)
    ledger.repos[item.name] = repo.root
  }))

  notes.questions?.forEach((item, i) => {
    const at = `questions[${i}]`
    const old = find('questions', item.id)
    const next = { ...old, ...item }
    if (old?.checks || item.checks) {
      const checks = new Map((old?.checks ?? []).map(check => [check.id, check]))
      for (const check of item.checks ?? []) checks.set(check.id, { ...checks.get(check.id), ...check })
      next.checks = [...checks.values()]
      next.checks.forEach(check => { if (!check.text) errors.push(`${at}.checks ${check.id}: text is required`) })
    }
    if (item.matrix && old?.matrix) {
      const merge = (a = [], b = [], key) => [...new Map([...a, ...b].map(row => [key(row), row])).values()]
      next.matrix = { ...old.matrix, ...item.matrix, criteria: merge(old.matrix.criteria, item.matrix.criteria, x => x.id),
        options: merge(old.matrix.options, item.matrix.options, x => x.id), cells: merge(old.matrix.cells, item.matrix.cells, x => x.c + x.o) }
    }
    complete('questions', next, at)
    if (old) Object.assign(old, next)
    else ledger.questions.push(next)
  })

  // With a single question there is no doubt which one is meant.
  if (ledger.questions.length === 1) for (const list of ['claims', 'scans', 'sort', 'gaps']) {
    for (const item of notes[list] ?? []) if (item.q === undefined && !(ledger[list] ?? []).some(old => old.id === item.id)) item.q = ledger.questions[0].id
  }

  const addEvidence = (spec, key, at) => attempt(at, () => {
    if (!spec.fact) errors.push(`${at}.fact: is required`)
    const record = { id: key, ...capture(spec, { ...context, dir: state.dir }) }
    const old = find('evidence', key)
    if (old && same(old, record)) return record
    need(!old || !inJudged(key), 'a reviewed claim already uses this ID. Use a new ID')
    if (old) ledger.evidence.splice(ledger.evidence.indexOf(old), 1, record)
    else ledger.evidence.push(record)
    report.evidence.push(record)
    return record
  })
  notes.evidence?.forEach((spec, i) => {
    if (!spec.id) return errors.push(`evidence[${i}].id: is required`)
    addEvidence(spec, spec.id, `evidence[${i}]`)
  })

  notes.scans?.forEach((spec, i) => attempt(`scans[${i}]`, () => {
    const at = `scans[${i}]`
    if (!spec.id) return errors.push(`${at}.id: is required`)
    complete('scans', spec, at)
    const repo = repos.get(spec.repo ?? '')
    need(repo, 'unknown repo name: ' + spec.repo)
    const old = find('scans', spec.id)
    const { files, assets, total, skipped, commit, limit, ...before } = old ?? {}
    need(!old || sameFields(before, spec), 'this ID was used for a different search. Use a new ID')
    const result = search(repo, spec, known)
    const record = { ...spec, commit: repo.head, limit: MAX_HITS, files: result.files, assets: result.assets, total: result.total, skipped: result.skipped }
    const merged = mergeHits(state.hits, spec.q, spec.id, spec.repo, result.hits)
    state.hits = merged.hits
    if (old) ledger.scans.splice(ledger.scans.indexOf(old), 1, record)
    else ledger.scans.push(record)
    report.scans.push({ ...record, added: merged.added, missed: unread(record) })
  }))

  notes.sort?.forEach((rule, i) => attempt(`sort[${i}]`, () => {
    complete('sort', rule, `sort[${i}]`)
    need(rule.as === 'in' || rule.reason, 'reason is required for "out" and "unsure"')
    toMatcher(rule.match.replace(/:\d+(?:-\d+)?$/, ''))
    const count = sortHits(state.hits, rule)
    need(count, 'matches no hit of ' + rule.q)
    report.sorted.push({ ...rule, count })
  }))

  notes.claims?.forEach((item, i) => {
    const at = `claims[${i}]`
    if (!item.id) return errors.push(`${at}.id: is required`)
    const old = find('claims', item.id)
    const next = { ...old, ...item }
    complete('claims', next, at)
    if (old) {
      const sticky = [['against', covers(next.against, old.against)], ['depends', covers(next.depends, old.depends)],
        ['lower', !old.lower || (next.lower?.to === old.lower.to || next.lower?.to === 'guess')], ['replaces', !old.replaces || old.replaces === next.replaces]]
      const frozen = judged.has(old.id) ? [['text', old.text === next.text], ['role', (old.role ?? 'fact') === (next.role ?? 'fact')], ['q', old.q === next.q],
        ['supports', covers(next.supports, old.supports)], ['rivals', covers(next.rivals, old.rivals)]] : []
      for (const [field, ok] of [...sticky, ...frozen]) {
        if (!ok) errors.push(`${at}.${field}: cannot be withdrawn${judged.has(old.id) ? ' after a review' : ''}. Write a new claim with "replaces": "${old.id}"`)
      }
      Object.assign(old, next)
    } else ledger.claims.push(next)
  })

  notes.gaps?.forEach((item, i) => {
    item.id ??= 'G' + (Math.max(0, ...ledger.gaps.map(g => Number(g.id.slice(1)))) + 1)
    const old = find('gaps', item.id)
    const next = { ...old, ...item }
    complete('gaps', next, `gaps[${i}]`)
    if (old) Object.assign(old, next)
    else ledger.gaps.push(next)
  })
  if (notes.next) {
    notes.next.forEach((item, i) => complete('next', item, `next[${i}]`))
    ledger.next = notes.next
  }

  notes.reviews?.forEach((item, i) => attempt(`reviews[${i}]`, () => {
    complete('reviews', item, `reviews[${i}]`)
    const brief = ledger.briefs.find(b => b.id === item.brief)
    need(brief, `no brief ${item.brief} was issued. Run brief first`)
    need(Object.hasOwn(brief.targets, item.target), `${item.brief} did not ask about ${item.target}`)
    need(!ledger.reviews.some(r => r.brief === item.brief && r.target === item.target), `${item.brief} already has a result for ${item.target}`)
    const claim = find('claims', item.target)
    need(digest(contentOfClaim(claim)) === brief.targets[item.target], `${item.target} changed after ${item.brief} was issued. Issue a new brief`)
    if (item.verdict !== 'undecided') need(item.tried?.length && item.opened?.length, 'tried and opened are required. Record what the reviewer did')
    need(item.verdict !== 'upheld' || !item.counter?.length, 'an upheld claim cannot have a counterexample')
    const ids = (item.counter ?? []).map((spec, k) => {
      const next = 'E' + (Math.max(0, ...ledger.evidence.map(e => Number(e.id.slice(1)))) + 1)
      addEvidence(spec, next, `reviews[${i}].counter[${k}]`)
      return next
    })
    if (ids.length) report.counters.push({ target: item.target, ids })
    ledger.reviews.push({ ...item, ...(item.counter && { counter: ids }), at: new Date().toISOString() })
  }))

  // Entries that failed above are declared, so only references to nothing are reported here.
  const declared = ['questions', 'claims', 'evidence', 'scans', 'gaps'].flatMap(list => (notes[list] ?? []).map(item => item.id))
  checkReferences(ledger, errors, declared)
  need(!errors.length, errors.join('\n'))
  return report
}

function checkReferences(ledger, errors, declared) {
  const known = new Set([...declared, ...['questions', 'claims', 'evidence', 'scans', 'gaps'].flatMap(list => ledger[list].map(item => item.id))])
  const refer = (at, ids) => { for (const key of [ids ?? []].flat()) if (!known.has(key)) errors.push(`${at}: ${key} does not exist`) }
  const replaced = new Map()
  for (const c of ledger.claims) {
    refer(`${c.id}.q`, c.q)
    for (const field of ['supports', 'against', 'rivals', 'replaces']) refer(`${c.id}.${field}`, c[field])
    for (const s of c.settled ?? []) {
      refer(`${c.id}.settled`, [s.against, ...(s.by ?? [])])
      if (!s.by?.length || !s.why) errors.push(`${c.id}.settled: give the evidence in "by" and the reason in "why"`)
      if (s.by?.includes(s.against)) errors.push(`${c.id}.settled: a counterexample cannot settle itself`)
    }
    if (c.lower && (!c.lower.to || !c.lower.why)) errors.push(`${c.id}.lower: "to" and "why" are required`)
    if (c.replaces) {
      if (replaced.has(c.replaces)) errors.push(`${c.id}.replaces: ${c.replaces} was already replaced by ${replaced.get(c.replaces)}`)
      replaced.set(c.replaces, c.id)
    }
    if (c.supports?.includes(c.id) || c.rivals?.includes(c.id) || c.replaces === c.id) errors.push(`${c.id}: refers to itself`)
  }
  for (const s of ledger.scans) refer(`${s.id}.q`, s.q)
  for (const g of ledger.gaps) refer(`${g.id}.q`, g.q)
  for (const q of ledger.questions) {
    refer(`${q.id}.answer`, q.answer)
    if (q.answer && ledger.claims.find(c => c.id === q.answer)?.q !== q.id) errors.push(`${q.id}.answer: ${q.answer} belongs to another question`)
    for (const check of q.checks ?? []) refer(`${q.id}.${check.id}`, check.by)
    const { criteria = [], options = [], cells = [], pick } = q.matrix ?? {}
    for (const cell of cells) {
      if (!criteria.some(c => c.id === cell.c) || !options.some(o => o.id === cell.o)) errors.push(`${q.id}.matrix: no such row or column ${cell.c}/${cell.o}`)
      refer(`${q.id}.matrix ${cell.c}/${cell.o}`, cell.by)
    }
    if (pick && !options.some(o => o.id === pick)) errors.push(`${q.id}.matrix.pick: ${pick} is not an option`)
  }
}
