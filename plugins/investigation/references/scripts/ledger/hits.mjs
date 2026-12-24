// The lines that the searches found, as the ledger keeps them: which line of today is which recorded one, and what was decided about it.
import { HIDDEN } from './mask.mjs'
import { isComparable } from './outline.mjs'
import { toMatcher, versions } from './scan.mjs'

// The words are the same, but the line left its comment, or it stands under another method or condition. A line that was found
// to belong to the question stays in the list wherever it stands. What was ruled out was ruled out because of its place.
export const isElsewhere = (old, now) => old.scope !== undefined && (Boolean(old.comment) !== Boolean(now.comment) || (old.as !== 'in' && isComparable(old.scope, now.scope) && old.scope !== now.scope))
export const isInPlace = (hit, row) => isComparable(hit.scope, row.scope) && hit.scope === row.scope
// What is shown of a line. Of a long one that is a part, and the mark speaks for all of it.
const shownOf = hit => hit.mark ?? hit.text

// How the files read when each line was met last, by any search. The commit that held the line still has what is hidden or cut off here. Each version is read once.
export function lastRead(repo, commit) {
  const seen = new Map(), commitOf = hit => typeof hit.committed === 'string' ? hit.committed : commit
  const of = hit => {
    const key = [commitOf(hit), hit.path].join(' ')
    if (!seen.has(key)) { const both = repo ? versions(repo, commitOf(hit), hit.path) : {}; seen.set(key, { ...both, lines: both.then?.split('\n') ?? [] }) }
    return seen.get(key)
  }
  const isUnchanged = hit => { const { then, now } = of(hit); return then !== undefined && then === now }
  return {
    commitOf, of, isUnchanged,
    gather(hits) { for (const [wanted, mine] of Map.groupBy(hits, commitOf)) if (repo?.git && wanted && repo.hasCommit(wanted)) repo.gather(wanted, mine.map(({ path }) => path)) },
    // The file is the one of that time, apart from hidden values, which the digest does not know. They move no line.
    isStill: (hit, row) => isComparable(hit.file, row.file) ? hit.file === row.file : isUnchanged(hit),
    // Does the line of today say the same? Undefined when it looks the same, and nobody can tell what is hidden in it.
    isSame(hit, row) {
      const isVeiled = hit.text.includes(HIDDEN), was = isVeiled ? hit.committed && of(hit).lines[hit.line - 1]?.trim() : hit.mark ? undefined : hit.text
      if (typeof was === 'string') return was === (row.raw ?? row.text)
      return shownOf(hit) !== shownOf(row) ? false : isVeiled ? undefined : true
    }
  }
}

// Which recorded line is each line of today? A Map from the one to the other, and the lines for which that is a guess among equal ones.
// As long as a file is the one of that time, the numbers tell. In another one the words do, and among equal lines those under the same lines, and then their order.
export function align(hits, rows, past, isMine = () => true) {
  const pairs = new Map(), taken = new Set(), unclear = new Set(), byPath = Map.groupBy(hits, ({ path }) => path)
  const pair = (row, hit) => { pairs.set(row, hit); taken.add(hit) }, freeRows = list => list.filter(row => !pairs.has(row)), freeHits = list => list.filter(hit => !taken.has(hit))
  // As many as before stand in their old order. Otherwise each of the fewer takes the closest one.
  const assign = (old, now) => {
    if (old.length === now.length) { now.forEach((row, i) => pair(row, old[i])); return }
    const isFewer = old.length < now.length, left = new Set(isFewer ? now : old)
    for (const one of isFewer ? old : now) {
      let best
      for (const other of left) if (!best || Math.abs(other.line - one.line) < Math.abs(best.line - one.line)) best = other
      left.delete(best)
      pair(...(isFewer ? [best, one] : [one, best]))
    }
  }
  const place = (old, now) => {
    if (!old.length) return
    // Once the number of equal lines is another one, nobody can say which of them is new.
    if (old.length !== now.length && (now.length > old.length || new Set(old.map(hit => hit.as)).size > 1)) for (const row of now) unclear.add(row)
    for (const [scope, mine] of Map.groupBy(now, row => row.scope)) if (scope !== undefined) assign(old.filter(hit => isInPlace(hit, mine[0])), mine)
    assign(freeHits(old), freeRows(now))
  }
  for (const [path, found] of Map.groupBy(rows, row => row.path)) {
    const old = byPath.get(path) ?? [], still = new Map(old.filter(hit => past.isStill(hit, found[0])).map(hit => [hit.line, hit])), moved = old.filter(hit => !past.isStill(hit, found[0]))
    for (const row of found) if (still.has(row.line)) pair(row, still.get(row.line))
    if (!moved.length) continue
    for (const now of Map.groupBy(freeRows(found), row => row.raw ?? row.text).values()) place(freeHits(moved).filter(hit => past.isSame(hit, now[0])), now)
    // Where nobody can tell, only the list of the same search says something by its order. Another search may have met another line that looks the same.
    for (const now of Map.groupBy(freeRows(found), shownOf).values()) place(freeHits(moved).filter(hit => isMine(hit) && past.isSame(hit, now[0]) === undefined), now)
  }
  return { pairs, unclear }
}

// A line that moved keeps its verdict. A new line starts unsorted, and so does one that nobody can recognize for sure.
export function mergeHits(all, q, id, repoName, found, past = lastRead()) {
  const earlier = all.filter(hit => hit.q === q && (hit.repo ?? '') === (repoName ?? ''))
  past.gather(earlier.filter(hit => hit.committed))
  const { pairs, unclear } = align(earlier, found, past, hit => hit.by.includes(id))
  for (const hit of all) if (hit.q === q) hit.by = hit.by.filter(name => name !== id)
  let added = 0
  for (const item of found) {
    const old = pairs.get(item)
    if (!old) { all.push({ q, ...(repoName && { repo: repoName }), ...item, by: [id], as: null }); added++; continue }
    // What was ruled out was ruled out because of its place. When the program in its file is another one, or nobody can tell because an older version of the plugin looked at it, somebody has to judge again.
    const isOther = () => old.as !== 'in' && item.code !== undefined && old.code !== item.code && (isComparable(old.code, item.code) || !past.isUnchanged(old))
    const again = old.as && (unclear.has(item) || past.isSame(old, item) === false || isElsewhere(old, item) || isOther())
    // Another search cuts a long line at another place. What a reviewer has seen stays as it was.
    const { text, mark } = shownOf(old) === shownOf(item) ? old : item
    old.by.push(id)
    for (const key of ['mark', 'comment', 'committed']) delete old[key]
    Object.assign(old, { line: item.line, text, ...(mark && { mark }), ...(item.scope !== undefined && { scope: item.scope }), ...(item.file !== undefined && { file: item.file, code: item.code }), ...(item.comment && { comment: true }), ...(item.committed && { committed: item.committed }) })
    if (again) { delete old.label; delete old.reason; old.as = null; added++ }
  }
  const kept = all.filter(hit => hit.by.length)
  kept.sort((a, b) => a.q.localeCompare(b.q) || (a.repo ?? '').localeCompare(b.repo ?? '') || a.path.localeCompare(b.path) || a.line - b.line)
  return { hits: kept, added }
}

// Hits of a copy are sorted under the name of that copy. `elsewhere` tells where the same rule would have found some.
export function sortHits(all, rule) {
  const range = /^(.+?):(\d+)(?:-(\d+))?$/.exec(rule.match)
  const matches = toMatcher(range ? range[1] : rule.match)
  const from = range ? Number(range[2]) : 1, to = range ? Number(range[3] ?? range[2]) : Infinity
  const fits = all.filter(hit => hit.q === rule.q && matches(hit.path) && hit.line >= from && hit.line <= to && (!rule.text || hit.text.includes(rule.text)) && !(rule.unsorted && hit.as))
  const mine = fits.filter(hit => (hit.repo ?? '') === (rule.repo ?? ''))
  for (const hit of mine) Object.assign(hit, { as: rule.as, label: rule.label, reason: rule.reason })
  return { count: mine.length, elsewhere: mine.length ? [] : [...new Set(fits.map(hit => hit.repo ?? ''))] }
}
