// What was hidden once stays hidden: in another line, in another version of the file, and when the settings that gave the value away are gone or hold another one by now.
// The ledger holds none of these values. It holds the words around them, and the versions that were recorded still hold the rest. Whatever is read here stays in memory.
import { isEnvFile } from './files.mjs'
import { kindOf } from './kinds.mjs'
import { HIDDEN, hiddenRanges, isPeculiar, recallPart, secretsIn, spansOf, wholePart } from './mask.mjs'
import { letters } from './outline.mjs'
import { isAlive } from './place.mjs'
import { isSecret, looksMade } from './secrets.mjs'
import { finder } from './spans.mjs'

// The lines of a quoted change, each with its sign and its number in the version that held it. A long change is quoted in part, and that part may begin below the names of the file.
const names = /^(?:diff --git |index [0-9a-f]|--- (?:"?a\/|\/dev\/null)|\+\+\+ (?:"?b\/|\/dev\/null)|(?:new|deleted|old) (?:file )?mode |(?:dis)?similarity index |(?:rename|copy) (?:from|to) )/
export function linesOfChange(excerpt) {
  const lines = []
  let old = 0, now = 0, isInside = false
  for (const row of excerpt.split('\n')) {
    const head = /^@@ -(\d+)\S* \+(\d+)/.exec(row)
    if (head) { [old, now, isInside] = [Number(head[1]), Number(head[2]), true]; continue }
    if (row.startsWith('\\ ') || (!isInside && names.test(row))) continue
    const sign = /^[+-]/.exec(row)?.[0] ?? ' '
    lines.push({ sign, text: row.slice(1), ...(old && sign !== '+' && { old: old++ }), ...(now && sign !== '-' && { now: now++ }) })
  }
  return lines
}

// The files of which a recorded line hides something. Of each such line: its words, its number at that time, and the one it has today where that is sure. "shown" are all recorded lines of the file.
// "versions" are those that held it. Where the number in such a version is known, that is the line itself.
export function marksOf({ ledger, hits, places }) {
  const files = new Map(), commits = new Map(ledger.scans.map(scan => [scan.id, scan.commit]))
  const put = (repo = '', path, today, rows) => {
    const key = JSON.stringify([repo, path])
    if (!files.has(key)) files.set(key, { repo, path, today: new Set(), marks: [], shown: [] })
    files.get(key).today.add(today)
    for (const { text, ...mark } of rows) { files.get(key).shown.push(text); if (text.includes(HIDDEN)) files.get(key).marks.push({ line: text.trim(), ...mark }) }
  }
  for (const item of ledger.evidence) {
    if (!item.excerpt || !item.path || kindOf(item).own) continue
    const { commit, path, encoding } = item, place = places.get(item.id), name = item.named ?? path, start = isAlive(place?.state) && place.lines?.[0]
    put(item.repo, name, place?.path ?? name, item.kind === 'commit'
      ? linesOfChange(item.excerpt).map(({ text, sign, old, now }) => ({ text, n: now, versions: [...(sign !== '-' ? [{ commit, path, encoding, n: now }] : []), ...(sign !== '+' ? [{ commit: commit + '^1', path, encoding, n: old }] : [])] }))
      : item.excerpt.split('\n').map((text, k) => ({ text, n: item.lines[0] + k, ...(start && { today: start + k }), versions: commit ? [{ commit, path, encoding, n: item.lines[0] + k }] : [] })))
  }
  // Most hits tell whether their file was the one of the last commit. For the others that version is worth a try.
  for (const hit of hits) put(hit.repo, hit.path, hit.path, [{ text: hit.text, n: hit.line, versions: typeof hit.committed === 'string' ? [{ commit: hit.committed, path: hit.path, n: hit.line }] : hit.by.flatMap(id => commits.get(id) ? [{ commit: commits.get(id), path: hit.path, ...(hit.committed && { n: hit.line }) }] : []) }])
  for (const [key, { marks }] of files) if (!marks.length) files.delete(key)
  return files
}
// A mark with a version in which its number is known needs no guess.
const isSure = ({ versions }) => versions.some(({ n }) => n)

// Reads one recorded line in a row: what stands behind its marks, as [from, to], or null when the row says something else. What was cut off is no hidden value.
export function reader(line) {
  const fits = recallPart(line), whole = wholePart(line), first = line.startsWith('…') ? 1 : 0, last = line.endsWith('…') ? -1 : undefined
  return { lead: whole.split(HIDDEN)[0], isWeak: letters(whole.replaceAll(HIDDEN, '')) < 3, ranges: row => fits(row) ? (hiddenRanges(row, whole) ?? []).slice(first, last) : null }
}
const TOKEN = /^[^\s"'`<>()[\]{}|,;:]+/, isOne = value => looksMade(value) && TOKEN.exec(value)?.[0] === value
// The rows that read like one of these lines: [line, row, from, to]. Hardly a word beside the mark, as in a list of keys, fits many rows. There the value has to look like one.
export function recalled(rows, lines, isWanted) {
  const found = [], readers = new Map([...new Set(lines)].map(line => [line, reader(line)])), byLead = Map.groupBy(readers, ([, { lead }]) => lead), sizes = [...new Set([...byLead.keys()].map(lead => lead.length))]
  // Thousands of rows may meet thousands of lines. Only those that begin alike are compared.
  for (const [i, text] of rows.entries()) {
    const row = text.trim(), indent = text.indexOf(row)
    if (row) for (const size of sizes) for (const [line, { ranges, isWeak }] of (row.length >= size && byLead.get(row.slice(0, size))) || []) for (const [from, to] of ranges(row) ?? []) {
      const value = row.slice(from, to), next = row[to] ?? ''
      // A variable may have taken the place of the value, and a value ends with its quotation mark.
      if (isSecret(3, value) && !(/["'`]/.test(next) && value.includes(next)) && (isWeak ? isOne(value) : isWanted(value, line, i + 1))) found.push([line, i, indent + from, indent + to])
    }
  }
  return found
}

// A number in a name may be another one by now: a5, a6. The length stays the same.
const flat = text => text.replace(/\d/g, '0')
// The words before each hidden value of these lines, with the signs that may stand behind it. Where the same words stand again, there is a value again.
export function contextsOf(lines) {
  const found = new Map()
  for (const line of new Set(lines)) {
    const parts = line.replace(/^…/, '').split(HIDDEN)
    for (const [k, part] of parts.slice(0, -1).entries()) { const left = flat(part.slice(-20).trimStart()); if (letters(left) >= 2) found.set(left, (found.get(left) ?? new Set()).add(parts[k + 1][0] ?? '')) }
  }
  return found
}
export function between(contexts) {
  const find = finder(contexts)
  return row => {
    const found = [], words = contexts.size ? flat(row) : ''
    for (let at = 0; at < words.length; at++) {
      const left = find(words, at), from = at + left?.length
      if (left) for (const next of contexts.get(left)) {
        const end = next && next !== '…' ? row.indexOf(next, from) : next ? -1 : row.length, to = end < 0 ? from + /^(?:(["'`]).*?\1|[^\s"'`,;()[\]{}<>]*)/.exec(row.slice(from, from + 500))[0].length : end
        const [, open = '', value] = /^(\s*["'`])(.*)["'`]\s*$/.exec(row.slice(from, to)) ?? [, '', row.slice(from, to)], start = from + open.length
        if (isPeculiar(value.trim()) && isSecret(3, value.trim())) { found.push([start, start + value.length]); break }
      }
    }
    return found
  }
}

// The values themselves, as far as anybody still holds them. "read" gives the rows of one version of a file, once for each encoding that may be meant, and those of today where no commit is named.
// "newer" gives the rows of files that came since then.
export function valuesOf(files, read, newer) {
  const values = new Set(), lost = [], NEAR = 30
  const keep = text => { for (const one of [text, text.trim().split(/\s/)[0], ...spansOf(text, { path: 'a.txt' })]) if (isPeculiar(one) && isSecret(3, one)) values.add(one) }
  const versionsOf = marks => new Map(marks.flatMap(({ versions }) => versions).map(version => [version.commit, version])).values()
  for (const { repo, path, today, marks, shown } of files) {
    // An environment file is hidden as a whole, and most of it is no secret.
    if (isEnvFile(path)) { for (const version of versionsOf(marks)) for (const rows of read(repo, version)) for (const value of secretsIn(rows)) values.add(value); continue }
    const readers = new Map(marks.map(({ line }) => [line, reader(line)]))
    // The line itself, in the version that was recorded, tells for sure.
    let left = marks.filter(({ line, versions }) => !versions.some(version => version.n && read(repo, version).some(rows => {
      const row = (rows[version.n - 1] ?? '').trim(), ranges = readers.get(line).ranges(row)
      for (const range of ranges ?? []) keep(row.slice(...range))
      return ranges
    })))
    // Without it, a line that reads the same has to do.
    const learn = rows => { const seen = new Set(); if (left.length) for (const [line, i, from, to] of recalled(rows, left.map(({ line }) => line), isPeculiar)) { keep(rows[i].slice(from, to)); seen.add(line) } left = left.filter(({ line }) => !seen.has(line)) }
    for (const version of versionsOf(left)) read(repo, version).forEach(learn)
    const present = left.length ? [...today].flatMap(name => read(repo, { path: name })) : []
    present.forEach(learn)
    // Nobody holds the line any more, so it was edited before anybody committed it. Close to its place the same words, or the same beginning, still lead to the value. What the ledger itself shows is none.
    const open = left.length ? shown.join('\n') : ''
    left = left.filter(({ line, n }) => {
      const inside = between(contextsOf([line])), start = line.split(HIDDEN)[0], found = !n ? [] : present.flatMap(rows => rows.slice(Math.max(0, n - 1 - NEAR), n + NEAR)).flatMap(text => {
        const row = text.trim(), token = flat(row).startsWith(flat(start)) && TOKEN.exec(row.slice(start.length))?.[0]
        return [...inside(row).map(range => row.slice(...range)), ...(token && looksMade(token) ? [token] : [])]
      }).filter(value => !open.includes(value))
      found.forEach(keep)
      return !found.length
    })
    if (left.length) lost.push({ repo, path, marks: left })
  }
  // The file may have another name by now, or the line went to a new one.
  for (const [repo, gone] of Map.groupBy(lost, ({ repo }) => repo)) {
    const marks = gone.flatMap(({ marks }) => marks).filter(({ line }) => !reader(line).isWeak), lines = marks.map(({ line }) => line)
    if (marks.length) for (const rows of newer(repo, gone.map(({ path }) => path), [...versionsOf(marks)].map(({ commit }) => commit))) for (const [, i, from, to] of recalled(rows, lines, isPeculiar)) keep(rows[i].slice(from, to))
  }
  return values
}

// Hide every value of these files wherever else it stands in them. A plain word may also be a part of the program, so it is hidden only where it is all that stands between two quotation marks.
function everywhere(files) {
  const words = new Map()
  for (const value of new Set(files.flatMap(file => file.secrets()))) if (value.trim()) { if (isPeculiar(value)) words.set(value, 0); else for (const mark of ['"', "'", '`']) words.set(mark + value + mark, 1) }
  const find = finder(words)
  if (words.size) for (const file of files) for (const [i, row] of file.rows.entries()) {
    const found = []
    for (let at = 0; at < row.length;) { const word = find(row, at), inner = words.get(word); if (word) { found.push([at + inner, at + word.length - inner]); at += word.length - inner } else at++ }
    file.cover(i, found)
  }
}

// What the ledger hides in a file, and what one of its two versions hides, is hidden in both. There may be no earlier version. "marks" are the recorded lines of the file.
export function stayHidden(before, now, marks) {
  // A line that still reads the same in its own place is the recorded one, also when its value is a plain word and nothing else tells any more that it is a secret.
  const numbers = new Map()
  for (const { line, n, today } of marks.filter(mark => !isSure(mark))) numbers.set(line, (numbers.get(line) ?? new Set()).add(today ?? n))
  for (const [, i, from, to] of recalled(now.rows, numbers.keys(), (_, line, at) => numbers.get(line).has(at))) now.cover(i, [[from, to]])
  // So is a line that did not change.
  const same = new Map(before?.rows.flatMap((row, i) => before.shown[i] !== row ? [[row, before.shown[i]]] : []))
  now.rows.forEach((row, i) => { if (same.has(row)) now.cover(i, hiddenRanges(row, same.get(row)) ?? [[0, row.length]]) })
  everywhere([before, now].filter(Boolean))
}

// Where one side of a change hides a value, the other side holds one as well, between the same words.
export function acrossChanges(a, b, parts) {
  let isMore = false
  for (const [i, iEnd, j, jEnd] of parts) {
    // Stars that stand in the file itself hide nothing.
    const [gone, came] = [[a, i, iEnd], [b, j, jEnd]].map(([{ rows, shown }, from, to]) => between(contextsOf(shown.slice(from, to).filter((line, k) => line !== rows[from + k]))))
    for (let n = i; n < iEnd; n++) isMore = a.cover(n, came(a.rows[n])) || isMore
    for (let n = j; n < jEnd; n++) isMore = b.cover(n, gone(b.rows[n])) || isMore
  }
  if (isMore) everywhere([a, b])
}
