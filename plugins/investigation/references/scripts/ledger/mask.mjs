// Hide known secret formats. Unknown formats remain, so callers must not claim that text is clean.
import { readFileSync, statSync } from 'node:fs'
import { decode, hideValues, isEnvFile, kindName } from './files.mjs'

export const HIDDEN = '****'

// The last words of a name tell what its value is: DB_PASSWORD, stripeSecretKey, api.token. Words that only say which one are passed over.
const which = /^(?:value|base|hash|salt|prod(?:uction)?|dev(?:elopment)?|stg|staging|test|old|new|current|primary|secondary|\d+)$/
const openers = new Set('api access account private secret client master app auth signing encryption decryption validation shared hmac jwt subscription storage license'.split(' '))
const strict = new Set(['secret', 'private', 'master', 'signing', 'encryption', 'decryption', 'validation'])
// 0: an ordinary name. 1: the value may still be the name of something. 2: the value is a secret unless it is plainly a label.
export function secrecy(name) {
  if (!/pass|pwd|secret|token|key|cred|auth|session|cookie/i.test(name)) return 0
  // "PASS: test_login" is the line of a test run.
  if (name === 'PASS') return 1
  const words = name.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/([A-Z])([A-Z][a-z])/g, '$1 $2').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean)
  while (words.length > 1 && which.test(words.at(-1))) words.pop()
  const last = words.at(-1) ?? '', before = words.at(-2)
  if (/(?:password|passwd|passphrase|pwd|secret|secretkey|privatekey)$|^(?:pass|credentials?)$/.test(last) || (last === 'key' && strict.has(before))) return 2
  return /(?:token|apikey|accesskey|accountkey|sessionid)$|^(?:auth|cookie)$/.test(last) || (last === 'key' && openers.has(before)) || (last === 'id' && before === 'session') ? 1 : 0
}

const placeholder = /^(?:|[|>][+-]?|\*+|x{3,}|\.{3}|<[^>]*>|\$\{?[\w.:-]+\}?|\$\(.*|\$\{\{.*|%\w+%|%[sd]|\{\{?[^{}]*\}?\}|null|nil|none|true|false|undefined|yes|no|on|off|required|optional|include|omit|same-origin)$/i
// Words rather than a generated value: hardly any change between capitals, small letters and digits.
function isWords(value, digits = 0) {
  const parts = value.split(/[-_ ./:,]+/).filter(Boolean)
  return parts.length > 0 && parts.every(part => {
    if (digits && /^\d{1,3}$/.test(part)) return true
    if (!/^[A-Za-z]+(?:\d{1,3}[A-Za-z]*)?$/.test(part) || (!digits && /\d/.test(part)) || part.length > 24) return false
    return part.length <= 2 ? part === part.toLowerCase() || part === part.toUpperCase() : part.length / part.match(/[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+/g).length >= 2.5
  })
}
const isLabel = value => /^[A-Z][a-z]+(?:[ ,]+[A-Za-z']+){2,}[.!?:]*$/.test(value) || (secrecy(value) === 2 && isWords(value))
const isSecret = (level, value, digits) => level === 3 || (level > 0 && !placeholder.test(value) && !/[^\x00-\x7f]/.test(value) && !(level === 2 ? isLabel(value) : isWords(value, digits)))

// Values that are recognised by their own shape.
const formats = [
  /(?<value>-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$))/dg,
  /\b(?<value>gh[opsur]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{16,}|npm_[A-Za-z0-9]{30,})/dg,
  /\b(?<value>xox[abeoprs]-[A-Za-z0-9-]{10,}|(?:AKIA|ASIA)[0-9A-Z]{16}|AIza[\w-]{35}|SG\.[\w-]{16,}\.[\w-]{16,})/dg,
  /\b(?<value>[rs]k_(?:live|test)_[A-Za-z0-9]{10,})/dg,
  /\b(?<value>eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,})/dg,
  /https:\/\/hooks\.slack\.com\/services\/(?<value>[\w/]+)/dg,
  /\b[a-z][a-z0-9+.-]{1,20}:\/\/[^\s/:@"'<>]{0,200}:(?<value>[^\s/@"'<>]{1,200})(?=@)/dgi,
  /[?&](?:sig|signature|access_token|token)=(?<value>(?![${%:])[^&\s"'`<>]{8,})/dgi
]
// Places where a name and its value stand side by side, in any file.
const NAME = String.raw`(?<![\w.$-])(?<name>[\w.$-]{1,200})`
const pairs = [
  new RegExp(NAME + String.raw`["'\]]*\s*(?:=>|:=|!?={1,3}|:)\s*[@$]?(?<q>["'\x60])(?<value>(?:\\.|(?!\k<q>)[^\\\r\n])+)(?=\k<q>)`, 'dg'),
  new RegExp(String.raw`(?<=["'\x60])` + NAME + String.raw`=(?<value>[^\s"'\x60]+)(?=["'\x60])`, 'dg'),
  /<\w[^<>]*?\b(?:key|name)\s*=\s*"(?<name>[^"]{1,200})"[^<>]*?\svalue\s*=\s*"(?<value>[^"]+)(?=")/dgi,
  /<(?<name>[\w:.-]{1,100})(?:\s[^<>]*)?>(?<value>[^<\s][^<]*)(?=<\/)/dg,
  /\bname\s*=\s*"(?<name>[^"]{1,200})"[^<>]*>\s*<value>(?<value>[^<]+)(?=<\/value>)/dgi,
  // A list of variables, as in Kubernetes: the name first, then the value.
  /\bname["']?\s*:\s*["']?(?<name>[\w.-]{1,200})["']?[ \t]*,?\s*["']?value["']?\s*:[ \t]*(?<value>[^\s#][^\n#]*)/dgi
]
// The same without quotation marks. In code this would be a call or a variable, so it counts only in settings, scripts and texts.
const line = /^[ \t]*(?:-[ \t]+)?(?:(?:export|set|setx|env|arg|local|readonly)[ \t]+)?["']?(?<name>[\w.-]{1,200})["']?[ \t]*[:?+]?[:=][ \t]*(?<value>[^\s"'#;][^\r\n#;]*)/dgim
const word = /^[ \t]*(?:[-*>][ \t]+)?["'`*]{0,3}(?<name>[\w.-]{1,200})["'`*]{0,3}[ \t]*[:=][ \t]*["'`]?(?<value>[^\s"'`#;]+)["'`]?[ \t]*$/dgim
const inline = new RegExp(NAME + String.raw`\s*[:=]\s*(?<value>[^\s"',;&]+)`, 'dg'), assigned = new RegExp(NAME + String.raw`=(?<value>(?!\$\()[^\s"'\x60,;&|<>()]+)`, 'dg')
const option = /(?<![\w-])--?(?<name>[a-z][\w-]{0,60})(?:=|[ \t]+)["']?(?<value>[^\s"'`-][^\s"'`]*)/dgi
const spaced = /^[ \t]*ENV[ \t]+(?<name>[\w.-]{1,200})[ \t]+(?<value>[^\s=][^\r\n]*)/dgim
// These shapes are shared with ordinary words: a class such as sk-circle-fade-dot, or "Basic authentication".
const shapes = [/\b(?:Bearer|Basic)\s+(?=[\w+/=.~-]*[\d=])(?<value>[\w+/=.~-]{12,})/dgi, /\b(?<value>sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,})/dg]
// Written without any name beside them.
const unnamed = [/\b(?:identified\s+by|password)\s+N?["'](?<value>[^"'\r\n]{1,200})(?=["'])/dgi, /\s-u[ \t]*[^\s:"']+:(?<value>(?!\d+(?:\s|$))[^\s"']+)/dg,
  /\b(?:mysql|mysqldump|mysqladmin|mariadb)\b[^\n]{0,300}?\s-p(?<value>[^\s"'-][^\s"']*)/dg, /\bsshpass\s+-p\s*["']?(?<value>[^\s"']+)/dg]
const headers = [/\bAuthorization["']?\s*[:=]\s*["']?(?:(?:Token|ApiKey|Digest|Negotiate|NTLM|Bearer|Basic|AWS4-HMAC-SHA256)\s+)?(?<value>[^\s"',]{6,})/dgi, /\b(?:Set-)?Cookie["']?\s*[:=]\s*["']?(?<value>[^\s"'][^"'\r\n]*)/dgi,
  /(?<![\w.$-])(?<name>[\w.-]{1,200})%3D(?<value>[^\s%&"']+)/dgi]
const settings = new Set('env envrc ini properties conf cfg yml yaml toml log txt csv tsv sh bash zsh ksh fish bat cmd mk makefile tfvars example sample dist template'.split(' '))
const prose = new Set('md markdown mdx rst adoc asciidoc org'.split(' '))
const isDockerfile = path => /(?:^|\/)(?:docker|container)file(?:\.[\w-]+)?$|\.dockerfile$/i.test(path)
const connection = /(?:server|data source|host|endpoint|accountname|initial catalog|database|user id|uid)\s*=[^;\r\n]+;/i
const inConnection = /\b(?:password|pwd|accountkey|sharedaccesskey)\s*=\s*(?<value>[^;"'<>\r\n]+)/dgi
const personal = [/(?<value>\b[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,5})/dg, /(?<![\d-])(?<value>0\d{1,4}-\d{1,4}-\d{3,4}|\+\d{1,3}[ -]?\d{1,4}[ -]?\d{2,4}[ -]?\d{3,4})(?![\d-])/dg]
const card = /(?<![\d-])[3-6](?:\d[ -]?){11,17}\d(?![\d-])/g
const luhn = digits => [...digits].reverse().reduce((sum, c, i) => sum + (i % 2 ? (c * 2) % 10 + Math.floor(c / 5) : +c), 0) % 10 === 0

// people: a log, data or a statement. notes: a sentence that an author wrote.
function spans(text, { path = '', people = false, known = [], notes = false }) {
  const found = []
  const look = (rules, level) => {
    for (const rule of rules) for (const { groups, indices } of text.matchAll(rule)) {
      const value = groups.value.trimEnd(), [start] = indices.groups.value
      if (value && isSecret(level ?? secrecy(groups.name ?? ''), value, notes)) found.push([start, start + value.length])
    }
  }
  const ext = kindName(path), docker = isDockerfile(path), open = settings.has(ext) || isEnvFile(path) || docker || people
  look(formats, 3)
  look(shapes, 1)
  look(pairs)
  look(unnamed.slice(0, 1), 2)
  if (open) look([line])
  if (prose.has(ext)) look([word])
  if (docker) look([spaced])
  if (open || prose.has(ext) || notes) { look(notes ? [option] : [option, assigned]); look(unnamed.slice(1), 2) }
  if (people) {
    look([inline, headers[2]])
    look([...headers.slice(0, 2), ...personal], 3)
    for (const match of text.matchAll(card)) if (luhn(match[0].replace(/\D/g, ''))) found.push([match.index, match.index + match[0].length])
  }
  let offset = 0
  for (const row of text.split('\n')) {
    if (connection.test(row)) for (const { groups, indices } of row.matchAll(inConnection)) if (!placeholder.test(groups.value.trim())) found.push(indices.groups.value.map(at => offset + at))
    offset += row.length + 1
  }
  for (const value of known) for (let at = text.indexOf(value); at !== -1; at = text.indexOf(value, at + value.length)) found.push([at, at + value.length])
  // Several rules may see the same value, one of them more of it than another.
  const merged = []
  for (const [start, end] of found.sort((a, b) => a[0] - b[0])) {
    if (merged.length && start < merged.at(-1)[1]) merged.at(-1)[1] = Math.max(merged.at(-1)[1], end)
    else merged.push([start, end])
  }
  return merged
}
export const spansOf = (text, options) => spans(text, options).map(([start, end]) => text.slice(start, end))

// Line breaks survive, so line numbers still match the original.
export function mask(text, options = {}) {
  let result = '', position = 0
  for (const [start, end] of spans(text, options)) {
    result += text.slice(position, start) + text.slice(start, end).split('\n').map(part => part.trim() ? HIDDEN : part).join('\n')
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

// In a sentence, a value without quotation marks counts only when it looks generated. Names such as parseJwt2 are code.
const written = new RegExp(NAME + String.raw`\s*[:=]\s*(?<value>(?=[^\s"',;&()]*[A-Za-z])(?=[^\s"',;&()]*\d)[^\s"',;&()]{8,})`, 'g')
export const hasSecret = (text, known = []) => spans(text, { known, notes: true }).length > 0 || [...text.matchAll(written)].some(({ groups }) => secrecy(groups.name) && !placeholder.test(groups.value) && !isWords(groups.value, 1))

// Values from environment files, used only to notice them elsewhere. Never printed.
export function knownSecrets(files) {
  const values = new Set()
  for (const file of files) {
    let content
    try { content = statSync(file).size <= 1024 * 1024 && decode(readFileSync(file))?.text } catch { continue }
    for (const row of (content || '').split(/\r?\n/)) {
      const [, name = '', quoted = ''] = /^\s*(?:export\s+)?([\w.]+)\s*=\s*(.*?)\s*$/.exec(row) ?? [], value = quoted.replace(/^(["'])(.*)\1$/, '$2')
      // A plain word such as "postgres" says little and would block every mention of the word.
      if (secrecy(name) && !placeholder.test(value) && !isWords(value) && (value.length >= 12 || (value.length >= 8 && /[^a-z]/i.test(value)))) values.add(value)
    }
  }
  return [...values]
}
