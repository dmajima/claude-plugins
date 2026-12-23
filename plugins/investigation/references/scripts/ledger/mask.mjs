// Hide known secret formats. Unknown formats remain, so callers must not claim that text is clean.
import { readdirSync, readFileSync } from 'node:fs'
import { extname, join } from 'node:path'
import { decode, hideValues, isEnvFile } from './files.mjs'

export const HIDDEN = '****'
const word = '(?:password|passwd|passphrase|pwd|secret|token|api[_-]?key|access[_-]?key|account[_-]?key|private[_-]?key|client[_-]?secret|credentials?|(?<=[_-])pass(?![a-z]))'
const strong = /(?:password|passwd|passphrase|pwd|secret|credentials?|[_-]pass)["'\]]*\s*$/i
const placeholder = /^(?:|\*+|x{3,}|\.{3}|<[^>]*>|\$\{?[\w.]+\}?|%\w+%|\{\{.*\}\}|null|none|true|false|undefined|yes|no|on|off|required|optional|include|omit|same-origin)$/i

// Each rule gives the part to keep (group 1) and the part to hide (group 2).
const always = [
  /()(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$))/g,
  /()\b(gh[opsur]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{16,}|npm_[A-Za-z0-9]{30,})/g,
  /()\b(xox[abeoprs]-[A-Za-z0-9-]{10,}|(?:AKIA|ASIA)[0-9A-Z]{16}|AIza[\w-]{35}|SG\.[\w-]{16,}\.[\w-]{16,})/g,
  /()\b(sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}|[rs]k_(?:live|test)_[A-Za-z0-9]{10,})/g,
  /()\b(eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,})/g,
  /(https:\/\/hooks\.slack\.com\/services\/)([\w/]+)/g,
  /(\b(?:Bearer|Basic)\s+)(?=[\w+/=.~-]*[\d=])([\w+/=.~-]{12,})/gi,
  /(\b[a-z][a-z0-9+.-]{1,20}:\/\/[^\s/:@"'<>]{0,200}:)([^\s/@"'<>]{1,200})(?=@)/gi,
  /([?&](?:sig|signature|access_token|token)=)([^&\s"'<>]{8,})/gi,
  new RegExp(`(<add\\s[^>]*key\\s*=\\s*"[^"]*${word}[^"]*"[^>]*\\svalue\\s*=\\s*")([^"]+)(?=")`, 'gi'),
  new RegExp(`(<[\\w:.-]{0,60}${word}\\b[^>/]*>)([^<\\s][^<]*)(?=</)`, 'gi'),
  // A list of variables, as in Kubernetes: the name on one line, the value on the next.
  new RegExp(`(\\bname["']?\\s*:\\s*["']?[\\w.-]*${word}["']?[ \\t]*,?\\n[ \\t]*["']?value["']?\\s*:[ \\t]*)([^\\s#][^\\n#]*)`, 'gi')
]
const literal = new RegExp(`(${word}["'\\]]*\\s*(?:=>|:=|!?={1,3}|:)\\s*@?)(["'\`])((?:\\\\.|(?!\\2)[^\\\\\\r\\n])+)(?=\\2)`, 'gi')
const plain = new RegExp(`^([ \\t]*(?:-[ \\t]+)?["']?(?:(?:export|ENV|ARG)[ \\t]+)?[\\w.-]*${word}[ \\t]*[:=][ \\t]*)([^\\s"'#;][^\\r\\n#;]*)`, 'gim')
const spaced = new RegExp(`^([ \\t]*ENV[ \\t]+[\\w.-]*${word}[ \\t]+)([^\\s=][^\\r\\n]*)`, 'gim')
const isDockerfile = path => /(?:^|\/)(?:docker|container)file(?:\.[\w-]+)?$|\.dockerfile$/i.test(path)
const connection = /(?:server|data source|host|endpoint|accountname|initial catalog|database|user id|uid)\s*=[^;\r\n]+;/i
const inConnection = /(\b(?:password|pwd|accountkey|sharedaccesskey)\s*=\s*)([^;"'<>\r\n]+)/gi
const personal = [
  /()(\b[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,5})/g,
  /()(?<![\d-])(0\d{1,4}-\d{1,4}-\d{3,4}|\+\d{1,3}[ -]?\d{1,4}[ -]?\d{2,4}[ -]?\d{3,4})(?![\d-])/g,
]
const inline = new RegExp(`(\\b[\\w.-]{0,40}${word}\\s*[:=]\\s*)([^\\s"',;&]+)`, 'gi')
const card = /(?<![\d-])[3-6](?:\d[ -]?){11,17}\d(?![\d-])/g
const luhn = digits => [...digits].reverse().reduce((sum, c, i) => sum + (i % 2 ? (c * 2) % 10 + Math.floor(c / 5) : +c), 0) % 10 === 0
const configs = new Set('env ini properties conf cfg yml yaml toml log txt csv tsv'.split(' '))

function spans(text, { path = '', people = false, known = [] }) {
  const found = []
  const add = (start, value) => { if (value) found.push([start, start + value.length]) }
  for (const rule of people ? [...always, ...personal] : always) {
    for (const match of text.matchAll(rule)) add(match.index + match[1].length, match[2])
  }
  for (const match of text.matchAll(literal)) {
    const [, head, , value] = match
    // `token: "access_token"` names a field and a Japanese value is a label. A password-like key hides the rest.
    if (placeholder.test(value) || /[^\x00-\x7f]/.test(value) || (!strong.test(head.replace(/\s*(?:=>|:=|!?={1,3}|:)\s*@?$/, '')) && /^[a-z][a-zA-Z_ .\-/]*$/.test(value))) continue
    add(match.index + head.length + 1, value)
  }
  const ext = extname(path).slice(1).toLowerCase()
  if (isDockerfile(path)) for (const match of text.matchAll(spaced)) add(match.index + match[1].length, match[2])
  if (configs.has(ext) || people || isDockerfile(path)) {
    for (const match of text.matchAll(plain)) if (!placeholder.test(match[2].trim())) add(match.index + match[1].length, match[2].trimEnd())
  }
  if (people) {
    for (const match of text.matchAll(inline)) if (!placeholder.test(match[2])) add(match.index + match[1].length, match[2])
    for (const match of text.matchAll(card)) if (luhn(match[0].replace(/\D/g, ''))) add(match.index, match[0])
  }
  let offset = 0
  for (const line of text.split('\n')) {
    if (connection.test(line)) {
      for (const match of line.matchAll(inConnection)) if (!placeholder.test(match[2].trim())) add(offset + match.index + match[1].length, match[2])
    }
    offset += line.length + 1
  }
  for (const value of known) {
    for (let at = text.indexOf(value); at !== -1; at = text.indexOf(value, at + value.length)) add(at, value)
  }
  return found.sort((a, b) => a[0] - b[0])
}

// Line breaks survive, so line numbers still match the original.
export function mask(text, options = {}) {
  let result = '', position = 0
  for (const [start, end] of spans(text, options)) {
    if (end <= position) continue
    const from = Math.max(start, position)
    result += text.slice(position, from) + text.slice(from, end).split('\n').map(part => part.trim() ? HIDDEN : part).join('\n')
    position = end
  }
  return result + text.slice(position)
}

// A patch puts a sign before every line and repeats a line of the file after "@@". Look at the lines without them.
export function maskPatch(patch, { path, known }) {
  let inside = false
  const rows = patch.split('\n').map(line => {
    const head = /^@@ .*? @@ ?/.exec(line)?.[0]
    inside ||= Boolean(head)
    const sign = head ?? (inside && /^[ +-]/.test(line) ? line[0] : inside ? '' : line)
    return [sign, line.slice(sign.length)]
  })
  const body = rows.map(row => row[1]).join('\n')
  const shown = mask(isEnvFile(path) ? hideValues(body) : body, { path, known }).split('\n')
  return rows.map(([sign], i) => sign + shown[i]).join('\n')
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

// A long line was stored in part, with "…" where it was cut.
export const recallPart = text => recall(text.replace(/^…/, HIDDEN).replace(/…$/, HIDDEN))

// In prose, a value without quotation marks counts only when it looks generated. Names such as parseJwt2 are code.
const written = new RegExp(`\\b[\\w.-]{0,40}${word}\\s*[:=]\\s*((?=[^\\s"',;&()]*[A-Za-z])(?=[^\\s"',;&()]*\\d)[^\\s"',;&()]{8,})`, 'gi')
const isName = value => /[A-Z.]/.test(value) && /^[a-z]+(?:[A-Z][a-z]+)*\d{0,2}(?:\.[a-z]+(?:[A-Z][a-z]+)*\d{0,2})*$/.test(value)
export const hasSecret = (text, known = []) => spans(text, { known }).length > 0 || [...text.matchAll(written)].some(([, value]) => !isName(value))

// Values from local environment files, used only to notice them elsewhere. Never printed.
export function knownSecrets(root) {
  const values = new Set()
  const key = new RegExp(word, 'i')
  for (const entry of readdirSync(root, { withFileTypes: true })) {
    if (!entry.isFile() || !isEnvFile(entry.name)) continue
    let content
    try { content = decode(readFileSync(join(root, entry.name)))?.text } catch { continue }
    for (const line of content?.split(/\r?\n/) ?? []) {
      const match = /^\s*(?:export\s+)?([\w.]+)\s*=\s*(.*?)\s*$/.exec(line)
      const value = match?.[2].replace(/^(["'])(.*)\1$/, '$2')
      // A plain word such as "postgres" says little and would block every mention of the word.
      if (match && key.test(match[1]) && (value.length >= 12 || (value.length >= 8 && /[^a-z]/i.test(value))) && !placeholder.test(value)) values.add(value)
    }
  }
  return [...values]
}
