// Two versions of one file, side by side: what one of them hides, the other one hides as well. What was hidden at any time before is in the memory, see memory.mjs.
import { HIDDEN, isPeculiar } from './mask.mjs'
import { letters } from './outline.mjs'
import { isSecret } from './secrets.mjs'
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

// Hide every value of these files wherever else it stands in them. A plain word may also be a part of the program, so it is hidden only where it is all that stands between two quotation marks.
function everywhere(files) {
  const words = new Map()
  for (const value of new Set(files.flatMap(file => file.values()))) if (value.trim()) { if (isPeculiar(value)) words.set(value, 0); else for (const mark of ['"', "'", '`']) words.set(mark + value + mark, 1) }
  const find = finder(words)
  if (words.size) for (const file of files) for (const [i, row] of file.rows.entries()) {
    const found = []
    for (let at = 0; at < row.length;) { const word = find(row, at), inner = words.get(word); if (word) { found.push([at + inner, at + word.length - inner]); at += word.length - inner } else at++ }
    file.cover(i, found)
  }
}

// A line that did not change is shown in the same way in both versions, also when only one of them tells that something in it is a secret. There may be no earlier version.
export function stayHidden(before, now) {
  for (const [from, to] of before ? [[before, now], [now, before]] : []) {
    const same = new Map(from.rows.flatMap((row, i) => from.ranges[i].length ? [[row, from.ranges[i]]] : []))
    to.rows.forEach((row, i) => { if (same.has(row)) to.cover(i, same.get(row)) })
  }
  everywhere([before, now].filter(Boolean))
}

// Where one side of a change hides a value, the other side holds one as well, between the same words.
export function acrossChanges(a, b, parts) {
  let isMore = false
  for (const [i, iEnd, j, jEnd] of parts) {
    // Stars that stand in the file itself hide nothing.
    const [gone, came] = [[a, i, iEnd], [b, j, jEnd]].map(([{ rows, shown }, from, to]) => between(contextsOf(shown.slice(from, to).filter((line, k) => line !== rows[from + k]))))
    for (let n = i; n < iEnd; n++) isMore = a.cover(n, came(a.rows[n]), { isValue: true }) || isMore
    for (let n = j; n < jEnd; n++) isMore = b.cover(n, gone(b.rows[n]), { isValue: true }) || isMore
  }
  if (isMore) everywhere([a, b])
}
