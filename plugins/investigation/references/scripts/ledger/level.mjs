// Work out how far each claim may be trusted from what the ledger holds. Pure functions, no input or output.
import { digest, need } from './files.mjs'
import { kindOf } from './kinds.mjs'
import { unread } from './scan.mjs'

export const LEVELS = ['refuted', 'guess', 'likely', 'confirmed']
const rank = level => LEVELS.indexOf(level)
const lower = (a, b) => LEVELS[Math.min(rank(a), rank(b))]
const FRESH = new Set(['same', 'moved', 'spaces'])
// The answer to these questions must name its role, because the conditions for "confirmed" depend on it.
const ANSWER_ROLES = { cause: ['cause'], impact: ['complete', 'absent', 'fact'], compare: ['choice'] }

const matrixOf = (claim, ledger) => claim.role === 'choice' ? ledger.questions.find(q => q.id === claim.q)?.matrix : undefined
const countersOf = (claim, ledger) => ledger.reviews.filter(r => r.target === claim.id).flatMap(r => r.counter ?? [])

// Everything a claim stands on: support, objections and their answers, rival explanations, and the table behind a choice.
// Every module asks here, so none of them forgets a part.
export function basisOf(claim, ledger) {
  return [...new Set([...(claim.supports ?? []), ...(claim.against ?? []), ...countersOf(claim, ledger), ...(claim.settled ?? []).flatMap(s => [s.against, ...s.by]),
    ...(claim.rivals ?? []), ...(matrixOf(claim, ledger)?.cells ?? []).flatMap(cell => cell.by ?? [])])]
}

// The hits that a claim speaks about, whichever question asked for them. A complete list also answers for every search of its question.
export const hitsOf = (claim, hits) => hits.filter(h => (claim.role === 'complete' && h.q === claim.q) || h.by.some(scan => claim.supports?.includes(scan)))

// What a reviewer was shown, reduced to one value. An approval counts only while all of it stays the same.
export function pinOf(claim, ledger, hits) {
  const find = (list, key) => ledger[list].find(item => item.id === key)
  const content = key => {
    if (key.startsWith('C')) return find('claims', key)?.text
    if (key.startsWith('S')) return (s => s && [s.find, s.regex, s.in, s.not, s.word, s.ignoreCase, s.repo])(find('scans', key))
    return (e => e && [e.kind, e.repo, e.path, e.url, e.who, e.command, e.kind === 'commit' ? e.commit : e.at, e.excerpt ?? e.quote])(find('evidence', key))
  }
  // Counterexamples of a colleague do not end an approval by themselves. The claim is refuted until they are answered.
  const keys = basisOf(claim, { ...ledger, reviews: [] }).sort()
  const { criteria, options, cells, pick } = matrixOf(claim, ledger) ?? {}
  return digest(JSON.stringify([claim.q, claim.role ?? 'fact', claim.text, [...(claim.depends ?? [])].sort(), claim.settled ?? [],
    keys.map(key => [key, content(key)]),
    hitsOf(claim, hits).map(h => JSON.stringify([h.repo ?? '', h.path, h.nth, h.text, h.as])).sort(), criteria, options, cells, pick]))
}

// `states` tells whether each piece of evidence and each search still matches its source.
export function evaluate(ledger, hits, states = new Map()) {
  const index = list => new Map(list.map(item => [item.id, item]))
  const evidence = index(ledger.evidence), claims = index(ledger.claims), scans = index(ledger.scans)
  const questions = index(ledger.questions), briefs = index(ledger.briefs), gaps = index(ledger.gaps)
  const successor = new Map(ledger.claims.filter(c => c.replaces).map(c => [c.replaces, c.id]))
  const isFresh = id => FRESH.has(states.get(id) ?? 'same')
  const isDirect = (id, claim) => evidence.has(id) && kindOf(evidence.get(id)).direct(evidence.get(id), claim, questions.get(claim.q))
  const holds = (id, claim) => isFresh(id) && isDirect(id, claim)

  // Objections that no direct, current evidence has answered.
  const openAgainst = c => {
    const settled = new Set((c.settled ?? []).filter(s => s.by.some(id => holds(id, c))).map(s => s.against))
    return [...new Set([...(c.against ?? []), ...countersOf(c, ledger)])].filter(id => !settled.has(id))
  }
  const fatalOf = c => openAgainst(c).filter(id => holds(id, c))

  // Evidence below a claim, including what its parts rest on.
  const foundation = (id, seen = new Set()) => {
    if (seen.has(id)) return seen
    seen.add(id)
    for (const other of claims.get(id)?.supports ?? []) if (other.startsWith('C')) foundation(other, seen)
    return seen
  }
  const allEvidence = id => [...foundation(id)].flatMap(c => claims.get(c)?.supports ?? []).filter(key => evidence.has(key) && isFresh(key)).map(key => evidence.get(key))

  const done = new Map()
  function claim(id, trail = []) {
    if (done.has(id)) return done.get(id)
    need(!trail.includes(id), 'claims support each other in a circle: ' + [...trail, id].join(' > '))
    const c = claims.get(id)
    const deeper = [...trail, id]
    const reasons = []
    const cap = (code, detail = {}) => reasons.push({ code, ...detail })
    const reviews = ledger.reviews.filter(r => r.target === id)
    const finish = level => {
      const result = { id, level, reasons, replacedBy: successor.get(id) ?? null }
      done.set(id, result)
      return result
    }
    const fatal = fatalOf(c)
    if (fatal.length) { cap('counter', { ids: fatal }); return finish('refuted') }

    const supports = c.supports ?? []
    const parts = supports.filter(s => s.startsWith('C')).map(s => claim(s, deeper))
    const pieces = supports.filter(s => s.startsWith('E')).map(s => evidence.get(s))
    const searches = supports.filter(s => s.startsWith('S')).map(s => scans.get(s))
    const usable = searches.filter(s => s.files > 0 && s.total <= s.limit)
    const searching = c.role === 'absent' || c.role === 'complete'
    // A part that only says what a document says shows no more than the document would.
    const carries = p => rank(p.level) >= 2 && (claims.get(p.id).role !== 'documented' || c.role === 'documented')
    if (!pieces.some(e => holds(e.id, c)) && !(searching && usable.length) && !parts.some(carries)) {
      const old = pieces.filter(e => isDirect(e.id, c))
      for (const e of old) cap('stale', { ids: [e.id], state: states.get(e.id) })
      if (!old.length) cap(pieces.length || parts.length || searches.length ? 'indirect' : 'unsupported')
      return finish('guess')
    }

    for (const e of pieces) if (!isFresh(e.id)) cap('stale', { ids: [e.id], state: states.get(e.id) })
    for (const s of searches) if (!isFresh(s.id)) cap('scan-changed', { ids: [s.id] })
    for (const e of openAgainst(c)) cap(isFresh(e) ? 'doubt' : 'counter-stale', { ids: [e] })
    for (const p of parts) if (p.level !== 'confirmed') cap('part', { ids: [p.id], level: p.level })
    if (c.depends?.length) cap('depends', { text: c.depends })
    if (c.lower) cap('lowered', { text: c.lower.why })
    if (c.role === 'cause') causeReasons(c, cap)
    if (searching) searchReasons(c, usable, searches, cap)
    if (c.role === 'choice') choiceReasons(c, deeper, cap)
    reviewReasons(c, pieces, parts, searches, reviews, cap)

    let level = reasons.length ? 'likely' : 'confirmed'
    for (const p of parts) if (rank(p.level) < 2) level = 'guess'
    if (c.lower) level = lower(level, c.lower.to)
    return finish(level)
  }

  function causeReasons(c, cap) {
    const base = allEvidence(c.id)
    if (!base.some(e => kindOf(e).mechanism?.(e))) cap('no-mechanism')
    if (!base.some(e => kindOf(e).observed)) cap('no-observation')
    // A rewritten rival is still a rival.
    const rivals = new Set()
    for (let queue = [...(c.rivals ?? [])]; queue.length;) {
      const id = queue.pop()
      if (rivals.has(id) || id === c.id) continue
      rivals.add(id)
      if (successor.has(id)) queue.push(successor.get(id))
    }
    if (!rivals.size) cap('no-rival')
    for (const id of rivals) if (!fatalOf(claims.get(id)).length) cap('rival', { ids: [id] })
  }

  function searchReasons(c, usable, searches, cap) {
    const terms = new Set(usable.map(s => (s.find ?? s.regex).toLowerCase()))
    if (terms.size < 2) cap('few-scans', { count: terms.size })
    for (const s of searches) {
      if (!usable.includes(s)) cap('scan-unusable', { ids: [s.id] })
      const missed = unread(s)
      if (missed.length) cap('unread', { ids: [s.id], count: missed.length })
    }
    const mine = hitsOf(c, hits)
    const count = as => mine.filter(h => (h.as ?? null) === as).length
    if (count(null)) cap('unsorted', { count: count(null) })
    if (count('unsure')) cap('unsure', { count: count('unsure') })
    if (c.role === 'absent' && count('in')) cap('found', { count: count('in') })
  }

  function choiceReasons(c, trail, cap) {
    const matrix = matrixOf(c, ledger)
    const { missing, must } = openCells(matrix)
    if (missing.length) cap('empty-cells', { text: missing })
    if (must.length) cap('unknown-must', { text: must })
    if (matrix && !matrix.pick) cap('no-pick')
    const weak = (matrix?.cells ?? []).filter(cell => cell.by?.length && !cell.by.some(key => key.startsWith('C') ? rank(claim(key, trail).level) >= 2 : holds(key, c)))
    if (weak.length) cap('weak-cells', { text: weak.map(cell => `${cell.c}/${cell.o}`) })
  }

  function reviewReasons(c, pieces, parts, searches, reviews, cap) {
    const needed = new Map()
    if (pieces.some(e => e.kind === 'web')) needed.set('source-researcher', 1)
    if (pieces.some(e => e.kind !== 'web') || parts.length || searches.length) needed.set('claim-refuter', ledger.depth === 'deep' ? 2 : 1)
    const pin = pinOf(c, ledger, hits)
    for (const [role, count] of needed) {
      const upheld = reviews.map(r => ({ ...r, by: briefs.get(r.brief) })).filter(r => r.verdict === 'upheld' && r.by?.for === role)
      const valid = upheld.filter(r => r.by.targets[c.id] === pin)
      // A deep investigation counts views, not approvals.
      const reached = count === 1 ? Math.min(1, valid.length) : new Set(valid.map(r => r.by.lens).filter(Boolean)).size
      if (reached < count) cap(valid.length < upheld.length ? 'review-outdated' : 'review', { role, count: reached, needed: count })
    }
    for (const r of reviews) {
      if (r.verdict === 'weakened') cap('weakened', { ids: [r.brief] })
      if (r.verdict === 'refuted' && !r.counter?.length) cap('disputed', { ids: [r.brief] })
    }
  }

  const levels = new Map(ledger.claims.map(c => [c.id, claim(c.id)]))
  const results = ledger.questions.map(q => {
    const todo = []
    const answer = q.answer ? levels.get(q.answer) : null
    const roles = ANSWER_ROLES[q.type]
    if (!answer) todo.push({ code: 'no-answer' })
    else if (answer.replacedBy) todo.push({ code: 'answer-replaced', ids: [q.answer, answer.replacedBy] })
    else if (rank(answer.level) < 2) todo.push({ code: 'answer-weak', ids: [q.answer], level: answer.level })
    if (answer && roles && !roles.includes(claims.get(q.answer).role)) todo.push({ code: 'role', ids: [q.answer], text: roles })
    let level = answer ? answer.level : null
    let gap = false
    for (const check of q.checks ?? []) {
      // A gap that was filled later passes its claims on to the check.
      const closers = (check.by ?? []).flatMap(id => gaps.get(id)?.by?.length ? gaps.get(id).by : [id])
      const known = closers.filter(id => id.startsWith('C')).map(id => levels.get(id)).filter(r => !r.replacedBy && rank(r.level) >= 2)
      const open = closers.some(id => gaps.has(id))
      if (known.length) level = level && known.reduce((worst, r) => lower(worst, r.level), level)
      if (open) gap = true
      if (!known.length && !open) todo.push({ code: 'open-check', ids: [check.id], text: check.text })
    }
    const unsorted = hits.filter(h => h.q === q.id && !h.as).length
    if (unsorted) todo.push({ code: 'unsorted', count: unsorted })
    for (const s of ledger.scans) if (s.q === q.id && !isFresh(s.id)) todo.push({ code: 'scan-changed', ids: [s.id] })
    if (q.type === 'compare') {
      const { missing } = openCells(q.matrix)
      if (missing.length) todo.push({ code: 'empty-cells', text: missing })
    }
    // Nothing is confirmed while something about the question is still open.
    if ((gap || todo.length) && level) level = lower(level, 'likely')
    const usable = answer && !answer.replacedBy && rank(answer.level) >= 2
    return { id: q.id, level, status: !usable ? 'open' : todo.length || gap ? 'partial' : 'answered', gap, todo }
  })
  return { claims: levels, questions: results }
}

function openCells(matrix) {
  if (!matrix) return { missing: ['no matrix recorded'], must: [] }
  const missing = [], must = []
  for (const c of matrix.criteria ?? []) {
    for (const o of matrix.options ?? []) {
      const cell = (matrix.cells ?? []).find(item => item.c === c.id && item.o === o.id)
      if (!cell || (!cell.by?.length && !cell.unknown)) missing.push(`${c.id}/${o.id}`)
      else if (c.must && cell.unknown && matrix.pick === o.id) must.push(`${c.id}/${o.id}`)
    }
  }
  if (!matrix.criteria?.length || (matrix.options?.length ?? 0) < 2) missing.push('at least one criterion and two options')
  return { missing, must }
}
