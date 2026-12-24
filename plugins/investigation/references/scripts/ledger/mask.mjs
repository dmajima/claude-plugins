// Hide secrets in a text. secrets.mjs judges names and values, spans.mjs knows where the two stand together.
import { readFileSync, statSync } from 'node:fs'
import { decode, hideValues, isEnvFile } from './files.mjs'
import { isSecret, isWords, looksMade, secrecy } from './secrets.mjs'
import { findSpans, isTable, speaksSecret } from './spans.mjs'
export { isTable, speaksSecret as hasSecret }

export const HIDDEN = '****'
export const spansOf = (text, options) => findSpans(text, options).map(([start, end]) => text.slice(start, end))

// Line breaks survive, so line numbers still match the original.
export function mask(text, options = {}) {
  let result = '', position = 0
  for (const [start, end] of findSpans(text, options)) {
    result += text.slice(position, start) + text.slice(start, end).split('\n').map(part => part.trim() ? HIDDEN : part).join('\n')
    position = end
  }
  return result + text.slice(position)
}

// A patch puts a sign before every line and repeats a line of the file after "@@". What a value is, the whole file knows best: the heading of a table or
// the key above a block may stand far from the change. So take each line from the file `before` or `after`, where the secrets of all of it are hidden.
// Where these are not at hand, look at the lines of the patch without their signs, once as they were and once as they became, because a name on one line
// may belong to an old and a new value below it.
export function maskPatch(patch, { path, known, before, after, tied, head: heading }) {
  const veil = (text, options) => mask(isEnvFile(path) ? hideValues(text) : text, { path, known, tied, ...options }).split('\n')
  let inside = false, old = 0, now = 0
  const rows = patch.split('\n').map(line => {
    const head = /^@@ (?:-(\d+)\S* \+(\d+)\S* )?.*?@@ ?/.exec(line)
    if (head) { inside = true; [old, now] = [Number(head[1]), Number(head[2])] }
    const sign = head ? head[0] : inside && /^[ +-]/.test(line) ? line[0] : inside ? '' : line, mine = inside && !head
    return { sign, body: line.slice(sign.length), ...(head && { above: old }), ...(mine && /^[ -]/.test(line) && { old: old++ }), ...(mine && /^[ +]/.test(line) && { now: now++ }) }
  })
  const shown = rows.map(({ body }) => body)
  for (const other of ['+', '-']) {
    const mine = rows.flatMap(({ sign }, i) => sign === other ? [] : [i])
    veil(mine.map(i => rows[i].body).join('\n'), { head: heading }).forEach((line, k) => { if (rows[mine[k]].sign !== ' ' || line !== rows[mine[k]].body) shown[mine[k]] = line })
  }
  const found = new Map()
  for (const [text, side] of [[before, 'old'], [after, 'now']]) {
    if (typeof text !== 'string') continue
    const whole = text.split('\n'), veiled = veil(text)
    rows.forEach((row, i) => { const n = row[side] - 1; if (n >= 0 && whole[n] === row.body && (!found.has(i) || found.get(i) === row.body)) found.set(i, veiled[n]) })
    // Behind "@@" Git repeats a line from above, cut off after 80 letters.
    if (side === 'old') rows.forEach(({ above, body }, i) => { if (above && body) for (let n = above - 2; n >= 0; n--) if (whole[n].startsWith(body)) { if (veiled[n] !== whole[n]) found.set(i, veiled[n].slice(0, 80)); break } })
  }
  return rows.map(({ sign }, i) => sign + (found.get(i) ?? shown[i])).join('\n')
}

// Quotations are stored with their secrets hidden. Compare them with the untouched source,
// so that a new masking rule or a missing .env file does not look like a change.
export function recall(recorded) {
  const parts = recorded.split(HIDDEN)
  if (parts.length === 1) return text => text === recorded
  return text => {
    if (!text.startsWith(parts[0])) return false
    let at = parts[0].length
    for (const part of parts.slice(1, -1)) {
      const found = text.indexOf(part, at)
      if (found < 0) return false
      at = found + part.length
    }
    return text.length - at >= parts.at(-1).length && text.endsWith(parts.at(-1))
  }
}

// What stands behind each "****" of a line, or null when the two do not belong together.
export function hiddenRanges(line, shown) {
  const parts = shown.split(HIDDEN), found = []
  let at = parts[0].length
  for (const [k, part] of parts.slice(1).entries()) {
    // The last words end the line. The value before them may hold the same words.
    const end = k < parts.length - 2 ? line.indexOf(part, at) : line.endsWith(part) ? line.length - part.length : -1
    if (end < at) return null
    found.push([at, end])
    at = end + part.length
  }
  return found
}
export const hiddenParts = (line, shown) => (hiddenRanges(line, shown) ?? []).map(([from, to]) => line.slice(from, to))

// A long line is stored in part, with "…" where it was cut. What was cut off can be anything, like a hidden value. Earlier versions of the plugin also cut through a mark.
export const wholePart = text => text.replace(/^…(?:\*{1,3}(?!\*))?/, HIDDEN).replace(/(?:(?<!\*)\*{1,3})?…$/, HIDDEN)
export const recallPart = text => recall(wholePart(text))
// The part of a text between two places, or a little more where a mark stands there. The sign beside the mark tells where the value ends.
export function cutOut(text, from, to) {
  const start = [4, 3, 2, 1, 0].find(k => from >= k && text.startsWith(HIDDEN, from - k)), end = [4, 3, 2, 1].find(k => to >= k && text.startsWith(HIDDEN, to - k))
  const [first, last] = [start === undefined || start === 4 ? from : Math.max(0, from - start - 1), end ? to - end + HIDDEN.length + 1 : to]
  return (first > 0 ? '…' : '') + text.slice(first, last) + '…'
}

// A value that nobody writes by chance, so meeting it again means the same secret.
export const isPeculiar = value => looksMade(value) || (value.length >= 12 && /[^\W_]/.test(value) && !isWords(value)) || (value.length >= 16 && /^[A-Za-z]+$/.test(value)) || (value.length >= 6 && /[A-Za-z]\d|\d[A-Za-z]/.test(value) && !/^[A-Za-z]+\d$/.test(value))

// A long mixture of capitals, small letters and digits is a secret, whatever stands beside it.
export const isMixture = value => value.length >= 12 && !value.includes('://') && looksMade(value) && [/[a-z]/, /[A-Z]/, /\d/].every(kind => kind.test(value))

// The values of one line that count as secrets wherever they stand: those that belong to a name, and those that nobody writes by hand. A word that merely stands beside a name may be anything.
// `shown` is the line with everything hidden, `tied` the one with only what belongs to a name. The rest of a file can keep a rule from seeing a line, so it is looked at alone as well.
export const valuesIn = (path, raw, shown, tied) => isEnvFile(path) ? [...secretsIn([raw])] : raw === shown ? [] : [...new Set([...hiddenParts(raw, tied).filter(isPeculiar), ...spansOf(raw, { path, tied: true }).filter(isPeculiar), ...hiddenParts(raw, shown).filter(isMixture)])]

// Values from the lines of an environment file, used only to notice them elsewhere. Never printed. Most of what stands there is no secret, such as a region or an address.
export function secretsIn(rows) {
  const values = new Set()
  for (const row of rows) {
    const [, name = '', right = ''] = /^\s*#?\s*(?:export\s+)?([\w.]+)\s*=\s*(.*?)\s*$/.exec(row) ?? [], value = /^(["'])(.*?)\1/.exec(right)?.[2] ?? right.replace(/\s+#.*$/, '')
    // A plain word such as "postgres" says little and would block every mention of the word.
    if (secrecy(name) ? isSecret(3, value) && isPeculiar(value) : isMixture(value)) values.add(value)
    for (const inner of spansOf(right || row, { path: 'a.txt' })) if (looksMade(inner)) values.add(inner)
  }
  return values
}
export function knownSecrets(files) {
  const values = new Set()
  for (const file of files) {
    let content
    try { content = statSync(file).size <= 1024 * 1024 && decode(readFileSync(file))?.text } catch { continue }
    for (const value of secretsIn((content || '').split(/\r?\n/))) values.add(value)
  }
  return [...values]
}
