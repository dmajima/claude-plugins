// Hide secrets in a text. secrets.mjs judges names and values, spans.mjs knows where the two stand together.
import { readFileSync, statSync } from 'node:fs'
import { decode, hideValues, isEnvFile } from './files.mjs'
import { isSecret, isSpelled, isWords, keyword, looksMade, secrecy } from './secrets.mjs'
import { findSpans, isTable, speaksSecret } from './spans.mjs'
export { isTable, speaksSecret as hasSecret }

export const HIDDEN = '****'
export const spansOf = (text, options) => findSpans(text, options).map(([start, end]) => text.slice(start, end))

// Laid over each other, so that every part is hidden once
export function join(ranges) {
  const found = []
  for (const [from, to] of ranges.toSorted((a, b) => a[0] - b[0])) if (found.length && from <= found.at(-1)[1]) found.at(-1)[1] = Math.max(found.at(-1)[1], to); else found.push([from, to])
  return found
}
export function cover(text, ranges) {
  let at = 0, result = ''
  for (const [from, to] of join(ranges)) { result += text.slice(at, from) + HIDDEN; at = to }
  return result + text.slice(at)
}
// The lines of a text with their secrets hidden, and where in each line something is hidden. Stars that somebody wrote are no such place.
export function veilRows(text, options = {}) {
  const rows = text.split('\n'), ranges = rows.map(() => [])
  let i = 0, start = 0
  for (const [from, to] of findSpans(text, options)) {
    while (start + rows[i].length < from) start += rows[i++].length + 1
    // Line breaks survive, so line numbers still match the original.
    for (let k = i, at = start; k < rows.length && at < to; at += rows[k++].length + 1) { const a = Math.max(from - at, 0), b = Math.min(to - at, rows[k].length); if (rows[k].slice(a, b).trim()) ranges[k].push([a, b]) }
  }
  return { rows, ranges, shown: rows.map((row, k) => ranges[k].length ? cover(row, ranges[k]) : row) }
}
export const mask = (text, options) => veilRows(text, options).shown.join('\n')

// A patch puts a sign before every line and repeats a line of the file after "@@". What a value is, the whole file knows best: the heading of a table or
// the key above a block may stand far from the change. So take each line from the file `before` or `after`, where the secrets of all of it are hidden.
// Where these are not at hand, look at the lines of the patch without their signs, once as they were and once as they became, because a name on one line
// may belong to an old and a new value below it.
// The result has one entry for each line of the patch, like veilRows.
export function veilPatch(patch, { path, known, before, after, tied, head: heading }) {
  const veil = (text, options) => veilRows(isEnvFile(path) ? hideValues(text) : text, { path, known, tied, ...options })
  let inside = false, old = 0, now = 0
  const rows = patch.split('\n').map(line => {
    const head = /^@@ (?:-(\d+)\S* \+(\d+)\S* )?.*?@@ ?/.exec(line)
    if (head) { inside = true; [old, now] = [Number(head[1]), Number(head[2])] }
    const sign = head ? head[0] : inside && /^[ +-]/.test(line) ? line[0] : inside ? '' : line, mine = inside && !head
    return { sign, body: line.slice(sign.length), ...(head && { above: old }), ...(mine && /^[ -]/.test(line) && { old: old++ }), ...(mine && /^[ +]/.test(line) && { now: now++ }) }
  })
  const shown = rows.map(({ body }) => ({ text: body, ranges: [] }))
  for (const other of ['+', '-']) {
    const mine = rows.flatMap(({ sign }, i) => sign === other ? [] : [i]), side = veil(mine.map(i => rows[i].body).join('\n'), { head: heading })
    side.shown.forEach((text, k) => { if (rows[mine[k]].sign !== ' ' || text !== rows[mine[k]].body) shown[mine[k]] = { text, ranges: side.ranges[k] } })
  }
  const found = new Map()
  for (const [text, side] of [[before, 'old'], [after, 'now']]) {
    if (typeof text !== 'string') continue
    const whole = text.split('\n'), veiled = veil(text)
    rows.forEach((row, i) => { const n = row[side] - 1; if (n >= 0 && whole[n] === row.body && (!found.has(i) || found.get(i).text === row.body)) found.set(i, { text: veiled.shown[n], ranges: veiled.ranges[n] }) })
    // Behind "@@" Git repeats a line from above, cut off after 80 letters.
    if (side === 'old') rows.forEach(({ above, body }, i) => { if (above && body) for (let n = above - 2; n >= 0; n--) if (whole[n].startsWith(body)) { if (veiled.shown[n] !== whole[n]) found.set(i, { text: veiled.shown[n].slice(0, 80), ranges: [] }); break } })
  }
  const result = rows.map(({ sign, body }, i) => { const { text, ranges } = found.get(i) ?? shown[i]; return { row: sign + body, shown: sign + text, ranges: ranges.map(([from, to]) => [from + sign.length, to + sign.length]) } })
  return { rows: result.map(({ row }) => row), shown: result.map(({ shown }) => shown), ranges: result.map(({ ranges }) => ranges) }
}
export const maskPatch = (patch, options) => veilPatch(patch, options).shown.join('\n')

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
// ---- What only looks like a value. It may be hidden in its own line, but no other line gives anything away with it.
// The name of a class may hold digits, as in X509Certificate2. Most of it are words.
const isClass = value => { const words = value.match(/[A-Z]?[a-z]+/g) ?? [], real = words.filter(word => word.length >= 4 && /[aeiouy]/i.test(word)).join(''); return /^[A-Z][A-Za-z0-9]*$/.test(value) && real.length * 5 >= value.replace(/\d/g, '').length * 3 }
// A part of a regular expression, such as "A-Za-z0-9", and all signs of an alphabet in their order
const isPattern = value => /\(\?[:=!<a-z]|\[\^[^\]]+\]|(?:\\[bBdDsSwW.([].*){2}|(?:\[[^\]\s]+\].*){2}/.test(value) || (/[Aa]-[FfZz]|0-9/.test(value) && value.replace(/[Aa]-[FfZz]|0-9|[\W_]/g, '').length < 4)
const isAlphabet = value => value.length >= 16 && [...value].filter((_, i) => i && value.charCodeAt(i) === value.charCodeAt(i - 1) + 1).length >= value.length * 0.8
// A file, or an address without anybody's name in it. What is secret in the path of an address is a word of its own. A generated value may begin with "/" as well, but it has no ending and is no word.
const isPlace = value => (/^(?:~|\.{1,2}|[A-Za-z]:|\$\{?\w+\}?|%\w+%|[\w.-]+)?(?:[\\/][\w.@ $%-]+)+[\\/]?$/.test(value) && (/\.[a-z]\w{0,4}$/i.test(value) || isSpelled(value))) || /^(?:(?:[a-z][\w+.-]*:)?\/\/)?(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?\/[^\s@]*$/i.test(value)
// The first and the last line of a key are the same in all of them.
const isFrame = value => /^\W*-{4,}(?:BEGIN|END)\b[A-Z0-9 ]*\W*$/.test(value)
const isNothing = value => isPattern(value) || isAlphabet(value) || isPlace(value) || isFrame(value) || /^[A-Za-z_][\w.$]*\([^()]*\)(?:\.\w+\([^()]*\))*$/.test(value)
// A long mixture of capitals, small letters and digits is a secret, whatever stands beside it, and so is a long run of letters and digits. The number of a commit is none.
export const isMixture = value => looksMade(value) && !isClass(value) && !isNothing(value) && /[A-Za-z]/.test(value) && /\d/.test(value) && ((value.length >= 10 && !value.includes('://') && /[a-z]/.test(value) && /[A-Z]/.test(value)) || (/^[A-Za-z0-9]{16,}$/.test(value) && !/^[0-9a-f]{40}$/.test(value)))
const isMail = value => /^[^\s@]+@[\w-]+(?:\.[\w-]+)+$/.test(value)
// Eight signs or more. One word, with or without a capital, may be any word, unless nobody can pronounce it. A name that speaks of a password itself is a name.
const isNotable = value => (value.length >= 8 && !isWords(value, 1) && /^[A-Z]?[a-z]+$|^[A-Z]+$/.test(value)) || (value.length >= 8 && !/^[A-Z]?[a-z]+$|^[A-Z]+$/.test(value) && !(keyword.test(value) && /^[A-Za-z_.$ -]+\d?$/.test(value)) && [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter(kind => kind.test(value)).length > 1) || /^\d{8,}$/.test(value) || isMail(value)
// The value of a name: true when it is hidden only where it stands as a word of its own, false when it is hidden inside of other words as well, undefined when it says too little.
const weakness = value => !isSecret(3, value) || isNothing(value) ? undefined : isPeculiar(value) && value.length >= 8 && !isMail(value) ? false : isPeculiar(value) || isNotable(value) ? true : undefined
const bare = word => isSecret(3, word) ? word.replace(/^[^A-Za-z0-9]+|[^A-Za-z0-9]+$/g, '') : word
// The values of one line that are secrets wherever they stand, each with its weakness: those that belong to a name, and those that nobody writes by hand. A word that merely stands beside a name may be anything.
// `ranges` tell where the line hides something, `tied` where only what belongs to a name is hidden. The rest of a file can keep a rule from seeing a line, so it is looked at alone as well.
export function valuesIn(path, raw, ranges, tied) {
  if (isEnvFile(path)) return secretsIn([raw])
  const found = new Map(), put = (value, isWeak) => { if (isWeak !== undefined && value && (!found.has(value) || !isWeak)) found.set(value, isWeak) }, at = range => raw.slice(...range)
  if (!ranges.length) return found
  for (const text of [...tied.map(at), ...spansOf(raw, { path, tied: true })]) namedIn(text, put)
  for (const text of ranges.map(at)) for (const value of partsOf(text)) if (isMixture(value)) put(value, false)
  return found
}
// A value as it stands, and without the marks around it
const formsOf = word => isNothing(word) ? [] : [word, bare(word)], partsOf = text => [text, ...text.split(/[\s,;|&"'`<>()[\]{}=:@/?#]+/)].flatMap(formsOf)
// What stands behind a name: the value, with more words behind it, a sign that ends it, or marks around it.
function namedIn(given, put) {
  const text = given.trim().replace(/(?:\\[nrt])+$/, ''), [first] = text.split(/\s/)
  for (const value of [...formsOf(text), ...formsOf(first), first.split(/[,;|]/)[0]]) put(value, weakness(value))
  // The other words of it count when nobody writes them by hand: the next cookie, an older password in a remark, the one inside of an address.
  for (const value of partsOf(text)) if (looksMade(value)) put(value, weakness(value))
  for (const value of spansOf(text, { path: 'a.txt' })) put(value, weakness(value))
}

// Values from the lines of an environment file, used only to notice them elsewhere, each with its weakness. Never printed. Most of what stands there is no secret, such as a region or an address.
export function secretsIn(rows) {
  const values = new Map(), put = (value, isWeak) => { if (isWeak !== undefined && value && (!values.has(value) || !isWeak)) values.set(value, isWeak) }
  let open = null
  for (const row of rows) {
    // A key may go on over several lines, up to the quotation mark that closes it. A single line of it is known by its shape.
    if (open || /^[\w+/]{24,}={0,2}["']?$/.test(row.trim())) { const line = row.trim().replace(/["']$/, ''); if (line.length >= 16 && looksMade(line)) put(line, false); if (open && row.trimEnd().endsWith(open)) open = null; continue }
    const [, name = '', right = ''] = /^\s*#?\s*(?:export\s+)?([\w.]+)\s*=\s*(.*?)\s*$/.exec(row) ?? [], value = /^(["'])(.*?)\1/.exec(right)?.[2] ?? right.replace(/\s+#.*$/, '')
    if (/^["']/.test(right) && !right.slice(1).includes(right[0])) open = right[0]
    // A plain word such as "postgres" says little and would block every mention of the word.
    if (secrecy(name)) namedIn(value, put)
    for (const part of partsOf(value)) if (isMixture(part)) put(part, false)
    for (const inner of spansOf(right || row, { path: 'a.txt' })) put(inner, weakness(inner))
  }
  return values
}
export function knownSecrets(files) {
  const values = new Map()
  for (const file of files) {
    let content
    try { content = statSync(file).size <= 1024 * 1024 && decode(readFileSync(file))?.text } catch { continue }
    for (const [value, isWeak] of secretsIn((content || '').split(/\r?\n/))) if (!values.has(value) || !isWeak) values.set(value, isWeak)
  }
  return values
}
