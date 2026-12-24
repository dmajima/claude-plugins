// Hide secrets in a text. secrets.mjs judges names and values, spans.mjs knows where the two stand together.
import { readFileSync, statSync } from 'node:fs'
import { decode, hideValues, isEnvFile } from './files.mjs'
import { isSecret, isSpelled, isWords, keyword, looksMade } from './secrets.mjs'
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
// The result has one entry for each line of the patch: `shown` as it may be printed, `rows` the line of the file without its sign, and `ranges` where something is hidden in that.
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
    // Behind "@@" Git repeats a line from above, cut off after 80 letters. A value in it may be cut as well.
    if (side === 'old') rows.forEach(({ above, body }, i) => {
      let n = body ? (above ?? 0) - 2 : -1
      while (n >= 0 && !whole[n].startsWith(body)) n--
      if (n < 0 || veiled.shown[n] === whole[n]) return
      const cut = veiled.ranges[n].filter(([from]) => from < body.length).map(([from, to]) => [from, Math.min(to, body.length)])
      found.set(i, { text: cut.length ? cover(body, cut) : veiled.shown[n].slice(0, body.length), row: whole[n], ranges: veiled.ranges[n] })
    })
  }
  const result = rows.map(({ sign, body }, i) => { const { text, row = body, ranges } = found.get(i) ?? shown[i]; return { shown: sign + text, row, ranges } })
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
// Behind the name of a password only a capital after the digits tells it from "Summer2026": Uint8Array.
const isType = value => /^(?:[A-Z][a-z]{2,9}\d{1,3}|[A-Z]\d{2,3})(?:[A-Z][a-z]{2,14}){1,4}\d?$/.test(value) && !/[b-df-hj-np-tv-xz]{4}/i.test(value.replace(/([a-z])([A-Z])/g, '$1 $2'))
// "must be at least 8 characters" holds small words that nobody puts into a passphrase.
const isSentence = value => /^[A-Za-z']+(?:[ ,]+[\w'-]+){3,}[.!?]?$/.test(value) && /\b(?:a|an|the|be|is|are|was|must|should|at|or|and|of|to|for|with|not|your|this|that|please)\b/i.test(value)
// A part of a regular expression, such as "A-Za-z0-9", and all signs of an alphabet in their order
const isPattern = value => /\(\?(?:[:=!]|<[=!\w]|[imsux-]+[:)])|\[\^[^\]]{1,80}\]|(?:\\[bBdDsSwW.([].*){2}|(?:\[[^\]\s]{1,80}\].*){2}/.test(value) || (/[Aa]-[FfZz]|0-9/.test(value) && value.replace(/[Aa]-[FfZz]|0-9|[\W_]/g, '').length < 4)
const isAlphabet = value => value.length >= 16 && [...value].filter((_, i) => value.charCodeAt(i) === value.charCodeAt(i - 1) + 1).length >= value.length * 0.8
// A file, or an address without anybody's name in it. What is secret in the path of an address is a word of its own. A generated value may begin with "/" as well, but it has no ending and is no word.
const isPlace = value => /^(?:~|\.{1,2}|[A-Za-z]:|\$\{?\w+\}?|%\w+%)(?:[\\/]{1,2}[\w.@ $%-]+)+[\\/]?$/.test(value) || (/^[\w.-]*(?:[\\/]{1,2}[\w.@ $%-]+)+[\\/]?$/.test(value) && (/\.[a-z]\w{0,4}$/i.test(value) || isSpelled(value))) || /^(?:(?:[a-z][\w+.-]*:)?\/\/)?(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?\/[^\s@]*$/i.test(value)
// The first and the last line of a key are the same in all of them.
const isFrame = value => /^\W*-{4,}(?:BEGIN|END)\b[A-Z0-9 ]*\W*$/.test(value)
// "{serializedName:", "before{content" and "Math.log1p"
const isPiece = value => /^[{([]?[A-Za-z_$][\w$]*(?:\.[\w$]+)*[:({&*]|^[A-Za-z_$][\w$]*(?:\.[\w$]+)+$/.test(value)
const isNothing = value => isPattern(value) || isAlphabet(value) || isPlace(value) || isFrame(value) || isType(value) || isSentence(value) || /^[A-Za-z_][\w.$]*\([^()]*\)(?:\.\w+\([^()]*\))*$/.test(value)
// A long mixture of capitals, small letters and digits is a secret, whatever stands beside it, and so is a long run of letters and digits. The number of a commit is none.
export const isMixture = value => looksMade(value) && !isClass(value) && !isNothing(value) && /\d/.test(value) && ((value.length >= 10 && !value.includes('://') && /[a-z]/.test(value) && /[A-Z]/.test(value)) || (/^[A-Za-z0-9]{16,}$/.test(value) && !/^[0-9a-f]{40}$/.test(value)))
const isMail = value => /^[^\s@]+@[\w-]+(?:\.[\w-]+)+$/.test(value)
// "development-key" and "userPassword" are names of a secret. "monkey-river-stone" is none.
const isName = value => /^[A-Za-z_.$ -]+\d?$/.test(value) && value.replace(/([a-z])([A-Z])/g, '$1 $2').split(/[^A-Za-z]+/).some(word => /^(?:pass(?:word|wd|phrase|code)?|pwd|secret|token|key|cred(?:ential)?|auth|session|cookie)s?$/i.test(word))
// Eight signs or more, or letters and digits by turns. One word, with or without a capital, may be any word, unless nobody can pronounce it.
const isWord = value => /^[A-Z]?[a-z]+$|^[A-Z]+$/.test(value) && isWords(value, 1) && !/[^aeiouy]{5}/i.test(value)
const isNotable = value => (value.length >= 8 && !isWord(value) && !isName(value)) || (value.length >= 4 && /[A-Za-z]\d+[A-Za-z]|\d[A-Za-z]+\d/.test(value)) || isMail(value)
// The value of a name: true when it is hidden only where it stands as a word of its own, false when it is hidden inside of other words as well, undefined when it says too little.
const weakness = value => !isSecret(3, value) || isNothing(value) ? undefined : isPeculiar(value) && value.length >= 8 && !isMail(value) ? false : isPeculiar(value) || isNotable(value) ? true : undefined
const bare = word => isSecret(3, word) ? word.replace(/^[^A-Za-z0-9]+|[^A-Za-z0-9]+$/g, '') : word
// The words that settings hold under ordinary names, such as MYSQL_DATABASE: shop_app. A password that is the same word gives nothing away there, and nobody could read the rest without them.
// `ranges` tell where these lines hide something. Such a line is no ordinary entry, whatever its own name is: "value: …" below "name: DB_PASSWORD".
export function commonIn(rows, ranges) {
  const found = new Set()
  for (const [i, row] of rows.entries()) if (!ranges[i]?.length) for (const { groups: { name, value } } of [...row.matchAll(/^\s*(?:-\s+)?(?:export\s+)?["']?(?<name>[\w.$-]{2,100})["']?\s*(?:=>|[:=])\s*["']?(?<value>[^\s"'#,;]{2,100})["']?\s*,?\s*(?:#.*)?$/g), ...row.matchAll(/\b(?:name|key)\s*=\s*["'](?<name>[^"']{2,100})["']\s+value\s*=\s*["'](?<value>[^\s"']{2,100})["']/gi)]) if (!keyword.test(name) && !isMixture(value)) found.add(value)
  return found
}

// The values of one line that are secrets wherever they stand, each with its weakness: those that belong to a name, and those that nobody writes by hand. A word that merely stands beside a name may be anything.
// `ranges` tell where the line hides something, `tied` where only what belongs to a name is hidden.
export function valuesIn(path, raw, ranges, tied) {
  if (isEnvFile(path)) return secretsIn([raw])
  const found = new Map(), at = range => raw.slice(...range)
  // In a packed program a piece of code may stand where a value could stand.
  const isOdd = raw.length > 1000 ? isPiece : undefined
  for (const range of tied) namedIn(at(range), found, isOdd)
  for (const range of ranges) mixturesIn(at(range), found, isOdd)
  return found
}
const put = (found, value) => { const isWeak = weakness(value); if (isWeak !== undefined) found.set(value, isWeak) }
const mixturesIn = (text, found, isOdd) => { for (const value of partsOf(text, isOdd)) if (isMixture(value)) found.set(value, false) }
// A value as it stands, without the marks that a text puts around it, and without any sign around it
const formsOf = (word, isOdd = () => false) => isNothing(word) || isOdd(word) ? [] : [word, word.replace(/^[*_~`"',;]+|[*_~`"',;]+$/g, ''), bare(word)], partsOf = (text, isOdd) => [text, ...text.split(/[\s,;|&"'`<>()[\]{}=:@/?#]+/)].flatMap(word => formsOf(word, isOdd))
// What stands behind a name: the value, with more words behind it, a sign that ends it, or marks around it.
function namedIn(given, found, isOdd) {
  // "theme=dark; sid=…": of a list of pairs only the values count.
  if (/^[\w.-]{1,60}=[^;]*;/.test(given.trim())) return given.split(';').filter(pair => /=/.test(pair) && !/^\s*(?:path|domain|expires|max-age|samesite)=/i.test(pair)).forEach(pair => namedIn(pair.slice(pair.indexOf('=') + 1), found, isOdd))
  const text = given.trim().replace(/(?:\\[nrt])+$/, ''), [first] = text.split(/\s/), [, second = ''] = /^[^\s/]+\/(\S+)$/.exec(text) ?? []
  // "name/value" may be hidden as a whole.
  // A comma may end the value, or part the words in brackets: function(e,p)
  const [start] = first.split(/[,;|]/), isWhole = /^[^()[\]{}]*$/.test(start) || start === first
  for (const value of [text, first, isWhole ? start : '', second].flatMap(word => formsOf(word, isOdd))) put(found, value)
  // The other words of it count when nobody writes them by hand: the next cookie, an older password in a remark, the one inside of an address.
  for (const value of partsOf(text, isOdd)) if (looksMade(value)) put(found, value)
  for (const value of spansOf(text, { path: 'a.txt' })) put(found, value)
}

// Values from the lines of an environment file, used only to notice them elsewhere, each with its weakness. Never printed. Most of what stands there is no secret, such as a region or an address.
export function secretsIn(rows) {
  const values = new Map()
  let open = null
  for (const row of rows) {
    // A key may go on over several lines, up to the quotation mark that closes it. A single line of it is known by its shape.
    if (open || /^[\w+/]{24,}={0,2}["']?$/.test(row.trim())) { const line = row.trim().replace(/["']$/, ''); if (line.length >= 16 && looksMade(line)) values.set(line, false); if (open && row.trimEnd().endsWith(open)) open = null; continue }
    const right = /^\s*#?\s*(?:export\s+)?[\w.]+\s*=\s*(.*?)\s*$/.exec(row)?.[1] ?? row
    if (/^["']/.test(right) && !right.slice(1).includes(right[0])) open = right[0]
    mixturesIn(right.replace(/^(["'])(.*?)\1.*$/, '$2'), values)
    for (const value of spansOf(row, { path: 'a.txt' })) namedIn(value, values)
  }
  return values
}
export function knownSecrets(files) {
  const values = new Map()
  for (const file of files) {
    let content
    try { content = statSync(file).size <= 1024 * 1024 && decode(readFileSync(file))?.text } catch { continue }
    for (const [value, isWeak] of secretsIn((content || '').split(/\r?\n/))) values.set(value, isWeak)
  }
  return values
}
