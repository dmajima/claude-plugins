// Work out how far each claim may be trusted from what the ledger holds. Pure functions, no input or output.
import { digest, need } from './files.mjs'
import { isOfficial, kindOf } from './kinds.mjs'
import { isAlive } from './place.mjs'
import { sealed, unread } from './scan.mjs'

export const LEVELS = ['refuted', 'guess', 'likely', 'confirmed']
const rank = level => LEVELS.indexOf(level)
const lower = (a, b) => LEVELS[Math.min(rank(a), rank(b))]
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
// The same down to the last piece of evidence, through every claim in between.
export function restsOn(id, ledger, seen = new Set()) {
  const claim = ledger.claims.find(item => item.id === id)
  for (const key of claim ? basisOf(claim, ledger) : []) if (!seen.has(key)) { seen.add(key); restsOn(key, ledger, seen) }
  return [...seen]
}

// The same without the objections that somebody has answered. As long as the answer holds, they may change or go away.
export function leansOn(id, ledger, seen = new Set()) {
  const claim = ledger.claims.find(item => item.id === id), answered = new Set((claim?.settled ?? []).map(item => item.against))
  for (const key of claim ? basisOf(claim, ledger) : []) if (!answered.has(key) && !seen.has(key)) { seen.add(key); leansOn(key, ledger, seen) }
  return [...seen]
}

// The pages behind a claim, wherever they stand: also in its table, in an objection, and against a rival.
export function pagesOf(claim, ledger) {
  const rivals = (claim.rivals ?? []).map(id => ledger.claims.find(c => c.id === id)).filter(Boolean)
  const ids = new Set([...basisOf(claim, ledger), ...rivals.flatMap(rival => [...(rival.against ?? []), ...countersOf(rival, ledger)])])
  return ledger.evidence.filter(e => e.kind === 'web' && ids.has(e.id))
}

// The hits that a claim must account for. "These are all" speaks about every search of its question, and so does "there is none" when it is
// the answer. Elsewhere "there is none" also answers for the searches that no claim mentions. Leaving out an awkward search must not help.
export function hitsOf(claim, ledger, hits) {
  const own = new Set(claim.supports), all = claim.role === 'complete' || (claim.role === 'absent' && ledger.questions.some(q => q.answer === claim.id))
  const replaced = new Set(ledger.claims.map(c => c.replaces)), cited = new Set(ledger.claims.filter(c => c.q === claim.q && !replaced.has(c.id)).flatMap(c => c.supports ?? []))
  return hits.filter(h => h.by.some(id => own.has(id)) || (h.q === claim.q && (all || (claim.role === 'absent' && !h.by.some(id => cited.has(id))))))
}

// What a reviewer was shown, reduced to one value. An approval counts only while all of it stays the same.
export function pinOf(claim, ledger, hits) {
  const find = (list, key) => ledger[list].find(item => item.id === key)
  const content = key => {
    if (key.startsWith('C')) return find('claims', key)?.text
    if (key.startsWith('S')) return (s => s && [s.find, s.regex, s.in, s.not, s.word, s.ignoreCase, s.repo])(find('scans', key))
    return (e => e && [e.kind, e.repo, e.path, e.url, e.who, e.command, e.kind === 'commit' ? e.commit : e.at, e.excerpt ?? e.quote,
      // A page that is called official afterwards weighs more than the one the reviewer saw.
      ...(e.url && ledger.rules >= 5 ? [isOfficial(e.url, find('questions', claim.q))] : [])])(find('evidence', key))
  }
  // Counterexamples of a colleague do not end an approval by themselves. The claim is refuted until they are answered.
  // What its author holds against a rival cause is a part of the argument, so a new piece of it was not approved yet.
  const alone = { ...ledger, reviews: [] }, rivals = ledger.rules < 4 ? [] : (claim.rivals ?? []).map(id => find('claims', id)).filter(Boolean)
  const keys = [...new Set([...basisOf(claim, alone), ...rivals.flatMap(rival => [...(rival.against ?? []), ...(rival.settled ?? []).flatMap(s => [s.against, ...s.by])])])].sort()
  const { criteria, options, cells, pick } = matrixOf(claim, ledger) ?? {}
  // How the question was put and what the reader is told matter for its answer, not for the facts below it.
  const question = find('questions', claim.q), answer = question?.answer === claim.id
  const told = !answer ? [] : ledger.rules < 3 ? [question.assumed].filter(list => list?.length) : [question.type, question.text, question.plain ?? null, question.assumed ?? []]
  return digest(JSON.stringify([claim.q, claim.role ?? 'fact', claim.text, [...(claim.depends ?? [])].sort(), claim.settled ?? [],
    keys.map(key => [key, content(key)]), ...rivals.map(rival => [rival.id, [...(rival.against ?? [])].sort(), rival.settled ?? []]),
    hitsOf(claim, ledger, hits).map(h => JSON.stringify([h.repo ?? '', h.path, h.nth, h.text, h.as, ...(h.comment ? ['comment'] : []), ...(h.since ? ['since ' + h.since] : []), ...(ledger.rules >= 9 ? h.label && h.reason ? [h.label, h.reason] : [h.label ?? h.reason ?? ''] : [])])).sort(), criteria, options, cells, pick, ...told]))
}

// A copy holds what was committed. In the folder that it was taken from, this file has other words.
export const isLeft = (ledger, e) => Boolean(!e.pinned && ledger.copies?.[e.repo ?? '']?.left?.includes(e.path))

// `states` tells whether each piece of evidence and each search still matches its source.
export function evaluate(ledger, hits, states = new Map()) {
  const index = list => new Map(list.map(item => [item.id, item]))
  const evidence = index(ledger.evidence), claims = index(ledger.claims), scans = index(ledger.scans)
  const questions = index(ledger.questions), briefs = index(ledger.briefs), gaps = index(ledger.gaps)
  const successor = new Map(ledger.claims.filter(c => c.replaces).map(c => [c.replaces, c.id]))
  const isFresh = id => isAlive(states.get(id) ?? 'same')
  const isDirect = (id, claim) => evidence.has(id) && kindOf(evidence.get(id)).direct(evidence.get(id), claim, questions.get(claim.q))
  const holds = (id, claim) => isFresh(id) && isDirect(id, claim)

  // Objections that no direct, current evidence has answered.
  const openAgainst = c => {
    const settled = new Set((c.settled ?? []).filter(s => s.by.some(id => holds(id, c))).map(s => s.against))
    return [...new Set([...(c.against ?? []), ...countersOf(c, ledger)])].filter(id => !settled.has(id))
  }
  // Editing the line of a counterexample does not answer it.
  const fatalOf = c => openAgainst(c).filter(id => isDirect(id, c))

  // Evidence below a claim, including what its parts rest on.
  const foundation = (id, seen = new Set()) => {
    if (seen.has(id)) return seen
    seen.add(id)
    for (const other of claims.get(id)?.supports ?? []) if (other.startsWith('C')) foundation(other, seen)
    return seen
  }
  const allEvidence = id => [...foundation(id)].flatMap(c => claims.get(c)?.supports ?? []).filter(key => evidence.has(key) && isFresh(key)).map(key => evidence.get(key))

  // Pages that another AI has opened again and found to say what was quoted. One visit counts for every claim that rests on the page.
  const opened = new Set(ledger.reviews.flatMap(r => {
    const brief = briefs.get(r.brief), target = claims.get(r.target)
    return r.verdict === 'upheld' && brief?.for === 'source-researcher' && target && brief.targets[r.target] === pinOf(target, ledger, hits) ? pagesOf(target, ledger).map(e => e.id) : []
  }))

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
    if (fatal.length) {
      const current = fatal.filter(isFresh), old = fatal.filter(key => !isFresh(key))
      if (current.length) cap('counter', { ids: current })
      if (old.length) cap('counter-stale', { ids: old })
      return finish('refuted')
    }

    const supports = c.supports ?? []
    const parts = supports.filter(s => s.startsWith('C')).map(s => claim(s, deeper))
    const pieces = supports.filter(s => s.startsWith('E')).map(s => evidence.get(s))
    const searches = supports.filter(s => s.startsWith('S')).map(s => scans.get(s))
    const usable = searches.filter(s => s.files > 0 && s.total <= s.limit)
    const searching = c.role === 'absent' || c.role === 'complete'
    // A part that was rewritten said something wrong or too much. Whatever was built on it must be rewritten as well.
    const rewritten = parts.filter(p => p.replacedBy)
    for (const p of rewritten) cap('part-replaced', { ids: [p.id, p.replacedBy] })
    if (!pieces.some(e => holds(e.id, c)) && !(searching && usable.length) && !parts.some(p => carries(p, c))) {
      const old = pieces.filter(e => isDirect(e.id, c))
      for (const e of old) cap('stale', { ids: [e.id], state: states.get(e.id) })
      // Searches show that something is nowhere, or that these are all. A claim must say which of the two it means.
      if (!old.length && !rewritten.length) cap(searches.length && !searching && !pieces.length && !parts.length ? 'role-missing' : pieces.length || parts.length || searches.length ? 'indirect' : 'unsupported')
      return finish('guess')
    }

    for (const e of pieces) if (!isFresh(e.id)) cap('stale', { ids: [e.id], state: states.get(e.id) })
    // Whatever the claim rests on: its supports, its table, its objections, and what ruled out a rival cause.
    const ground = [...new Set([...basisOf(c, ledger), ...[...rivalsOf(c)].flatMap(rival => claims.get(rival).against ?? [])])]
    // The folder that was copied holds this file with other words in it, or nobody could tell in time whether it does.
    const other = ground.filter(key => evidence.has(key) && isLeft(ledger, evidence.get(key))), untold = ground.filter(key => { const e = evidence.get(key); return e?.path && !e.pinned && !kindOf(e).own && isUnchecked(e) })
    if (other.length) cap('committed-only', { ids: other })
    if (untold.length) cap('left-unknown', { ids: untold })
    const shaken = ground.filter(key => states.get(key) === 'around')
    if (shaken.length) cap('around', { ids: shaken })
    const unseen = ground.filter(key => states.get(key) === 'blind')
    if (unseen.length) cap('blind', { ids: unseen })
    const away = ground.filter(key => states.get(key) === 'away')
    if (away.length) cap('away', { ids: away })
    for (const s of searches) if (!isFresh(s.id)) cap('scan-changed', { ids: [s.id] })
    for (const e of openAgainst(c)) cap(isFresh(e) ? 'doubt' : 'counter-stale', { ids: [e] })
    for (const p of parts) if (!p.replacedBy && p.level !== 'confirmed') cap('part', { ids: [p.id], level: p.level })
    if (c.depends?.length) cap('depends', { text: c.depends })
    if (c.lower) cap('lowered', { text: c.lower.why })
    if (c.role === 'cause') causeReasons(c, cap)
    if (searching) searchReasons(c, usable, searches, cap)
    else searchLimits(c, usable, searches, cap)
    if (c.role === 'choice') choiceReasons(c, deeper, cap)
    // The author found what the claim says is not there. No reviewer is needed for that.
    const found = reasons.some(r => r.code === 'found')
    if (!found) reviewReasons(c, pieces, parts, searches, reviews, cap)

    let level = found ? 'guess' : reasons.length ? 'likely' : 'confirmed'
    for (const p of parts) if (rank(p.level) < 2) level = 'guess'
    if (c.lower) level = lower(level, c.lower.to)
    return finish(level)
  }

  // A part that only says what a document says shows no more than the document would.
  const carries = (p, c) => rank(p.level) >= 2 && !p.replacedBy && (claims.get(p.id).role !== 'documented' || c.role === 'documented')

  // A rewritten rival is still a rival.
  function rivalsOf(c) {
    const found = new Set()
    for (let queue = [...(c.rivals ?? [])]; queue.length;) {
      const id = queue.pop()
      if (id === c.id) continue
      found.add(id)
      if (successor.has(id)) queue.push(successor.get(id))
    }
    return found
  }
  const isUnchecked = item => Boolean(ledger.copies?.[item.repo ?? '']?.unchecked)

  function causeReasons(c, cap) {
    const base = allEvidence(c.id), rivals = rivalsOf(c)
    if (!base.some(e => kindOf(e).mechanism?.(e))) cap('no-mechanism')
    if (!base.some(e => kindOf(e).observed)) cap('no-observation')
    if (!rivals.size) cap('no-rival')
    // What ruled a rival out must still be there.
    for (const id of rivals) if (!fatalOf(claims.get(id)).some(isFresh)) cap('rival', { ids: [id] })
  }

  function searchReasons(c, usable, searches, cap) {
    const terms = new Set(usable.map(s => (s.find ?? s.regex).toLowerCase()))
    if (terms.size < 2) cap('few-scans', { count: terms.size })
    // A search that found too much says nothing, also when no claim mentions it. A narrower one can take its place.
    const narrowed = new Set(ledger.scans.map(s => s.replaces)), silent = ledger.scans.filter(s => s.q === c.q && !searches.includes(s) && !narrowed.has(s.id) && s.total > s.limit)
    searchLimits(c, usable, [...searches, ...silent], cap)
    const found = hitsOf(c, ledger, hits).filter(h => h.as === 'in').length
    if (c.role === 'absent' && found) cap('found', { count: found })
  }

  // Whoever rests a claim on a search says something about all of it, whatever role the claim has.
  function searchLimits(c, usable, searches, cap) {
    // A search without a hit, or with none that was kept, supports a claim only as "there is none".
    const isEmpty = s => { const own = hits.filter(h => h.q === c.q && h.by?.includes(s.id)); return s.total === 0 || (own.length > 0 && own.every(h => h.as === 'out')) }
    if (!['absent', 'complete'].includes(c.role) && searches.some(isEmpty)) cap('empty-scan', { ids: searches.filter(isEmpty).map(s => s.id) })
    for (const s of searches) if (!usable.includes(s)) cap('scan-unusable', { ids: [s.id] })
    // Whoever says "none" or "these are all" answers for every search of the question, also for one that is not cited.
    const cited = ['absent', 'complete'].includes(c.role) ? [...new Set([...searches, ...ledger.scans.filter(s => s.q === c.q && !ledger.scans.some(other => other.replaces === s.id))])] : searches
    for (const s of cited) {
      const behind = s.skipped?.uncommitted ?? [], missed = unread(s).filter(path => !behind.includes(path)), closed = sealed(s)
      if (isUnchecked(s)) cap('left-unknown', { ids: [s.id] })
      if (behind.length) cap('left-behind', { ids: [s.id], count: behind.length, text: behind.slice(0, 3) })
      if (missed.length) cap('unread', { ids: [s.id], count: missed.length, text: missed.slice(0, 3) })
      if (closed.length) cap('sealed', { ids: [s.id], count: closed.length, text: closed.slice(0, 3) })
    }
    const mine = hitsOf(c, ledger, hits), count = as => mine.filter(h => (h.as ?? null) === as).length
    if (count(null)) cap('unsorted', { count: count(null) })
    if (count('unsure')) cap('unsure', { count: count('unsure') })
  }

  function choiceReasons(c, trail, cap) {
    const matrix = matrixOf(c, ledger)
    const { missing, must } = openCells(matrix)
    if (missing.length) cap('empty-cells', { text: missing })
    if (must.length) cap('unknown-must', { text: must })
    if (matrix && !matrix.pick) cap('no-pick')
    const sound = key => key.startsWith('C') ? carries(claim(key, trail), c) : holds(key, c)
    const current = key => key.startsWith('C') ? rank(claim(key, trail).level) >= 2 && !claim(key, trail).replacedBy : isFresh(key)
    const weak = (matrix?.cells ?? []).filter(cell => cell.by?.length && !(cell.by.some(sound) && cell.by.every(current)))
    if (weak.length) cap('weak-cells', { text: weak.map(cell => `${cell.c}/${cell.o}`) })
    // A recommendation is no surer than what its table says.
    for (const key of new Set((matrix?.cells ?? []).filter(cell => !weak.includes(cell)).flatMap(cell => cell.by ?? []))) if (key.startsWith('C') && claim(key, trail).level !== 'confirmed') cap('part', { ids: [key], level: claim(key, trail).level })
  }

  function reviewReasons(c, pieces, parts, searches, reviews, cap) {
    const given = reviews.map(r => ({ ...r, by: briefs.get(r.brief) })).filter(r => r.by)
    // These verdicts belong to the wording. Asking again for the same words cannot take them back.
    const final = given.filter(r => r.verdict === 'weakened' || (r.verdict === 'refuted' && !r.counter?.length))
    for (const r of final) cap(r.verdict === 'weakened' ? 'weakened' : 'disputed', { ids: [r.brief] })
    if (final.length) return
    const needed = new Map()
    if (pieces.some(e => e.kind === 'web') || pagesOf(c, ledger).some(e => !opened.has(e.id))) needed.set('source-researcher', 1)
    // A page can be checked by opening it again. Objections, rivals and a comparison need someone who sees them.
    const more = c.role === 'choice' || c.rivals?.length || c.against?.length || countersOf(c, ledger).length
    if (pieces.some(e => e.kind !== 'web') || parts.length || searches.length || more) needed.set('claim-refuter', ledger.depth === 'deep' ? 2 : 1)
    const pin = pinOf(c, ledger, hits)
    for (const [role, count] of needed) {
      const mine = given.filter(r => r.by.for === role), upheld = mine.filter(r => r.verdict === 'upheld')
      const valid = upheld.filter(r => r.by.targets[c.id] === pin), undecided = mine.filter(r => r.verdict === 'undecided' && r.by.targets[c.id] === pin)
      // A deep investigation counts views, not approvals.
      const reached = count === 1 ? Math.min(1, valid.length) : new Set(valid.map(r => r.by.lens).filter(Boolean)).size
      if (reached < count) cap(undecided.length ? 'undecided' : valid.length < upheld.length ? 'review-outdated' : 'review', { role, count: reached, needed: count, ...(undecided.length && { ids: undecided.map(r => r.brief) }) })
    }
  }

  const levels = new Map(ledger.claims.map(c => [c.id, claim(c.id)]))
  // A guess closes nothing. What was unknown stays on the list until a claim with support answers it.
  const answers = id => rank(levels.get(id).level) >= 2 && !levels.get(id).replacedBy
  const isClosed = gap => Boolean(gap.by?.length) && gap.by.every(answers)
  const results = ledger.questions.map(q => {
    const todo = [], held = []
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
      const closers = (check.by ?? []).flatMap(id => gaps.has(id) && isClosed(gaps.get(id)) ? gaps.get(id).by : [id])
      const stated = closers.filter(id => id.startsWith('C') && !levels.get(id).replacedBy), known = stated.filter(answers).map(id => levels.get(id))
      const open = closers.some(id => gaps.has(id))
      // The answer may be certain while something it depends on is not. Say which one.
      const worst = known.toSorted((a, b) => rank(a.level) - rank(b.level))[0]
      if (worst && level && rank(worst.level) < rank(answer.level)) held.push({ code: 'check-level', ids: [check.id, worst.id], level: worst.level })
      if (worst && level) level = lower(worst.level, level)
      if (open) gap = true
      if ((!known.length && !open) || known.length < stated.length) todo.push({ code: 'open-check', ids: [check.id], text: check.text })
    }
    const unsorted = hits.filter(h => h.q === q.id && !h.as).length
    if (unsorted) todo.push({ code: 'unsorted', count: unsorted })
    for (const s of ledger.scans) if (s.q === q.id && !isFresh(s.id)) todo.push({ code: 'scan-changed', ids: [s.id] })
    // A search guards the answer also where no claim names it. Nobody knows whether these still find the same.
    for (const state of ['blind', 'away']) {
      const ids = ledger.scans.filter(s => s.q === q.id && states.get(s.id) === state).map(s => s.id)
      if (ids.length && level) { held.push({ code: state, ids }); level = lower(level, 'likely') }
    }
    if (q.type === 'compare') {
      const { missing } = openCells(q.matrix)
      if (missing.length) todo.push({ code: 'empty-cells', text: missing })
    }
    if (q.type === 'impact' && !ledger.scans.some(s => s.q === q.id && s.files > 0 && s.total <= s.limit)) todo.push({ code: 'no-scan' })
    // Nothing is confirmed while something about the question is still open.
    if ((gap || todo.length) && level) level = lower(level, 'likely')
    const usable = answer && !answer.replacedBy && rank(answer.level) >= 2
    // An answer out of documents says what was meant. Nobody has looked at what the system does.
    return { id: q.id, level, status: !usable ? 'open' : todo.length || gap ? 'partial' : 'answered', gap, todo, held, written: Boolean(usable) && claims.get(q.answer).role === 'documented' }
  })
  return { claims: levels, questions: results, gaps: ledger.gaps.filter(gap => !isClosed(gap)), opened }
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
