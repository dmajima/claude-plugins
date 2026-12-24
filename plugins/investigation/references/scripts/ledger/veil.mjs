// What was hidden once stays hidden: in another line, in another version of the file, and when the settings that gave the value away are gone or hold another one by now.
// The ledger holds none of these values. It holds the words around them, and their sources may still tell the rest. Whatever is read here stays in memory.
import { kindOf } from './kinds.mjs'
import { HIDDEN, hiddenRanges, isPeculiar, recallPart } from './mask.mjs'
import { letters } from './outline.mjs'
import { isAlive } from './place.mjs'
import { isSecret, looksMade } from './secrets.mjs'
import { finder } from './spans.mjs'

// Every recorded line that hides something, by repository and file: its words, its number at that time, and the one it has today where that is sure. `sources` are the versions that held it.
export function marksOf({ ledger, hits, places }) {
  const files = new Map(), commits = new Map(ledger.scans.map(scan => [scan.id, scan.commit]))
  const put = (repo = '', path, today, sources, rows) => {
    const key = JSON.stringify([repo, path]), marks = rows.filter(({ text }) => text.includes(HIDDEN))
    if (!marks.length) return
    if (!files.has(key)) files.set(key, { repo, path, today: new Set(), sources: new Map(), marks: [] })
    const file = files.get(key)
    file.today.add(today)
    for (const source of sources) if (source.commit) file.sources.set(source.commit + ':' + source.path, source)
    file.marks.push(...marks)
  }
  for (const item of ledger.evidence) {
    if (!item.excerpt?.includes(HIDDEN) || !item.path || kindOf(item).own) continue
    const place = places.get(item.id), name = item.named ?? item.path, { encoding } = item, start = isAlive(place?.state) && place.lines ? place.lines[0] : null
    // A quoted change shows each line with its sign, below the names of the file and the first "@@".
    const isPatch = item.kind === 'commit', all = item.excerpt.split('\n'), rows = isPatch ? all.slice(all.findIndex(row => row.startsWith('@@')) + 1).map(row => row.slice(1)) : all
    put(item.repo, name, place?.path ?? name, isPatch ? [{ commit: item.commit, path: item.path, encoding }, { commit: item.commit + '^1', path: item.path, encoding }, { commit: item.seen, path: name, encoding }] : [{ commit: item.commit, path: item.path, encoding }],
      rows.map((text, k) => ({ text, ...(item.lines && { n: item.lines[0] + k }), ...(start && { today: start + k }) })))
  }
  for (const hit of hits) if (hit.text.includes(HIDDEN)) put(hit.repo, hit.path, hit.path, hit.by.map(id => ({ commit: commits.get(id), path: hit.path })), [{ text: hit.text, n: hit.line }])
  return files
}

const TOKEN = /^[^\s"'`<>()[\]{}|,;:]+/, isOne = value => looksMade(value) && TOKEN.exec(value)?.[0] === value
// Where the hidden values of these recorded lines stand in a version of the file: for each line that was found again, [row, from, to].
// A plain word counts in its own place only. Hardly a word beside the mark, as in a list of keys, fits many lines, and there the value has to look like one.
export function recalled(rows, marks, numberOf = () => null) {
  const found = new Map(), trimmed = rows.map(row => row.trim())
  for (const [line, same] of Map.groupBy(marks, ({ text }) => text.trim())) {
    const fits = recallPart(line), whole = line.replace(/^…/, HIDDEN).replace(/…$/, HIDDEN), parts = whole.split(HIDDEN), isWeak = letters(parts.join('')) < 3, numbers = new Set(same.map(numberOf))
    const [first, end] = [line.startsWith('…') ? 1 : 0, parts.length - 1 - (line.endsWith('…') ? 1 : 0)], places = []
    trimmed.forEach((row, i) => {
      if (!row || !fits(row)) return
      const indent = rows[i].indexOf(row), isHome = numbers.has(i + 1)
      for (const [from, to] of (hiddenRanges(row, whole) ?? []).slice(first, end).filter(([from, to], k) => {
        const value = row.slice(from, to), mark = /^["'`]/.exec(parts[first + k + 1])?.[0]
        // A variable may have taken the place of the value, and a value ends with its quotation mark.
        return isSecret(3, value) && !(mark && value.includes(mark)) && (isHome || (isWeak ? isOne : isPeculiar)(value))
      })) places.push([i, indent + from, indent + to])
    })
    if (places.length) found.set(line, places)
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
export function between(contexts, isSuspect = looksMade) {
  const find = finder(contexts)
  return row => {
    const found = [], words = contexts.size ? flat(row) : ''
    for (let at = 0; at < words.length; at++) {
      const left = find(words, at), from = at + left?.length
      if (left) for (const next of contexts.get(left)) {
        const end = next && next !== '…' ? row.indexOf(next, from) : next ? -1 : row.length, to = end < 0 ? from + /^(?:(["'`]).*?\1|[^\s"'`,;()[\]{}<>]*)/.exec(row.slice(from, from + 500))[0].length : end
        const [, open = '', value] = /^(\s*["'`])(.*)["'`]\s*$/.exec(row.slice(from, to)) ?? [, '', row.slice(from, to)], start = from + open.length
        if (isSuspect(value.trim()) && isSecret(3, value.trim())) { found.push([start, start + value.length]); break }
      }
    }
    return found
  }
}

// The values themselves, as far as the sources still hold them. `rowsOf` reads one version of a file, or nothing. The version of today comes first, because it needs no process.
export function valuesOf(files, rowsOf) {
  const values = new Set(), learn = (rows, marks) => {
    const found = recalled(rows, marks, ({ n, today }) => today ?? n), inside = between(contextsOf(marks.map(({ text }) => text)))
    // Somebody may have written a remark behind the value since then.
    for (const places of found.values()) for (const [i, from, to] of places) { const value = rows[i].slice(from, to); for (const one of [value, value.split(/\s/)[0]]) if (isPeculiar(one)) values.add(one) }
    for (const row of rows) for (const [from, to] of inside(row)) { const value = row.slice(from, to).split(/\s/)[0]; if (looksMade(value)) values.add(value) }
    return marks.filter(({ text }) => !found.has(text.trim()))
  }
  for (const file of files) {
    let left = file.marks
    for (const path of file.today) left = learn(rowsOf(file.repo, { path }), left)
    for (const source of file.sources.values()) if (left.length) left = learn(rowsOf(file.repo, source), left)
    // Nobody holds the line any more, so it was edited before anybody committed it. Close to its place, a line that begins alike holds the value where it was.
    for (const { text, n } of left) if (n) for (const path of file.today) for (const row of rowsOf(file.repo, { path }).slice(Math.max(0, n - 31), n + 30)) {
      const start = text.trim().split(HIDDEN)[0], line = row.trim(), value = flat(line).startsWith(flat(start)) && TOKEN.exec(line.slice(start.length))?.[0]
      if (value && looksMade(value)) values.add(value)
    }
  }
  return values
}

// Hide every value of these files wherever else it stands in them. A plain word may also be a part of the program, so it is hidden only where it is all that stands between two quotation marks.
export function everywhere(files) {
  const words = new Map()
  for (const value of new Set(files.flatMap(file => file.secrets()))) if (value.trim()) { if (isPeculiar(value)) words.set(value, 0); else for (const mark of ['"', "'", '`']) words.set(mark + value + mark, 1) }
  const find = finder(words)
  if (words.size) for (const file of files) for (const [i, row] of file.rows.entries()) {
    const found = []
    for (let at = 0; at < row.length;) { const word = find(row, at), inner = words.get(word); if (word) { found.push([at + inner, at + word.length - inner]); at += word.length - inner } else at++ }
    file.cover(i, found)
  }
}

// `marks` are the recorded lines of the file, `files` its versions, each with the number that a mark has there.
export function stayHidden(files, marks) {
  const inside = between(contextsOf(marks.map(({ text }) => text)))
  for (const { file, numberOf } of files) {
    for (const places of recalled(file.rows, marks, numberOf).values()) for (const [i, ...range] of places) file.cover(i, [range])
    if (marks.length) for (const [i, row] of file.rows.entries()) file.cover(i, inside(row))
  }
  everywhere(files.map(({ file }) => file))
}

// Where one side of a change hides a value, the other side holds one as well, between the same words. So close to it a long word is one, too.
export function acrossChanges(a, b, parts) {
  let isMore = false
  for (const [i, iEnd, j, jEnd] of parts) {
    const [gone, came] = [between(contextsOf(a.shown.slice(i, iEnd)), isPeculiar), between(contextsOf(b.shown.slice(j, jEnd)), isPeculiar)]
    for (let n = i; n < iEnd; n++) isMore = a.cover(n, came(a.rows[n])) || isMore
    for (let n = j; n < jEnd; n++) isMore = b.cover(n, gone(b.rows[n])) || isMore
  }
  if (isMore) everywhere([a, b])
}
