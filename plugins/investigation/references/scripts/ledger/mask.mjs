// Hide secrets in a text. secrets.mjs judges names and values, this module knows where the two stand together.
import { readFileSync, statSync } from 'node:fs'
import { kindName } from './comments.mjs'
import { decode, hideValues, isEnvFile } from './files.mjs'
import { formats, isSecret, isWords, keyword, looksMade, secrecy, shapes, typed } from './secrets.mjs'

export const HIDDEN = '****'

const rule = (source, flags = 'dgi') => new RegExp(source, flags)
const NAME = String.raw`(?<![\w.$@-])(?<name>[\w.$@-]{1,200})`, SPOKEN = String.raw`(?<name>[^\s\x00-\x7f]*(?:パスワード|暗証番号|シークレット|秘密鍵|トークン|(?:API|アクセス|秘密|共有|署名|マスター)\s?キー))`
const QUOTED = String.raw`(?:[@$]{1,2}|[rubfl]{1,2})?(?<q>["'\x60])(?<value>(?:\\.|(?!\k<q>)[^\\\r\n])+)(?=\k<q>)`
// Side by side in any text: password = "…", "password": "…", const password: string = "…", setPassword("…"), storePassword '…'
const beside = [
  rule(NAME + String.raw`(?:["'\])]*\s*(?::\s*[&*]?[A-Za-z][\w.<>[\]|?]{0,40}\s*)?(?:=>|:=|[?+|]{0,2}=|!?={2,3}|:)\s*|\s+(?:as\s+)?string\s*=\s*)` + QUOTED), rule(String.raw`(?<![\w.$@-])(?!pass\b)(?<name>[\w.$@-]{1,200})(?:\s*\(\s*|[ \t]+)` + QUOTED),
  // JSON inside a string or a log, a number, and the default of a variable
  rule(NAME + String.raw`\\+["']\s*[:=]\s*\\*["']?(?<value>[^\s"'\\,}&]+)`), rule(NAME + String.raw`["']\s*:\s*(?<value>\d{4,20})(?=\s*[,}\]\r\n])`), rule(String.raw`\$\{(?<name>[\w.]{1,200}):?[-=?+:]?(?<value>[^{}"'\s]+)(?=\})`),
  rule(SPOKEN + String.raw`\s*[:：=＝]\s*["'\x60「]?(?<value>[!-~]{4,200}?)(?=["'\x60」\s]|[^!-~]|$)`),
  // XML: as attributes in either order, as an element, and as neighbours
  /<\w[^<>]*?\b(?:key|name)\s*=\s*(["'])(?<name>[^"']{1,200})\1[^<>]*?\svalue\s*=\s*(["'])(?<value>[^"']+)(?=\3)/dgi, /<\w[^<>]*?\svalue\s*=\s*(["'])(?<value>[^"']+)\1[^<>]*?\s(?:key|name)\s*=\s*(["'])(?<name>[^"']{1,200})(?=\3)/dgi,
  /<(?<name>[\w:.-]{1,100})(?:\s[^<>]*)?>(?<value>[^<\s][^<]*)(?=<\/)/dg, /&lt;(?<name>[\w:.-]{1,100})(?:\s[^&]*)?&gt;(?<value>[^&\s]+)(?=&lt;\/)/dg, /<key>(?<name>[^<]{1,200})<\/key>\s*<string>(?<value>[^<]+)/dgi, /\bname\s*=\s*"(?<name>[^"]{1,200})"[^<>]*>\s*<value>(?<value>[^<]+)(?=<\/value>)/dgi,
  // Lists of names and values, and the variable of a template
  /(?<![\w-])(?:name|key|\w{1,40}Key)["']?\s*[:=]\s*["']?(?<name>[\w.-]{1,200})["']?[ \t]*,?\s*["']?(?:value|\w{1,40}Value)["']?\s*[:=][ \t]*["'](?<value>[^"'\r\n]+)(?=["'])/dgi, /(?<![\w-])(?:value|\w{1,40}Value)["']?\s*[:=][ \t]*["'](?<value>[^"'\r\n]+)["'],?\s*["']?(?:name|key|\w{1,40}Key)["']?\s*[:=]\s*["']?(?<name>[\w.-]{1,200})/dgi,
  /\bvariable\s+"(?<name>[^"]{1,200})"\s*\{[^{}]*?\bdefault\s*=\s*"(?<value>[^"]+)(?=")/dg
]
const assigned = rule(NAME + String.raw`=(?<value>(?!\$\()[^\s"'\x60,;&|<>()]+)`), header = rule(NAME + String.raw`:[ \t]*(?<value>[^\s"'\x60,;]+)(?=\s*(?:$|[,;|]|\\[nrt]))`), option = /(?<![\w-])--?(?<name>[a-z][\w-]{0,60})(?:=|[ \t]+)["']?(?<value>[^\s"'`-][^\s"'`]*)/dgi
// Without quotation marks. In code this would be a call or a variable, so it counts only in settings and scripts.
const plain = [
  rule(String.raw`^[ \t]*(?:-[ \t]+)?(?:(?:export|set|setx|env|arg|local|readonly|declare)[ \t]+)?["']?(?<name>[\w.$@-]{1,200})["']?[ \t]*[:?+]?[:=：＝][ \t]*(?<value>[^\s"'#;](?:(?![ \t]+(?:[#;]|[^\x00-\x7f])|["'][,;]?[ \t]*$)[^\r\n])*)`, 'dgim'),
  /^[ \t]*(?:SetEnv|setenv|env|export|setx?|fastcgi_param|uwsgi_param|proxy_set_header|add_header|RequestHeader[ \t]+set)[ \t]+["']?(?<name>[\w.-]{1,200})["']?[ \t]+["']?(?<value>[^\s"';=][^\s"';]*)/dgim,
  /^(?<indent>[ \t]*)(?:-[ \t]+)?["']?(?<name>[\w.-]{1,200})["']?[ \t]*:[ \t]*[|>][+-]?[ \t]*\r?\n(?<value>(?:\k<indent>[ \t]+[^\r\n]*(?:\r?\n|$))+)/dgim,
  /(?<![\w-])name["']?\s*:\s*["']?(?<name>[\w.-]{1,200})["']?[ \t]*,?\s*["']?value["']?\s*:[ \t]*(?<value>[^\s#"'][^\r\n#]*)/dgi, /(?<![\w-])value["']?\s*:[ \t]*(?<value>[^\s#"'][^\r\n#]*?)[ \t]*\r?\n\s*["']?name["']?\s*:\s*["']?(?<name>[\w.-]{1,200})/dgi,
  assigned, option
]
// In logs, data and statements
const reported = [rule(NAME + String.raw`\s*[:=：＝]\s*(?<value>[^\s"',;&]+)`), rule(NAME + String.raw`\s+(?:is|was)\s+["']?(?<value>[^\s"',;]+)`), rule(String.raw`(?<![\w.$-])(?<name>[\w.-]{1,200})%3D(?<value>[^\s%&"']+)`), assigned, option]
const headers = [/\bAuthorization["']?\s*[:=]\s*[["']*(?:(?:Token|ApiKey|Digest|Negotiate|NTLM|Bearer|Basic|AWS4-HMAC-SHA256)\s+)?(?<value>[^\s"',\]]{6,})/dgi, /\b(?:Set-)?Cookie["']?\s*[:=]\s*[["']*(?<value>[^\s"'\]=;]+=[^"'\]\r\n]*)/dgi, /[\s;+](?:connect\.sid|[\w-]{1,40}_session|\.ASPXAUTH)=(?<value>[^\s;&"']+)/dgi]
const personal = [/(?<value>(?<![\w.+-])(?!git@)[\w.+-]{1,64}(?:@|%40)[\w-]{1,63}(?:\.[\w-]{1,63}){0,4}\.[a-z]{2,24})(?![\w-])/dgi]
const phone = /(?<![\w.０-９+-])(?:\+81|\+\d{1,3}|\(?[0０])[\d０-９()（）‐－ー -]{7,18}[\d０-９](?![\w０-９-])/g, card = /(?<![\d-])(?:[3-6]|2[2-7])(?:\d[ -]?){10,17}\d(?![\d-])/g
const luhn = digits => [...digits].reverse().reduce((sum, c, i) => sum + (i % 2 ? (c * 2) % 10 + Math.floor(c / 5) : +c), 0) % 10 === 0
const connection = /(?:server|data source|host|endpoint|accountname|initial catalog|database|dbname|user id|uid|user)\s*=[^;\r\n]+[; ]/i, inConnection = /\b(?:password|pwd|accountkey|sharedaccesskey)\s*=\s*(?<value>[^;"'<>\s]+)/dgi

const settings = new Set(('env envrc flaskenv ini properties conf cnf cfg config yml yaml toml log txt csv tsv sh bash zsh ksh fish bashrc zshrc profile bat cmd mk tf tfvars hcl service htaccess pypirc netrc pgpass inventory').split(' '))
const prose = new Set('md markdown mdx rst adoc asciidoc org'.split(' '))
const CAPTIONS = /(?:^|\/)(?:locales?|i18n|l10n|lang|languages?|translations?|messages)\/|\.(?:po|pot|resx|strings|arb|xlf|xliff|ftl)$|(?:^|\/)[a-z]{2}(?:[-_][a-z]{2,4})?\.(?:json|ya?ml|properties|php)$/i
export const isTable = path => /\.(?:csv|tsv)$/i.test(path)
function kindOf(path, text) {
  const base = path.split('/').at(-1), endings = base.toLowerCase().split('.').slice(1)
  if (prose.has(kindName(path)) || /^(?:readme|license|changelog|contributing|authors|notice)$/i.test(base)) return 'prose'
  if (CAPTIONS.test(path)) return 'captions'
  if (!path) return 'code'
  if (/\.(?:json[5cl]?|webmanifest|ipynb|har)$/i.test(base)) return 'data'
  if (/\.(?:ba|da|k|z|fi)?sh$|\.(?:ba|z)shrc$/i.test(base) || /^#!.*\b(?:ba|da|k|z)?sh\b/.test(text)) return 'shell'
  const kept = !endings.length || endings.some(ending => settings.has(ending)) || /(?:docker|container)file/i.test(base)
  // In XML every value stands in quotation marks or between tags.
  return !kept ? 'code' : /^\s*</.test(text) ? 'markup' : 'settings'
}

// people: a log, data or a statement. notes: a sentence that an author wrote. head: the first line of a table that is shown in part.
function spans(text, { path = '', people = false, known = [], notes = false, head } = {}) {
  const found = [], kind = notes || people ? 'open' : kindOf(path, text), loose = people ? 'log' : { code: 'code', prose: 'code', open: 'code', captions: 'captions', data: 'data' }[kind]
  // What closes the text around a value is not a part of it.
  const add = (start, value) => {
    let kept = value.trimEnd()
    for (let last; (last = kept.at(-1)) && (last === '\\' || (')]}'.includes(last) && !kept.includes('([{'[')]}'.indexOf(last)])));) kept = kept.slice(0, -1)
    if (kept) found.push([start, start + kept.length])
  }
  const run = (rules, part, offset, { level, soft = loose } = {}) => {
    for (const one of rules) for (const { groups, indices } of part.matchAll(one)) if (isSecret(level ?? secrecy(groups.name ?? ''), groups.value.trim(), soft)) add(offset + indices.groups.value[0], groups.value)
  }
  run(formats, text, 0, { level: 9 }); run(shapes, text, 0, { level: 1 }); run(typed, text, 0, { level: 3, soft: undefined })

  const rows = text.split('\n'), starts = [0]
  for (const row of rows) starts.push(starts.at(-1) + row.length + 1)
  const { fenced, coded } = kind === 'prose' ? fences(rows) : {}
  for (const [from, to] of regions(rows, fenced)) {
    const part = rows.slice(from, to).join('\n'), at = starts[from], open = ['settings', 'shell', 'open'].includes(kind) || fenced?.has(from)
    run(beside, part, at)
    // Text inside quotation marks may be a header, an address or a command of its own.
    for (const { groups, indices } of part.matchAll(/(?<q>["'`])(?<value>(?:\\.|(?!\k<q>)[^\\\r\n])+)\k<q>/dg)) if (keyword.test(groups.value) && /[:=]/.test(groups.value)) run([assigned, header], groups.value, at + indices.groups.value[0], { soft: 'code' })
    // The options of PowerShell need no quotation marks either.
    if (people) run(reported, part, at)
    // In a shell the value ends with the word. A line of settings belongs to it as a whole.
    else if (open && !notes) run(kind === 'shell' ? plain.slice(1) : plain, part, at, { soft: undefined })
    else if (notes || /\.psm?1$/i.test(path)) run([option], part, at)
    if (people) run(headers, part, at, { level: 9 })
    for (let i = from; i < to; i++) {
      if (!keyword.test(rows[i])) continue
      if (kind === 'prose' && !fenced.has(i) && !coded.has(i)) { inSentence(rows[i], starts[i], add); inCells(rows[i], starts[i], add) }
      nearName(rows[i], starts[i], add, { whole: kind === 'settings' || kind === 'shell' || Boolean(fenced?.has(i)), spoken: notes || people })
      if (connection.test(rows[i])) run([inConnection], rows[i], starts[i], { level: 3, soft: undefined })
    }
  }
  if (!['code', 'captions', 'shell', 'markup', 'data'].includes(kind)) inColumns(rows, starts, head, add, kind === 'prose' ? i => fenced.has(i) : () => true)
  if (people) {
    run(personal, text, 0, { level: 9 })
    for (const match of text.matchAll(card)) if (luhn(match[0].replace(/\D/g, ''))) add(match.index, match[0])
    for (const match of text.matchAll(phone)) if (/^(?:0[1-9]\d{8,9}|81[1-9]\d{8,9}|(?!0|81)\d{10,13})$/.test(match[0].normalize('NFKC').replace(/\D/g, '')) && /^[+(0０]/.test(match[0])) { const open = /^\((?!.*\))/.test(match[0]) ? 1 : 0; add(match.index + open, match[0].slice(open)) }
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

// Most lines name no secret. Look only at those that do, with a few lines around them for names and values on different lines.
function* regions(rows, fenced) {
  let from = -1, to = 0
  // Settings shown in a document are read apart from the text around them.
  const split = function* () { for (let i = from + 1, start = from; i <= to; i++) if (i === to || (fenced && fenced.has(i) !== fenced.has(start))) { yield [start, i]; start = i } }
  for (const [i, row] of rows.entries()) {
    if (!keyword.test(row)) continue
    if (from >= 0 && i - 3 > to) { yield* split(); from = -1 }
    if (from < 0) from = Math.max(0, i - 3, to)
    to = Math.min(rows.length, i + 5)
  }
  if (from >= 0) yield* split()
}

// Lines of a document that show settings or commands. A program in another language is treated as code.
function fences(rows) {
  const fenced = new Set(), coded = new Set()
  let open = null
  rows.forEach((row, i) => { const mark = /^\s*(?:```|~~~)\s*(\w*)/.exec(row); if (mark) open = open === null ? mark[1].toLowerCase() : null; else if (open !== null) (/^(?:|sh|bash|zsh|shell|console|bat|cmd|ya?ml|ini|env|dotenv|properties|toml|conf|dockerfile|text|txt)$/.test(open) ? fenced : coded).add(i) })
  return { fenced, coded }
}

// A generated value in the same line as such a name belongs to it, whatever stands between them: getenv("DB_PASSWORD", "…"), SetEnv, a declaration.
function nearName(row, offset, add, { whole, spoken }) {
  const named = [...row.matchAll(/[\w.$@-]{2,200}|[^\s\x00-\x7f]{2,40}/g)].some(({ 0: name }) => name !== 'pass' && name.split('.').some(secrecy))
  const places = !named ? [] : whole ? [[0, row]] : [...row.matchAll(/(?<q>["'`])(?<text>(?:\\.|(?!\k<q>)[^\\])+)\k<q>/dg)].map(({ groups, indices }) => [indices.groups.text[0], groups.text])
  if (spoken) places.push(...[...row.matchAll(rule(SPOKEN + String.raw`(?:は|が)\s*(?<value>[!-~]{6,})`))].map(({ groups, indices }) => [indices.groups.value[0], groups.value]))
  for (const [start, part] of places) for (const { 0: token, index } of part.matchAll(/(?:(?!["'`<>()[\]{}|,;=:]|&\w+=)[!-~]){6,}(?:={1,2}(?![\w"'`$({[]))?/g)) {
    const lead = /^[-+*/\\.@$]*/.exec(token)[0].length
    if (looksMade(token.slice(lead)) && !secrecy(token)) add(offset + start + index + lead, token.slice(lead))
  }
}

// "- password: `…` (production)" gives a value, "password: must hold a digit" does not.
const sentence = [rule(String.raw`(?<![\w.$@/-])(?<name>[\w.-]{1,200})[*_\x60]{0,3}\s*[:：=＝]\s*(?<tick>(?:\*\*|_)?[\x60"「]?)(?<value>(?![*&])[!-~]{4,200}?)(?=(?<end>[\x60"」*]|\s*$|\s*[^\x00-\x7f]|\s+[/|(])|\s)`, 'dgi')]
function inSentence(row, offset, add) {
  for (const { groups, indices } of row.matchAll(sentence[0])) if (isSecret(groups.name === 'pass' ? 1 : secrecy(groups.name), groups.value, 'code') && (groups.tick || groups.end !== undefined || looksMade(groups.value))) add(offset + indices.groups.value[0], groups.value)
}
// | DB_PASSWORD | … |
function inCells(row, offset, add) {
  if (!/^\s*\|/.test(row)) return
  let name = 0
  for (const { 0: cell, index } of row.matchAll(/[^|]+/g)) {
    const text = cell.trim().replace(/^[*_`]+|[*_`]+$/g, '')
    if (name && isSecret(name, text, 'code') && !/\s/.test(text)) add(offset + index + cell.indexOf(text), text)
    name = secrecy(text)
  }
}
// A column whose heading names a secret: CSV, the output of a query, a table of a document.
function inColumns(rows, starts, head, add, separated) {
  let heading = null
  const parse = (row, mark) => { const cells = []; let at = 0; for (const cell of row.split(mark)) { cells.push([at, cell]); at += cell.length + 1 } return cells }
  const open = (row, next = '-', listed = true) => { for (const mark of [...(/^[\s|:+-]*-[\s|:+-]*$/.test(next) ? ['|'] : []), ...(listed ? ['\t', ','] : [])]) { const cells = parse(row, mark).map(([, cell]) => cell.trim().replace(/^["'`*]+|["'`*]+$/g, '')); if (cells.length > 1 && cells.some(secrecy) && cells.every(cell => cell.length <= 60 && !/[:=()[\]{}<>'"/;]|(?:\S+\s+){4}/.test(cell))) return { mark, count: cells.length, secret: cells.map(secrecy) } } return null }
  if (head) heading = open(head)
  rows.forEach((row, i) => {
    const cells = heading && parse(row, heading.mark)
    if (!heading || cells.length !== heading.count) { if (keyword.test(row)) heading = open(row, rows[i + 1] ?? '', separated(i)); else if (heading && row.trim() && !/^[\s+|-]+$/.test(row)) heading = null; return }
    for (const [k, [at, cell]] of cells.entries()) {
      const text = cell.trim().replace(/^["'`]|["'`]$/g, '')
      if (heading.secret[k] && isSecret(heading.secret[k], text, heading.mark === '|' ? 'code' : undefined)) add(starts[i] + at + cell.indexOf(text), text)
    }
  })
}

// Line breaks survive, so line numbers still match the original.
export function mask(text, options = {}) {
  let result = '', position = 0
  for (const [start, end] of spans(text, options)) {
    result += text.slice(position, start) + text.slice(start, end).split('\n').map(part => part.trim() ? HIDDEN : part).join('\n')
    position = end
  }
  return result + text.slice(position)
}

// A patch puts a sign before every line and repeats a line of the file after "@@". Look at the lines without them, once as they were
// and once as they became, because a name on one line may belong to an old and a new value below it.
export function maskPatch(patch, { path, known }) {
  let inside = false
  const rows = patch.split('\n').map(line => {
    const head = /^@@ .*? @@ ?/.exec(line)?.[0]
    inside ||= Boolean(head)
    const sign = head ?? (inside && /^[ +-]/.test(line) ? line[0] : inside ? '' : line)
    return [sign, line.slice(sign.length)]
  })
  const shown = rows.map(([, body]) => body)
  for (const other of ['+', '-']) {
    const mine = rows.flatMap(([sign], i) => sign === other ? [] : [i]), body = mine.map(i => rows[i][1]).join('\n')
    mask(isEnvFile(path) ? hideValues(body) : body, { path, known }).split('\n').forEach((line, k) => { if (rows[mine[k]][0] !== ' ' || line !== rows[mine[k]][1]) shown[mine[k]] = line })
  }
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

// What stands behind each "****" of a line.
export function hiddenIn(line, shown) {
  const parts = shown.split(HIDDEN), found = []
  let at = parts[0].length
  for (const part of parts.slice(1)) {
    const end = part ? line.indexOf(part, at) : line.length
    if (end < at) return []
    found.push(line.slice(at, end))
    at = end + part.length
  }
  return found.filter(isPeculiar)
}

// A long line was stored in part, with "…" where it was cut.
export const recallPart = text => recall(text.replace(/^…/, HIDDEN).replace(/…$/, HIDDEN))

// In a sentence, a value without quotation marks counts only when it looks generated. Names such as parseJwt2 are code.
const written = rule(NAME + String.raw`(?:\s*[:=]\s*|\s+(?:is|was)\s+)(?<value>(?=[^\s"',;&()]*[A-Za-z])(?=[^\s"',;&()]*\d)[^\s"',;&()]{8,})`, 'gi')
export const hasSecret = (text, known = []) => spans(text, { known, notes: true }).length > 0 || [...text.matchAll(written)].some(({ groups }) => secrecy(groups.name) && isSecret(1, groups.value))

// A value that nobody writes by chance, so meeting it again means the same secret.
export const isPeculiar = value => looksMade(value) || (value.length >= 12 && !isWords(value)) || (value.length >= 16 && /^[A-Za-z]+$/.test(value)) || (value.length >= 6 && /[A-Za-z]\d|\d[A-Za-z]/.test(value) && !/^[A-Za-z]+\d$/.test(value))

// Values from environment files, used only to notice them elsewhere. Never printed.
export function knownSecrets(files) {
  const values = new Set()
  for (const file of files) {
    let content
    try { content = statSync(file).size <= 1024 * 1024 && decode(readFileSync(file))?.text } catch { continue }
    for (const row of (content || '').split(/\r?\n/)) {
      const [, name = '', right = ''] = /^\s*#?\s*(?:export\s+)?([\w.]+)\s*=\s*(.*?)\s*$/.exec(row) ?? [], value = /^(["'])(.*?)\1/.exec(right)?.[2] ?? right.replace(/\s+#.*$/, '')
      // A plain word such as "postgres" says little and would block every mention of the word. A long mixture is a secret under any name.
      if (secrecy(name) ? isSecret(3, value) && isPeculiar(value) : value.length >= 12 && !value.includes('://') && looksMade(value) && [/[a-z]/, /[A-Z]/, /\d/].every(kind => kind.test(value))) values.add(value)
      for (const inner of spansOf(right || row, { path: 'a.txt' })) if (looksMade(inner)) values.add(inner)
    }
  }
  return [...values]
}
