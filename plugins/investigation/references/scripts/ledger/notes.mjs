// Apply the notes to the ledger: all of them or none.
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { capture, inside } from './capture.mjs'
import { InputError, need } from './files.mjs'
import { findSecrets, REQUIRED } from './fields.mjs'
import { openRepository } from './git.mjs'
import { isWritten, kindOf } from './kinds.mjs'
import { basisOf, pinOf } from './level.mjs'
import { readAddress } from './links.mjs'
import { HIDDEN, mask } from './mask.mjs'
import { cover } from './memory.mjs'
import { squeeze } from './outline.mjs'
import { mergeHits, pastOf, sortHits } from './hits.mjs'
import { listFiles, MAX_HITS, prepare, runAll, toMatcher, unread } from './scan.mjs'
import { placesOf } from './spans.mjs'

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
const sameFields = (a, b) => same(Object.entries(a).sort(), Object.entries(b).sort())
const covers = (next, old) => (old ?? []).every(item => (next ?? []).some(other => same(other, item)))
const nextId = (letter, items) => letter + (Math.max(0, ...items.map(item => Number(/^[A-Z](\d+)$/.exec(item.id)?.[1] ?? 0))) + 1)

export function applyNotes(state, notes, context) {
  const { ledger } = state
  const { repos } = context
  const errors = []
  const report = { evidence: [], scans: [], sorted: [], counters: [] }
  const attempt = (at, work) => {
    try { return work() } catch (error) {
      if (!(error instanceof InputError)) throw error
      errors.push(...error.message.split('\n').map(line => `${at}: ${line}`))
    }
  }
  const find = (list, key) => ledger[list].find(item => item.id === key)
  const put = (list, record) => {
    const old = find(list, record.id)
    if (old) ledger[list].splice(ledger[list].indexOf(old), 1, record)
    else ledger[list].push(record)
  }
  const complete = (list, item, at) => {
    for (const field of REQUIRED[list]) if (item[field] === undefined) errors.push(`${at}.${field}: is required`)
  }
  // The words of a request are kept as they came, but not the addresses and numbers of people in them.
  for (const field of ['title', 'request', 'origin']) if (notes[field]) ledger[field] = mask(notes[field], { people: true })
  if (notes.depth) {
    if (ledger.depth === 'deep' && notes.depth === 'standard') errors.push('depth: cannot be lowered. Start a new task instead')
    else ledger.depth = notes.depth
  }
  if (notes.page) ledger.pages[''] = readAddress(notes.page).web
  notes.repos?.forEach((item, i) => attempt(`repos[${i}]`, () => {
    complete('repos', item, `repos[${i}]`)
    if (!item.name) return
    if (item.page) ledger.pages[item.name] = readAddress(item.page).web
    need(item.root || (item.page && repos.has(item.name)), 'root is required')
    if (!item.root) return
    need(!ledger.copies[item.name], `"${item.name}" stands for a copy already. Choose another name`)
    const repo = openRepository(item.root)
    repos.set(item.name, repo)
    ledger.repos[item.name] = repo.root
  }))
  // The settings of a new repository give more secrets away, and none of them may stand in these notes either.
  if (notes.repos?.some(item => item.root)) { context.forget(); findSecrets(notes, '', context.known, errors) }

  let frozen = new Set()
  const addEvidence = (spec, at) => attempt(at, () => {
    if (!spec.fact) errors.push(`${at}.fact: is required`)
    const record = { id: spec.id, ...capture(spec, { repos, known: context.known, dir: state.dir, memory: state.memory }) }
    const old = find('evidence', spec.id)
    if (old && same(old, record)) return
    need(!old || !frozen.has(spec.id), 'a reviewed claim or an objection already uses this ID. Use a new ID')
    put('evidence', record)
    report.evidence.push(record)
  })

  // A result speaks about what was there when it was asked for. The rest of these notes already reacts to it.
  notes.reviews?.forEach((item, i) => attempt(`reviews[${i}]`, () => {
    complete('reviews', item, `reviews[${i}]`)
    const brief = ledger.briefs.find(b => b.id === item.brief)
    need(brief, `no brief ${item.brief} was issued. Run brief first`)
    need(Object.hasOwn(brief.targets, item.target), `${item.brief} did not ask about ${item.target}`)
    need(!ledger.reviews.some(r => r.brief === item.brief && r.target === item.target), `${item.brief} already has a result for ${item.target}`)
    need(pinOf(find('claims', item.target), ledger, state.hits) === brief.targets[item.target], `${item.target} or what it rests on changed after ${item.brief} was issued. Issue a new brief`)
    if (item.verdict !== 'undecided') need(item.tried?.length && item.opened?.length, 'tried and opened are required. Record what the reviewer did')
    need(item.verdict !== 'upheld' || !item.counter?.length, 'an upheld claim cannot have a counterexample')
    const ids = (item.counter ?? []).map((spec, k) => {
      // The reviewer may point at evidence of the ledger instead of quoting it again.
      if (spec.evidence) { need(find('evidence', spec.evidence), `counter[${k}]: ${spec.evidence} does not exist`); return spec.evidence }
      const id = nextId('E', [...ledger.evidence, ...(notes.evidence ?? []).filter(item => item.id)])
      addEvidence({ ...asRegistered(spec, ledger, state.dir), id }, `reviews[${i}].counter[${k}]`)
      return id
    })
    if (ids.length) report.counters.push({ target: item.target, ids })
    ledger.reviews.push({ ...item, ...(item.counter && { counter: ids }), at: new Date().toISOString() })
  }))

  // What a reviewer has judged keeps its evidence. So does every objection, whoever raised it.
  const judged = new Set(ledger.reviews.map(r => r.target))
  frozen = new Set(ledger.claims.flatMap(c => judged.has(c.id) ? basisOf(c, ledger) : [...(c.against ?? []), ...(c.settled ?? []).flatMap(s => [s.against, ...s.by])]))

  notes.questions?.forEach((item, i) => {
    const at = `questions[${i}]`
    if (!item.id) return errors.push(`${at}.id: is required`)
    const old = find('questions', item.id)
    const next = { ...old, ...item }
    const merge = (a = [], b = [], key) => {
      const rows = new Map(a.map(row => [key(row), row]))
      for (const row of b) rows.set(key(row), { ...rows.get(key(row)), ...row })
      return [...rows.values()]
    }
    if (old?.checks || item.checks) {
      next.checks = merge(old?.checks, item.checks, check => check.id)
      for (const check of next.checks) if (!check.id || !check.text) errors.push(`${at}.checks ${check.id ?? ''}: id and text are required`)
    }
    if (item.matrix && old?.matrix) {
      const replace = (a = [], b = [], key) => [...new Map([...a, ...b].map(row => [key(row), row])).values()]
      next.matrix = { ...old.matrix, ...item.matrix, criteria: merge(old.matrix.criteria, item.matrix.criteria, x => x.id),
        options: merge(old.matrix.options, item.matrix.options, x => x.id), cells: replace(old.matrix.cells, item.matrix.cells, x => x.c + x.o) }
    }
    complete('questions', next, at)
    put('questions', next)
  })

  // With a single question there is no doubt which one is meant.
  if (ledger.questions.length === 1) for (const list of ['claims', 'scans', 'sort', 'gaps']) {
    for (const item of notes[list] ?? []) item.q ??= ledger.questions[0].id
  }
  // A search or a claim that is sent again belongs to the question it had.
  for (const list of ['claims', 'scans', 'gaps']) for (const item of notes[list] ?? []) item.q ??= item.id && find(list, item.id)?.q

  notes.evidence?.forEach((spec, i) => {
    // A role that collected sources does not know which numbers are free.
    spec.id ??= nextId('E', [...ledger.evidence, ...notes.evidence.filter(item => item.id)])
    addEvidence(spec, `evidence[${i}]`)
  })

  addScans(notes.scans ?? [], { state, context, find, put, complete, attempt, report })
  notes.sort?.forEach((rule, i) => attempt(`sort[${i}]`, () => {
    complete('sort', rule, `sort[${i}]`)
    if (!rule.q || !rule.match) return
    need(rule.as === 'in' || rule.reason, 'reason is required for "out" and "unsure"')
    toMatcher(rule.match.replace(/:\d+(?:-\d+)?$/, ''))
    const { count, elsewhere } = sortHits(state.hits, rule)
    need(count, 'matches no hit of ' + rule.q + (elsewhere.length ? `. There are some ${elsewhere.map(name => name ? `under "repo": "${name}"` : 'in the main repository, without "repo"').join(' and ')}` : ''))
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
      const fixed = judged.has(old.id) ? [['text', old.text === next.text], ['role', (old.role ?? 'fact') === (next.role ?? 'fact')], ['q', old.q === next.q],
        ['supports', covers(next.supports, old.supports)], ['rivals', covers(next.rivals, old.rivals)]] : []
      for (const [field, ok] of [...sticky, ...fixed]) {
        if (!ok) errors.push(`${at}.${field}: cannot be withdrawn${judged.has(old.id) ? ' after a review' : ''}. Write a new claim with "replaces": "${old.id}"`)
      }
    }
    put('claims', next)
  })

  notes.gaps?.forEach((item, i) => {
    item.id ??= nextId('G', ledger.gaps)
    const next = { ...find('gaps', item.id), ...item }
    complete('gaps', next, `gaps[${i}]`)
    put('gaps', next)
  })
  if (notes.next) {
    notes.next.forEach((item, i) => complete('next', item, `next[${i}]`))
    ledger.next = notes.next
  }

  for (const item of notes.claims ?? []) if (find('claims', item.id)) checkRewriting(find('claims', item.id), ledger, errors)

  // What was hidden just now must not come back in a sentence about it, and must not stay where it was recorded before anybody knew.
  const { fresh } = state.memory, values = [...fresh]
  // The words of a person come in here themselves, and only what is made of them stays.
  if (values.length) findSecrets(JSON.parse(JSON.stringify(notes, (_, item) => item?.kind === 'person' ? { ...item, quote: undefined } : item)), '', values, errors)
  // The settings may know more today than they did then.
  report.hidden = hideAgain(state, [...new Set([...values, ...context.known.words ?? []])])

  // Entries that failed above are declared, so only references to nothing are reported here.
  const declared = ['questions', 'claims', 'evidence', 'scans', 'gaps'].flatMap(list => (notes[list] ?? []).map(item => item.id))
  checkReferences(ledger, errors, declared)
  need(!errors.length, errors.join('\n'))
  return report
}

// A reviewer who quotes a log does not know how the file was registered.
function asRegistered(spec, ledger, dir) {
  const path = spec.path && inside(dir, spec.path).replaceAll('\\', '/')
  if (spec.kind || !/^(?:inputs|evidence)\//.test(path ?? '') || !existsSync(join(dir, path))) return spec
  const { kind = isWritten(path) ? 'doc' : 'log', origin = '反証の担当が引用', command, where, approved } = ledger.evidence.find(e => e.path === path && kindOf(e).own) ?? {}
  return { ...spec, path, kind, ...(kind === 'run' ? { command, where, approved } : { origin }) }
}

function addScans(specs, { state, context, find, put, complete, attempt, report }) {
  const listings = new Map(), jobs = []
  specs.forEach((given, i) => attempt(`scans[${i}]`, () => {
    need(given.id, 'id is required')
    // What is not written stays as it was. Leaving out more paths is still the same search. An approval ends all the same, because the reviewer saw the wider one.
    const { files, assets, office, total, skipped, commit, limit, seen, not: left = [], ...before } = find('scans', given.id) ?? {}, spec = { ...before, ...(left.length && { not: left }), ...given }, { not: leaves = [], replaces, ...asked } = spec, { replaces: taken, ...was } = before
    complete('scans', spec, `scans[${i}]`)
    const repo = context.repos.get(spec.repo ?? '')
    need(repo, 'unknown repo name: ' + spec.repo)
    need(!before.id || (sameFields(was, asked) && (!taken || taken === replaces) && left.every(glob => leaves.includes(glob))), 'this ID was used for a different search. Use a new ID')
    if (!listings.has(repo)) listings.set(repo, listFiles(repo))
    jobs.push({ repo, spec, then: commit, at: `scans[${i}]`, job: prepare(spec, listings.get(repo), { again: Boolean(before.id) }) })
  }))
  for (const [repo, listing] of listings) {
    const mine = jobs.filter(item => item.repo === repo)
    const results = runAll(repo, mine.map(item => item.job), listing, context.known)
    mine.forEach(({ spec, then, at }, i) => attempt(at, () => {
      const { hits, secret, ...counts } = results[i]
      need(!secret, `the search words hold a value that is hidden as a secret (${secret}), and the ledger would keep them. Search for the name of its key`)
      const record = { ...spec, commit: repo.head, limit: MAX_HITS, ...counts }
      for (const hit of hits) hit.learn()
      const merged = mergeHits(state.hits, spec.q, spec.id, spec.repo, hits, pastOf({ memory: state.memory, repo, commit: then }))
      state.hits = merged.hits
      put('scans', record)
      // The hits are up to date now. What the other searches had seen of these files stays with them, so that their claims still hear of the change.
      for (const [id, path, was] of merged.drift) { const scan = find('scans', id); if (scan) scan.seen = { [path]: was, ...scan.seen } }
      report.scans.push({ ...record, added: merged.added, missed: unread(record) })
    }))
  }
}

// Names, versions and seals are no text. Everything else that the ledger keeps may hold a value.
const NO_TEXT = new Set(['id', 'q', 'path', 'named', 'commit', 'seen', 'repo', 'digest', 'seals', 'seal', 'veil', 'scope', 'unit', 'near', 'rest', 'whole', 'file', 'code', 'mark'])
function hideAgain({ ledger, hits, memory }, values) {
  const found = new Set()
  if (!values.length) return []
  const hide = (value, id, key) => {
    if (NO_TEXT.has(key)) return value
    if (typeof value === 'string') { const places = placesOf(values, value); if (places.length) found.add(id); for (const place of places) memory.keep(value.slice(...place)); return places.length ? cover(value, places) : value }
    if (value && typeof value === 'object') for (const [name, item] of Object.entries(value)) { const next = hide(item, value.id ?? id, Array.isArray(value) ? key : name); if (next !== item) value[name] = next }
    return value
  }
  // What was shown in full until now gets a seal, because the words alone no longer tell whether it is the same.
  for (const e of ledger.evidence) if (e.kind === 'file' && !e.cut && !e.excerpt.includes(HIDDEN) && placesOf(values, e.excerpt).length) e.seals = { ...e.seals, lines: memory.seal(squeeze(e.excerpt)) }
  for (const hit of hits) if (!hit.mark && !hit.text.includes(HIDDEN) && placesOf(values, hit.text).length) hit.seal = memory.seal(hit.text)
  for (const list of ['questions', 'claims', 'evidence', 'gaps', 'next', 'briefs', 'reviews']) hide(ledger[list], list, list)
  for (const field of ['title', 'request', 'origin']) ledger[field] = hide(ledger[field], field, field)
  for (const hit of hits) hide(hit, hit.by[0], 'hit')
  // These words are what the search looks for. Without them it cannot be run again.
  for (const scan of ledger.scans) for (const field of ['find', 'regex']) if (scan[field] && placesOf(values, scan[field]).length) { scan[field] = cover(scan[field], placesOf(values, scan[field])); scan.lost = true; found.add(scan.id) }
  return [...found]
}

function openObjections(ledger, id) {
  const c = ledger.claims.find(item => item.id === id)
  const answered = new Set((c?.settled ?? []).map(s => s.against))
  return [...new Set([...(c?.against ?? []), ...ledger.reviews.filter(r => r.target === id).flatMap(r => r.counter ?? [])])].filter(key => !answered.has(key))
}
function reach(ledger, id, seen = new Set()) {
  const c = ledger.claims.find(item => item.id === id)
  for (const key of c ? [...(c.supports ?? []), ...(c.against ?? []), ...(c.settled ?? []).map(s => s.against)] : []) if (!seen.has(key)) { seen.add(key); reach(ledger, key, seen) }
  return seen
}

// The same words, whatever spaces and marks stand between them.
const plainly = text => text.normalize('NFKC').toLowerCase().replace(/[\s、。「」『』()"']|[.,](?=\s|$)/g, '')
// A new wording must not get rid of what spoke for caution, and the old wording must not come back under a new name.
function checkRewriting(claim, ledger, errors) {
  const twin = ledger.claims.find(c => c.id !== claim.id && c.q === claim.q && plainly(c.text) === plainly(claim.text) && ledger.reviews.some(r => r.target === c.id && ['weakened', 'refuted'].includes(r.verdict)))
  if (twin) {
    const { brief, verdict } = ledger.reviews.find(r => r.target === twin.id && ['weakened', 'refuted'].includes(r.verdict))
    errors.push(`${claim.id}: says the same as ${twin.id}, which ${brief} called ${verdict === 'weakened' ? 'overstated' : 'wrong'}. Write what can still be said${openObjections(ledger, twin.id).length ? `, or answer the counterexample under "settled" of ${twin.id}` : ''}`)
  }
  const old = claim.replaces && ledger.claims.find(c => c.id === claim.replaces)
  if (!old) return
  const newer = id => { const next = ledger.claims.find(c => c.replaces === id); return next ? newer(next.id) : id }
  const gone = [...(old.depends ?? []).filter(text => !claim.depends?.includes(text)), ...(old.lower && claim.lower?.to !== 'guess' && claim.lower?.to !== old.lower.to ? ['lower'] : []),
    ...(old.rivals ?? []).filter(id => newer(id) !== claim.id && !claim.rivals?.some(rival => newer(rival) === newer(id)))].filter(item => !claim.dropped?.some(text => text.startsWith(item) && text.length > item.length + 3))
  if (gone.length) errors.push(`${claim.id}: leaves out what ${old.id} said: ${gone.join(', ')}. Repeat it, or say under "dropped" why it no longer holds, e.g. "${gone[0]}: E7 shows the value"`)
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
      // Rewriting a claim must not make an objection disappear.
      const lost = openObjections(ledger, c.replaces).filter(key => !reach(ledger, c.id).has(key))
      if (lost.length) errors.push(`${c.id}: ${lost.join(', ')} spoke against ${c.replaces}. Cite it under supports, against or settled`)
    }
    if (c.supports?.includes(c.id) || c.rivals?.includes(c.id) || c.replaces === c.id) errors.push(`${c.id}: refers to itself`)
  }
  for (const s of ledger.scans) {
    refer(`${s.id}.q`, s.q)
    refer(`${s.id}.replaces`, s.replaces)
    if (s.replaces === s.id) errors.push(`${s.id}: refers to itself`)
  }
  for (const g of ledger.gaps) { refer(`${g.id}.q`, g.q); refer(`${g.id}.by`, g.by) }
  for (const q of ledger.questions) {
    refer(`${q.id}.answer`, q.answer)
    if (q.answer && ledger.claims.find(c => c.id === q.answer)?.q !== q.id) errors.push(`${q.id}.answer: ${q.answer} belongs to another question`)
    for (const check of q.checks ?? []) refer(`${q.id}.${check.id}`, check.by)
    const { criteria = [], options = [], cells = [], pick } = q.matrix ?? {}
    for (const row of [...criteria, ...options]) if (!row.id || !row.text) errors.push(`${q.id}.matrix: every criterion and option needs an id and a text`)
    for (const cell of cells) {
      if (!criteria.some(c => c.id === cell.c) || !options.some(o => o.id === cell.o)) errors.push(`${q.id}.matrix: no such row or column ${cell.c}/${cell.o}`)
      if (!cell.unknown && !(cell.text && cell.by?.length)) errors.push(`${q.id}.matrix ${cell.c}/${cell.o}: give "text" and "by", or the reason why it is "unknown"`)
      refer(`${q.id}.matrix ${cell.c}/${cell.o}`, cell.by)
    }
    if (pick && !options.some(o => o.id === pick)) errors.push(`${q.id}.matrix.pick: ${pick} is not an option`)
  }
}
