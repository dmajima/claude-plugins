// Work out how far each claim may be trusted from what the ledger holds. Pure functions, no input or output.
import { need } from './files.mjs'
import { unread } from './scan.mjs'

export const LEVELS = ['refuted', 'guess', 'likely', 'confirmed']
const lower = (a, b) => LEVELS[Math.min(LEVELS.indexOf(a), LEVELS.indexOf(b))]
const FRESH = new Set(['same', 'moved', 'spaces'])
const OBSERVED = new Set(['run', 'log', 'data'])
export const hostOf = url => { try { return new URL(url).hostname.toLowerCase().replace(/^www\./, '') } catch { return '' } }

export function isOfficial(url, question) {
  const host = hostOf(url)
  const path = (() => { try { return new URL(url).pathname } catch { return '' } })()
  const listed = [...(question?.official ?? []), ...(question?.matrix?.options ?? []).flatMap(option => option.official ?? [])]
  return listed.some(entry => {
    const [name, ...rest] = entry.toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').split('/')
    const prefix = rest.filter(Boolean).join('/')
    return (host === name || host.endsWith('.' + name)) && (!prefix || (path.toLowerCase() + '/').startsWith('/' + prefix + '/'))
  })
}

// `states` tells whether each piece of evidence still matches its source.
export function evaluate(ledger, hits, states = new Map()) {
  const index = list => new Map(list.map(item => [item.id, item]))
  const evidence = index(ledger.evidence), claims = index(ledger.claims), scans = index(ledger.scans)
  const questions = index(ledger.questions), briefs = index(ledger.briefs), gaps = index(ledger.gaps)
  const successor = new Map(ledger.claims.filter(c => c.replaces).map(c => [c.replaces, c.id]))
  const isFresh = id => FRESH.has(states.get(id) ?? 'same')
  const isDirect = (item, claim) => {
    if (item.kind === 'file') return item.nature === 'code' || claim.role === 'documented'
    if (item.kind === 'web') return isOfficial(item.url, questions.get(claim.q))
    return item.kind === 'commit' || OBSERVED.has(item.kind)
  }

  // Everything a claim rests on, including what its parts rest on.
  const foundation = (id, seen = new Set()) => {
    if (seen.has(id)) return seen
    seen.add(id)
    for (const other of claims.get(id)?.supports ?? []) if (other.startsWith('C')) foundation(other, seen)
    return seen
  }
  const allEvidence = id => [...foundation(id)].flatMap(c => claims.get(c)?.supports ?? []).map(e => evidence.get(e)).filter(Boolean)

  const done = new Map()
  function claim(id, trail = []) {
    if (done.has(id)) return done.get(id)
    need(!trail.includes(id), 'claims support each other in a circle: ' + [...trail, id].join(' > '))
    const c = claims.get(id)
    const deeper = [...trail, id]
    const reasons = []
    const cap = (code, detail = {}) => reasons.push({ code, ...detail })
    const reviews = ledger.reviews.filter(r => r.target === id)
    const settled = new Set((c.settled ?? []).filter(s => s.by.some(e => evidence.has(e) && isDirect(evidence.get(e), c) && isFresh(e))).map(s => s.against))
    const open = [...new Set([...(c.against ?? []), ...reviews.flatMap(r => r.counter ?? [])])].filter(e => !settled.has(e))
    const live = open.filter(isFresh)
    const fatal = live.filter(e => isDirect(evidence.get(e), c))
    const finish = level => {
      const result = { id, level, reasons, replacedBy: successor.get(id) ?? null }
      done.set(id, result)
      return result
    }
    if (fatal.length) { cap('counter', { ids: fatal }); return finish('refuted') }

    const supports = c.supports ?? []
    const parts = supports.filter(s => s.startsWith('C')).map(s => claim(s, deeper))
    const pieces = supports.filter(s => s.startsWith('E')).map(s => evidence.get(s))
    const searches = supports.filter(s => s.startsWith('S')).map(s => scans.get(s))
    const direct = pieces.filter(e => isDirect(e, c) && isFresh(e.id))
    const usable = searches.filter(s => s.files > 0 && s.total <= s.limit)
    const searching = c.role === 'absent' || c.role === 'complete'
    if (!direct.length && !(searching && usable.length) && !parts.some(p => LEVELS.indexOf(p.level) >= 2)) {
      cap(pieces.length || parts.length || searches.length ? 'indirect' : 'unsupported')
      return finish('guess')
    }

    for (const e of pieces) if (!isFresh(e.id)) cap('stale', { ids: [e.id], state: states.get(e.id) })
    for (const e of live) cap('doubt', { ids: [e] })
    for (const e of open) if (!isFresh(e)) cap('counter-stale', { ids: [e] })
    for (const p of parts) if (p.level !== 'confirmed') cap('part', { ids: [p.id], level: p.level })
    if (c.depends?.length) cap('depends', { text: c.depends })
    if (c.lower) cap('lowered', { text: c.lower.why })
    roleReasons(c, usable, searches, deeper, cap)
    reviewReasons(c, pieces, parts, searches, reviews, cap)

    let level = reasons.length ? 'likely' : 'confirmed'
    for (const p of parts) if (p.level === 'guess' || p.level === 'refuted') level = 'guess'
    if (c.lower) level = lower(level, c.lower.to)
    return finish(level)
  }

  function roleReasons(c, usable, searches, trail, cap) {
    if (c.role === 'cause') {
      const base = allEvidence(c.id).filter(e => isFresh(e.id))
      if (!base.some(e => e.kind === 'commit' || (e.kind === 'file' && e.nature === 'code'))) cap('no-mechanism')
      if (!base.some(e => OBSERVED.has(e.kind))) cap('no-observation')
      // A rewritten rival is still a rival.
      const rivals = new Set()
      for (let queue = [...(c.rivals ?? [])]; queue.length;) {
        const id = queue.pop()
        if (rivals.has(id) || id === c.id) continue
        rivals.add(id)
        if (successor.has(id)) queue.push(successor.get(id))
      }
      if (!rivals.size) cap('no-rival')
      for (const id of rivals) {
        if (claim(id, trail).level !== 'refuted') cap('rival', { ids: [id], level: claim(id, trail).level })
      }
    }
    if (c.role === 'absent' || c.role === 'complete') {
      const terms = new Set(usable.map(s => (s.find ?? s.regex).toLowerCase()))
      if (terms.size < 2) cap('few-scans', { count: terms.size })
      for (const s of searches) {
        if (!usable.includes(s)) cap('scan-unusable', { ids: [s.id] })
        const missed = unread(s)
        if (missed.length) cap('unread', { ids: [s.id], count: missed.length })
      }
      const mine = hits.filter(h => h.q === c.q && (c.role === 'complete' || h.by.some(s => c.supports.includes(s))))
      const unsorted = mine.filter(h => !h.as).length, unsure = mine.filter(h => h.as === 'unsure').length
      if (unsorted) cap('unsorted', { count: unsorted })
      if (unsure) cap('unsure', { count: unsure })
      const inside = mine.filter(h => h.as === 'in').length
      if (c.role === 'absent' && inside) cap('found', { count: inside })
    }
    if (c.role === 'choice') {
      const open = openCells(questions.get(c.q))
      if (open.missing.length) cap('empty-cells', { text: open.missing })
      if (open.must.length) cap('unknown-must', { text: open.must })
    }
  }

  function reviewReasons(c, pieces, parts, searches, reviews, cap) {
    const needed = new Map()
    if (pieces.some(e => e.kind === 'web')) needed.set('source-researcher', 1)
    if (pieces.some(e => e.kind !== 'web') || parts.length || searches.length) needed.set('claim-refuter', ledger.depth === 'deep' ? 2 : 1)
    for (const [role, count] of needed) {
      const upheld = reviews.filter(r => r.verdict === 'upheld' && briefs.get(r.brief)?.for === role)
      const views = new Set(upheld.map(r => briefs.get(r.brief).lens))
      const reached = ledger.depth === 'deep' && role === 'claim-refuter' ? views.size : Math.min(1, new Set(upheld.map(r => r.brief)).size)
      if (reached < count) cap('review', { role, count: reached, needed: count })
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
    if (!answer) todo.push({ code: 'no-answer' })
    else if (answer.replacedBy) todo.push({ code: 'answer-replaced', ids: [q.answer, answer.replacedBy] })
    else if (answer.level === 'refuted' || answer.level === 'guess') todo.push({ code: 'answer-weak', ids: [q.answer], level: answer.level })
    let level = answer ? answer.level : null
    let gap = false
    for (const check of q.checks ?? []) {
      const closers = check.by ?? []
      const known = closers.filter(id => id.startsWith('C')).map(id => levels.get(id)).filter(r => !r.replacedBy && LEVELS.indexOf(r.level) >= 2)
      if (known.length) level = level && known.reduce((worst, r) => lower(worst, r.level), level)
      else if (closers.some(id => gaps.has(id))) gap = true
      else todo.push({ code: 'open-check', ids: [check.id], text: check.text })
    }
    const own = hits.filter(h => h.q === q.id)
    const unsorted = own.filter(h => !h.as).length
    if (unsorted) todo.push({ code: 'unsorted', count: unsorted })
    if (q.type === 'compare') {
      const { missing } = openCells(q)
      if (missing.length) todo.push({ code: 'empty-cells', text: missing })
    }
    if (gap && level) level = lower(level, 'likely')
    const usable = answer && !answer.replacedBy && LEVELS.indexOf(answer.level) >= 2
    return { id: q.id, level, status: !usable ? 'open' : todo.length || gap ? 'partial' : 'answered', gap, todo }
  })
  return { claims: levels, questions: results }
}

export function openCells(question) {
  const matrix = question?.matrix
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

// The part of a claim that a reviewer judged. A later change makes the result meaningless.
export const contentOfClaim = c => JSON.stringify([c.q, c.role ?? 'fact', c.text, [...(c.supports ?? [])].sort(), [...(c.rivals ?? [])].sort(), c.depends ?? []])
