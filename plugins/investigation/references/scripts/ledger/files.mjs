// Paths, decoding and line extraction. Read-only with respect to the investigated files.
import { createHash } from 'node:crypto'
import { lstatSync, readFileSync, readlinkSync, realpathSync } from 'node:fs'
import { dirname, extname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { commentsIn, kindName } from './comments.mjs'

export class InputError extends Error {}
export function need(ok, message) {
  if (!ok) throw new InputError(message)
}
export const digest = data => createHash('sha256').update(data).digest('hex')

export const LIMITS = { lines: 60, chars: 4000, logLines: 20, fileBytes: 5 * 1024 * 1024, taskBytes: 500 * 1024 * 1024 }

// Windows sends the name of the user and a hash of the password to a computer that a path names. Slashes of both kinds lead there.
const device = /^(?:[\\/]{2}[?.]|[\\/]\?\?)[\\/]+/
export function computerIn(path) {
  if (device.test(path)) { const rest = path.replace(device, ''); return /^[a-z]:(?:[\\/]|$)/i.test(rest) ? null : /^unc[\\/]+([^\\/]+)/i.exec(rest)?.[1].toLowerCase() ?? '?' }
  const name = /^[\\/]{2,}([^\\/]+)/.exec(path)?.[1].toLowerCase() ?? null
  return /^wsl(?:\$|\.localhost)$/.test(name) ? null : name
}
// A link on the way leads there as well, so look at every step without following it. Null when the path stays on this machine.
export function serverOf(path, steps = 0) {
  if (process.platform !== 'win32') return null
  const full = resolve(path), named = steps > 20 ? '?' : computerIn(path) ?? computerIn(full)
  if (named) return named
  const parts = full.split(sep)
  for (let i = 1; i < parts.length; i++) {
    const at = parts.slice(0, i + 1).join(sep)
    let target
    try { target = lstatSync(at, { throwIfNoEntry: false })?.isSymbolicLink() && readlinkSync(at) } catch { continue }
    if (target) return serverOf(join(resolve(dirname(at), target), ...parts.slice(i + 1)), steps + 1)
  }
  return null
}
// Where the user has opened the session is the user's own choice. Another computer is not, when only a text names it.
export const isNear = path => { const server = serverOf(path); return !server || server === serverOf('.') }

// Notes arrive as JSON, where "src\bin" silently becomes a control character.
export function cleanPath(value) {
  need(typeof value === 'string' && value.trim(), 'path is required')
  need(!/[\x00-\x1f\x7f]/.test(value), 'path contains a control character. Use "/" as the separator')
  const path = value.replaceAll('\\', '/').replace(/^(?:\.\/)+/, '').replace(/\/+$/, '')
  need(path && !path.startsWith('/') && !path.startsWith('~') && !/^[a-z]:/i.test(path), 'path must be relative to the root')
  need(path.split('/').every(part => part && part !== '.' && part !== '..' && !part.includes(':')), 'invalid path: ' + path)
  return path
}

// Another program holds the file, or this user may not read it or its folder.
export const CLOSED = new Set(['EBUSY', 'EPERM', 'EACCES', 'ENAMETOOLONG', 'EIO'])
function openly(read) {
  try { return read() } catch (error) { need(!CLOSED.has(error.code), 'this file cannot be opened now. Another program may hold it, or it may not be read by this user'); throw error }
}

// Links and junctions are refused, so a repository cannot redirect a read outside itself.
// The returned spelling is the one on disk, even on a case-insensitive file system.
export function locate(root, value) {
  const wanted = cleanPath(value)
  let current = root
  for (const part of wanted.split('/')) {
    current = join(current, part)
    const info = openly(() => lstatSync(current, { throwIfNoEntry: false }))
    need(info, 'file not found: ' + wanted)
    need(!info.isSymbolicLink(), 'links are not followed: ' + wanted)
  }
  const full = openly(() => realpathSync.native(current))
  const inner = relative(root, full)
  need(inner && !isAbsolute(inner) && inner.split(sep)[0] !== '..', 'path leaves the root: ' + wanted)
  return { path: inner.split(sep).join('/'), full, info: lstatSync(full) }
}

// The same question for many files at once: does a link stand anywhere above this folder?
export function linkFinder(root) {
  const known = new Map([['.', false]])
  return function behindLink(dir) {
    if (!known.has(dir)) known.set(dir, lstatSync(join(root, dir)).isSymbolicLink() || behindLink(dirname(dir)))
    return known.get(dir)
  }
}

// Environment files show which keys are set, never their values.
const example = /(?:^|[._-])(?:example|sample|template|dist|defaults?)(?:\.env)?$/
const nameOf = path => path.split('/').at(-1).toLowerCase().replace(/[. ]+$/, '')
export const isEnvFile = path => /^(?:\.env(?:rc|~|[._-].+)?|.+\.env|env\.(?:prod(?:uction)?|stag(?:ing|e)|stg|dev(?:elopment)?|local|test)(?:\..+)?)$/.test(nameOf(path)) && !example.test(nameOf(path))
export function hideValues(text) {
  let open = null
  return text.split('\n').map(line => {
    // A value in quotation marks may go on over the next lines.
    if (open) { if (line.includes(open)) open = null; return line.trim() ? '****' : line }
    const [, name, value] = /^(\s*#?\s*(?:export\s+)?[\w.]+\s*=)(.*)$/.exec(line) ?? []
    if (name === undefined) return /^\s*(?:#|$)/.test(line) ? line : '****'
    const [, mark, rest] = /^\s*(["'`])(.*)$/.exec(value) ?? []
    if (mark && !rest.replaceAll('\\' + mark, '').includes(mark)) open = mark
    return name + (value.trim() ? '****' : '')
  }).join('\n')
}
export function isSecretFile(path) {
  const name = nameOf(path)
  return /\.(?:pem|key|p12|pfx|jks|keystore|ppk|kdbx|tfstate(?:\.backup)?)$/.test(name) || /(?:^|\/)(?:\.docker\/config\.json|\.kube\/config)$/i.test(path) ||
    /^id_(?:rsa|dsa|ecdsa|ed25519)$/.test(name) ||
    /^(?:credentials?|secrets?)(?:\.(?:json|ya?ml|toml|ini|xml|txt|properties|conf|config))?$/.test(name) ||
    /^(?:\.npmrc|\.netrc|_netrc|\.pgpass|pgpass\.conf|\.my\.cnf|\.mylogin\.cnf|\.pypirc|\.git-credentials|\.dockercfg|\.htpasswd|\.vault[-_](?:token|pass(?:word)?)|kubeconfig)$/.test(name) ||
    /^service-?account.*\.json$/.test(name) ||
    // Files that hold nothing but one password, as containers use them
    /(?:^|[._-])(?:password|passwd|secret|token)s?\.txt$/.test(name) || /(?:^|\/)secrets?\/[^/.]+(?:\.txt)?$/i.test(path)
}

const assets = new Set(('png jpg jpeg gif ico webp avif bmp tif tiff psd ai zip gz tgz 7z rar tar bz2 xz jar war ear dll exe so dylib ' +
  'pdb obj o a lib class pyc woff woff2 ttf otf eot mp3 mp4 mov avi wav ogg webm db sqlite mdb accdb nupkg snk bin').split(' '))
const office = new Set('pdf xls xlsx doc docx ppt pptx'.split(' '))
const extension = path => extname(path).slice(1).toLowerCase()
export const isAsset = path => assets.has(extension(path))
// People write names into these too, but a text search cannot see them.
export const isOffice = path => office.has(extension(path))

// Short EUC-JP text also decodes as Shift_JIS, so EUC-JP goes first. The decoders turn some bytes of the
// other encoding into C1 control characters or half-width kana instead of failing. Prefer a reading without them.
const order = ['utf-8', 'euc-jp', 'shift_jis']
const doubt = result => !result || (result.encoding !== 'utf-8' && /[\u0080-\u009f]/.test(result.text)) ? 2 :
  result.encoding === 'euc-jp' && /[\uff61-\uff9f]/.test(result.text) ? 1 : 0
export function decode(bytes, label) {
  const attempt = (name, part = bytes) => {
    try { return { text: new TextDecoder(name, { fatal: true }).decode(part), encoding: name } } catch { return null }
  }
  if (label) {
    need(/^[a-z0-9_-]{3,20}$/i.test(label), 'invalid encoding name')
    // A named encoding is taken at its word. One broken byte must not make a whole log unreadable.
    try { return attempt(label.toLowerCase()) ?? { text: new TextDecoder(label).decode(bytes), encoding: label.toLowerCase(), lossy: true } } catch { need(false, 'unknown encoding: ' + label) }
  }
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return attempt('utf-16le')
  if (bytes[0] === 0xfe && bytes[1] === 0xff) return attempt('utf-16be')
  if (bytes.subarray(0, 8192).includes(0)) return null
  if (bytes.includes(Buffer.from([0x1b, 0x24]))) {
    const jis = attempt('iso-2022-jp')
    if (jis) return jis
  }
  const readings = order.map(name => attempt(name))
  // A log is often cut in the middle of a character, and one bad byte does not make a file Shift_JIS.
  // In another encoding, bytes that happen to spell a Japanese character in UTF-8 are rare among those that do not.
  if (!readings[0]) {
    const text = new TextDecoder().decode(bytes), good = (text.match(/[\u3000-\u9fff\uff00-\uffef]/g) ?? []).length
    if (good >= 3 && good >= (text.match(/\ufffd/g) ?? []).length) return { text, encoding: 'utf-8', lossy: true }
  }
  const [, euc, sjis] = readings, best = readings.find(result => doubt(result) === 0) ?? readings.find(result => doubt(result) === 1) ?? null
  // Half-width kana in Shift_JIS also spell rare kanji in EUC-JP. Without any hiragana both stay possible, so a search looks at both.
  const other = best === euc && sjis && !/[\u3040-\u309f]/.test(euc.text) && /^[\x00-\x7f\uff61-\uff9f]*$/.test(sjis.text) ? { other: sjis.text } : {}
  return best && { ...best, ...other }
}

// Whatever the encoding is: the same bytes give the same text, and words of ASCII can be read in it.
export const anyText = bytes => (decode(bytes) ?? decode(bytes, 'latin1')).text
export const unify = text => text.replaceAll('\r\n', '\n')
export function toLines(text) {
  const lines = unify(text).split('\n')
  if (lines.at(-1) === '') lines.pop()
  return lines
}

export function parseRange(value) {
  const match = /^(\d{1,8})(?:-(\d{1,8}))?$/.exec(Array.isArray(value) ? value.join('-') : String(value ?? '').trim())
  need(match, 'lines must look like "120" or "120-145"')
  const from = Number(match[1])
  const to = match[2] === undefined ? from : Number(match[2])
  need(from >= 1 && to >= from, 'lines must start at 1 and must not be reversed')
  return [from, to]
}

// Repository content as the rest of the scripts may see it.
export function contentOf(path, bytes, encoding) {
  need(!isSecretFile(path), 'files that hold secrets are neither quoted nor searched: ' + path)
  const result = decode(bytes, encoding)
  need(result, 'cannot decode this file. Give "encoding", or treat it as binary: ' + path)
  // `whole` is for comparing in memory only. What is shown or stored comes from `text`.
  const whole = unify(result.text)
  return { ...result, whole, text: isEnvFile(path) ? hideValues(whole) : whole }
}

export function readFile(full, limit) {
  const info = openly(() => lstatSync(full))
  need(info.isFile(), 'not a regular file')
  need(info.size <= limit, `file is larger than ${Math.floor(limit / 1024 / 1024)} MB. Put the part that matters into inputs/ and quote it there, with "origin" naming the whole file`)
  return openly(() => readFileSync(full))
}

// Keep a window of a large log. The rest of the file is never decoded.
export function sliceLines(bytes, from, to, margin = 200) {
  const first = Math.max(1, from - margin)
  let line = 1, start = first === 1 ? 0 : -1, end = bytes.length, position = -1
  while ((position = bytes.indexOf(10, position + 1)) !== -1) {
    line++
    if (line === first) start = position + 1
    if (line === to + margin + 1) { end = position + 1; break }
  }
  need(start >= 0, 'line ' + from + ' is past the end of the file')
  return { bytes: bytes.subarray(start, end), first }
}

// In JSON the comma behind an entry only says that another one follows.
export const settle = (path, line) => /\.(?:json[5c]?|jsonl|webmanifest|har)$/i.test(path) ? line.replace(/,(?=\s*$)/, '') : line

const documents = new Set('md markdown mdx txt text rst adoc asciidoc org log tex ltx textile wiki rtf puml plantuml pu wsd mmd mermaid drawio dot gv bpmn'.split(' '))
// A page, a table or an API description in a folder of documents says what was meant. A program there runs all the same.
const shelf = /^(?:(?!(?:src|app|lib|web|www|public|views?|pages|templates?|resources|static)\/)[^/]+\/)?(?:docs?|documents?|documentation|manuals?|設計[^/]*|仕様[^/]*|要件[^/]*|資料|文書|ドキュメント|マニュアル)\//i, paper = new Set('html htm xml svg csv tsv json yaml yml ipynb'.split(' '))
// A document or a comment shows intent. Only what runs shows behaviour.
export function natureOf(path, lines, from = 1, to = lines.length) {
  const name = path.split('/').at(-1).toLowerCase(), ext = kindName(path)
  // Tools read these, whatever their ending says.
  if (/\.txt$/.test(name) && ext !== 'txt') return 'code'
  if (documents.has(ext) || (paper.has(ext) && shelf.test(path)) || /^(?:readme|license|changelog|contributing|authors|notice)$/.test(ext)) return 'document'
  // Nothing loads an example or a leftover copy.
  if (/\.(?:example|sample|bak|orig|old)(?:\.[a-z0-9]+)?$/.test(name)) return 'document'
  const silent = commentsIn(path, lines), written = lines.flatMap((line, i) => i >= from - 1 && i < to && line.trim() ? [i] : [])
  return written.length && written.every(i => silent.has(i)) ? 'comment' : 'code'
}
