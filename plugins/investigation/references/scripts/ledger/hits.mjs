// The lines that the searches found, as the ledger keeps them: which line of today is which recorded one, and what was decided about it.
import { need, settle } from './files.mjs'
import { HIDDEN } from './mask.mjs'
import { homesIn, isComparable, isSameHome } from './outline.mjs'
import { kindOfChange } from './place.mjs'
import { isUntouched, toMatcher } from './scan.mjs'

// The words are the same, but the line left its comment, or it stands in another function, section or entry, or under another condition. What somebody decided about it may rest on that. No list of names is complete, so what stands above the line counts as well.
export const isElsewhere = (old, now) => old.scope !== undefined && (Boolean(old.comment) !== Boolean(now.comment) || (isComparable(old.scope, now.scope) && (!isSameHome(old.home, now.home) || old.scope !== now.scope)))
export const isInPlace = (hit, row) => hit.scope !== undefined && hit.scope === row.scope && isSameHome(hit.home, row.home)
// What is shown of a line. Of a long one that is a part, and the mark speaks for all of it.
const shownOf = hit => hit.mark ?? hit.text
// All words of the line are in the ledger. Stars without a seal stood in the file itself, unless an older version of the plugin recorded them.
export const isWhole = hit => !hit.mark && (!hit.text.includes(HIDDEN) || (hit.seal === undefined && isComparable(hit.file, hit.file)))

// Whether a line of today is the recorded one, and whether its file is still the one of that time. The ledger holds what was shown, and a seal for what was not.
// `commitOf` names the version in which a line was recorded. Several searches may have found it, and the last one brought it up to date.
export const commitsOf = scans => { const commits = new Map(scans.map(scan => [scan.id, scan.commit])); return hit => commits.get(hit.by.at(-1)) }
export function pastOf({ memory, repo, commitOf = () => undefined } = {}) {
  const seen = new Map(), rawOf = row => row.raw ?? row.text, saying = (item, text) => 'words ' + settle(item.path, text)
  // An older version of the plugin made other digests. Then only the version itself tells.
  const isUnchanged = hit => { const commit = commitOf(hit), key = commit + ':' + hit.path; if (!seen.has(key)) seen.set(key, Boolean(repo && commit) && isUntouched(repo, commit, hit.path)); return seen.get(key) }
  // What tells a line apart: its words, or their seal. Where nobody can read the seal, only what it looks like.
  const keyOf = hit => isWhole(hit) ? saying(hit, hit.text) : memory?.isMine(hit.seal) ? 'seal ' + hit.seal : null, look = hit => 'look ' + shownOf(hit)
  // Undefined when the line looks the same, and nobody can tell what is hidden in it, also in the part that was cut off.
  const isSame = (hit, row) => {
    const key = keyOf(hit)
    if (key) return key === saying(row, rawOf(row)) || (Boolean(hit.seal) && key === 'seal ' + memory.seal(rawOf(row)))
    return shownOf(hit) !== shownOf(row) ? false : hit.text.includes(HIDDEN) || hit.veil ? undefined : true
  }
  return {
    isUnchanged, isSame,
    // The digest knows nothing of hidden values, but they move no line.
    isStill: (hit, row) => isComparable(hit.file, row.file) ? hit.file === row.file : isUnchanged(hit),
    // Those of many recorded lines that may be this one, without asking each of them
    index(hits) {
      const byKey = Map.groupBy(hits, hit => keyOf(hit) ?? look(hit)), of = key => byKey.get(key) ?? []
      return row => [...of(saying(row, rawOf(row))), ...(memory ? of('seal ' + memory.seal(rawOf(row))) : []), ...of(look(row))]
    },
    // What is different in the file of a line, in the words of kindOfChange, or "old" where an older version of the plugin made other digests
    kindOf(hit, row) {
      if (!isComparable(hit.file, row.file)) return isUnchanged(hit) ? false : 'old'
      // Without a seal there was nothing hidden in the file.
      const isKept = hit.veil === undefined || memory?.isMine(hit.veil) ? hit.veil === row.veil : undefined
      return kindOfChange({ rest: hit.code, whole: hit.file }, { rest: row.code, whole: row.file }, isKept)
    }
  }
}

// Which recorded line is each line of today? A Map from the one to the other, and the lines for which that is a guess among equal ones.
// As long as a file is the one of that time, the numbers tell. In another one the words do, and among equal lines those under the same lines, in their order.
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
    // First those under the same lines, and then those that only got another condition.
    const homeOf = homesIn([...old, ...now].map(({ home }) => home))
    for (const key of [item => [homeOf(item.home), item.scope].join(), item => homeOf(item.home)]) for (const mine of Map.groupBy(freeRows(now), key).values()) {
      const there = freeHits(old).filter(hit => key(hit) === key(mine[0])), isMixed = new Set(there.map(hit => JSON.stringify([hit.as, hit.label, hit.reason]))).size > 1
      if (!there.length) continue
      // Once the number of equal lines in one place is another one, nobody can say which of them is new, or which went away.
      if (there.length !== mine.length && (mine.length > there.length || isMixed)) for (const row of mine) unclear.add(row)
      assign(there, mine)
    }
    // Under other lines only the single one of its kind is surely the same. Of several, one may have gone and another one may have come.
    if (old.length === 1 && now.length === 1) assign(freeHits(old), freeRows(now))
  }
  for (const [path, found] of Map.groupBy(rows, row => row.path)) {
    const still = new Map(), moved = [], rowAt = new Map(found.map(row => [row.line, row])), isOther = hit => rowAt.has(hit.line) && past.isSame(hit, rowAt.get(hit.line)) === false
    // An older version of the plugin made other marks, and without a commit nobody can read that file again. When every line still stands where it stood, the numbers tell.
    const own = (byPath.get(path) ?? []).filter(isMine)
    if (own.length && own.length === found.length && !isComparable(own[0].file, found[0].file) && !past.isUnchanged(own[0]) && own.every(hit => rowAt.has(hit.line) && shownOf(hit) === shownOf(rowAt.get(hit.line)) && !isOther(hit))) { for (const hit of own) pair(rowAt.get(hit.line), hit); continue }
    // The number of a line tells as long as its file is the one of that time. Of two hits with one number, the one that reads like the line is meant.
    for (const hit of byPath.get(path) ?? []) if (!past.isStill(hit, found[0]) || (!isComparable(hit.file, found[0].file) && isOther(hit))) moved.push(hit); else if (!still.has(hit.line) || isOther(still.get(hit.line))) still.set(hit.line, hit)
    for (const row of found) if (still.has(row.line)) pair(row, still.get(row.line))
    if (!moved.length) continue
    const like = past.index(moved)
    for (const now of Map.groupBy(freeRows(found), row => settle(row.path, row.raw ?? row.text)).values()) place(freeHits(like(now[0])).filter(hit => past.isSame(hit, now[0])), now)
    // Where nobody can tell, only the list of the same search says something by its order.
    for (const now of Map.groupBy(freeRows(found), shownOf).values()) {
      const maybe = freeHits(like(now[0])).filter(hit => past.isSame(hit, now[0]) === undefined)
      place(maybe.filter(isMine), now)
      // Another search may have met another line that looks the same. The single one in its place is taken for it.
      for (const row of freeRows(now)) { const there = freeHits(maybe).filter(hit => isInPlace(hit, row)); if (there.length === 1 && freeRows(now).filter(other => isInPlace(there[0], other)).length === 1) pair(row, there[0]) }
    }
  }
  return { pairs, unclear }
}

// A line that moved keeps its verdict. A new line starts unsorted, and so does one that nobody can recognize for sure. `since` counts the requests for a review so far: whoever approved something before has not seen that line there.
// "drift" tells which files other searches had seen in another state, because their hits are brought up to date here.
export function mergeHits(all, q, id, repoName, found, past = pastOf(), since = 0) {
  const earlier = all.filter(hit => hit.q === q && (hit.repo ?? '') === (repoName ?? '')), drift = []
  const { pairs, unclear } = align(earlier, found, past, hit => hit.by.includes(id)), kinds = new Map([...pairs].map(([item, old]) => [item, past.kindOf(old, item)]))
  for (const hit of all) hit.by = hit.by.filter(name => name !== id)
  let added = 0
  for (const item of found) {
    const old = pairs.get(item)
    // The value behind the stars is another one by now. The other searches saw the line as it was, and their claims have to hear of that.
    if (!old || (old.by.length && past.isSame(old, item) === false)) { all.push({ q, ...(repoName && { repo: repoName }), ...item, by: [id], as: null, ...(since && { since }) }); added++; continue }
    const kind = kinds.get(item)
    // What was ruled out was ruled out because of its place. When the program in its file is another one, or nobody can tell, somebody has to judge again.
    const again = old.as && (unclear.has(item) || past.isSame(old, item) === false || isElsewhere(old, item) || (old.as !== 'in' && item.code !== undefined && /code|hidden|old/.test(kind)))
    if (kind) for (const other of old.by) drift.push([other, item.path, { file: old.file, code: old.code, ...(old.veil && { veil: old.veil }) }])
    // Another search cuts a long line at another place, and by now more of it may be hidden. What a reviewer has seen stays as it was.
    const { text, mark } = shownOf(old) === shownOf(item) || (old.mark && isComparable(old.file, old.file) && past.isSame(old, item)) ? old : item
    old.by.push(id)
    for (const key of ['mark', 'comment', 'seal', 'veil']) delete old[key]
    Object.assign(old, { line: item.line, text, ...(mark && { mark }), ...(item.seal && { seal: item.seal }), ...(item.veil && { veil: item.veil }), ...(item.scope !== undefined && { scope: item.scope }), ...(item.home !== undefined && { home: item.home }), ...(item.file !== undefined && { file: item.file, code: item.code }), ...(item.comment && { comment: true }) })
    if (again) { delete old.label; delete old.reason; Object.assign(old, { as: null, ...(since && { since }) }); added++ }
  }
  const kept = all.filter(hit => hit.by.length)
  kept.sort((a, b) => a.q.localeCompare(b.q) || (a.repo ?? '').localeCompare(b.repo ?? '') || a.path.localeCompare(b.path) || a.line - b.line)
  return { hits: kept, added, drift }
}

// Hits of a copy are sorted under the name of that copy. `elsewhere` tells where the same rule would have found some.
export function sortHits(all, rule) {
  const range = /^(.+?):(\d+)(?:-(\d+))?$/.exec(rule.match)
  const matches = toMatcher(range ? range[1] : rule.match)
  const from = range ? Number(range[2]) : 1, to = range ? Number(range[3] ?? range[2]) : Infinity
  const fits = all.filter(hit => hit.q === rule.q && matches(hit.path) && hit.line >= from && hit.line <= to && (!rule.text || hit.text.includes(rule.text)) && !(rule.unsorted && hit.as))
  const mine = fits.filter(hit => (hit.repo ?? '') === (rule.repo ?? '')), older = mine.find(hit => hit.file !== mine[0].file)
  // Two searches saw two versions of the file, and one number stands for a line in each of them.
  need(!range || !older, `this number stands for two lines, because the file changed between ${mine[0]?.by[0]} and ${older?.by[0]}. Add the older search again, and then sort`)
  for (const hit of mine) Object.assign(hit, { as: rule.as, label: rule.label, reason: rule.reason })
  return { count: mine.length, elsewhere: mine.length ? [] : [...new Set(fits.map(hit => hit.repo ?? ''))] }
}
