// Paths, decoding and line extraction. Read-only with respect to the investigated files.
import { createHash } from 'node:crypto'
import { lstatSync, readFileSync, realpathSync } from 'node:fs'
import { extname, isAbsolute, join, relative, sep } from 'node:path'

export class InputError extends Error {}
export function need(ok, message) {
  if (!ok) throw new InputError(message)
}
export const digest = data => createHash('sha256').update(data).digest('hex')

export const LIMITS = { lines: 60, chars: 4000, logLines: 20, fileBytes: 5 * 1024 * 1024, taskBytes: 500 * 1024 * 1024 }

// Notes arrive as JSON, where "src\bin" silently becomes a control character.
export function cleanPath(value) {
  need(typeof value === 'string' && value.trim(), 'path is required')
  need(!/[\x00-\x1f\x7f]/.test(value), 'path contains a control character. Use "/" as the separator')
  const path = value.replaceAll('\\', '/').replace(/^(?:\.\/)+/, '').replace(/\/+$/, '')
  need(path && !path.startsWith('/') && !path.startsWith('~') && !/^[a-z]:/i.test(path), 'path must be relative to the root')
  need(path.split('/').every(part => part && part !== '.' && part !== '..' && !part.includes(':')), 'invalid path: ' + path)
  return path
}

// Links and junctions are refused, so a repository cannot redirect a read outside itself.
// The returned spelling is the one on disk, even on a case-insensitive file system.
export function locate(root, value) {
  const wanted = cleanPath(value)
  let current = root
  for (const part of wanted.split('/')) {
    current = join(current, part)
    const info = lstatSync(current, { throwIfNoEntry: false })
    need(info, 'file not found: ' + wanted)
    need(!info.isSymbolicLink(), 'links are not followed: ' + wanted)
  }
  const full = realpathSync.native(current)
  const inner = relative(root, full)
  need(inner && !isAbsolute(inner) && inner.split(sep)[0] !== '..', 'path leaves the root: ' + wanted)
  return { path: inner.split(sep).join('/'), full, info: lstatSync(full) }
}

// Environment files show which keys are set, never their values.
const example = /\.(?:example|sample|template|dist|defaults?)$/
const nameOf = path => path.split('/').at(-1).toLowerCase().replace(/[. ]+$/, '')
export const isEnvFile = path => /^\.env(?:\..+)?$/.test(nameOf(path)) && !example.test(nameOf(path))
export const hideValues = text => text.split('\n').map(line => {
  const match = /^(\s*#?\s*(?:export\s+)?[\w.]+\s*=)(.*)$/.exec(line)
  if (match) return match[1] + (match[2].trim() ? '****' : '')
  return /^\s*(?:#|$)/.test(line) ? line : '****'
}).join('\n')
export function isSecretFile(path) {
  const name = nameOf(path)
  return /\.(?:pem|key|p12|pfx|jks|keystore|ppk|kdbx)$/.test(name) ||
    /^id_(?:rsa|dsa|ecdsa|ed25519)$/.test(name) ||
    /^(?:credentials?|secrets?)(?:\.(?:json|ya?ml|toml|ini|xml|txt|properties|conf|config))?$/.test(name) ||
    /^(?:\.npmrc|\.netrc|_netrc|\.pgpass|\.git-credentials|\.dockercfg|\.htpasswd)$/.test(name) ||
    /^service-?account.*\.json$/.test(name)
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
  // A log is often cut in the middle of a character. What is left still reads as UTF-8.
  if (!readings[0]) {
    let start = 0, end = bytes.length
    while (start < 3 && (bytes[start] & 0xc0) === 0x80) start++
    for (let i = 1; i <= 3 && i < end; i++) if (bytes[end - i] >= 0xc0) { end -= i; break }
    const cut = (start || end < bytes.length) && attempt('utf-8', bytes.subarray(start, end))
    // Three Japanese characters in a row of valid bytes do not happen by chance in another encoding.
    if (cut && (cut.text.match(/[\u3000-\u9fff\uff00-\uffef]/g) ?? []).length >= 3) return { ...cut, lossy: true }
  }
  return readings.find(result => doubt(result) === 0) ?? readings.find(result => doubt(result) === 1) ?? null
}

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
  const text = unify(result.text)
  return { ...result, text: isEnvFile(path) ? hideValues(text) : text }
}

export function readFile(full, limit) {
  const info = lstatSync(full)
  need(info.isFile(), 'not a regular file')
  need(info.size <= limit, 'file is larger than ' + Math.floor(limit / 1024 / 1024) + ' MB')
  return readFileSync(full)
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

const documents = new Set('md markdown mdx txt text rst adoc asciidoc org log'.split(' '))
const slash = 'cs js mjs cjs jsx ts mts cts tsx java go php swift kt kts scala c cc cpp h hpp m rs dart css scss less groovy gradle proto'
const hash = 'py rb sh bash zsh yml yaml toml properties conf cfg ini tf ps1 psm1 php r pl mk dockerfile makefile'
const markup = 'html htm xml xaml config csproj vbproj props targets vue svelte cshtml vbhtml razor aspx ascx master liquid svg'
const comment = new Map()
for (const ext of slash.split(' ')) if (ext !== 'css') comment.set(ext, [/^\/\//])
for (const ext of hash.split(' ')) comment.set(ext, [...(comment.get(ext) ?? []), ext === 'php' ? /^#(?!\[)/ : /^#(?!!)/, ...(/^(?:ini|conf|cfg)$/.test(ext) ? [/^;/] : [])])
for (const ext of markup.split(' ')) comment.set(ext, [/^\{%-?\s*comment\s*-?%\}/])
for (const ext of ['sql', 'lua']) comment.set(ext, [/^--/])
for (const ext of ['vb', 'bas', 'vbs']) comment.set(ext, [/^'/, /^rem\s/i])
// Comments that run over several lines, by how they open and close. Only openings at the start of a line count,
// because "src/*" inside a string opens nothing.
const blocks = [['/*', '*/', slash + ' sql'], ['<!--', '-->', markup], ['@*', '*@', 'cshtml vbhtml razor'], ['<%--', '--%>', 'aspx ascx master']]
function inBlock(lines, ext) {
  const kinds = blocks.filter(([, , exts]) => exts.split(' ').includes(ext))
  const found = new Set()
  let close = null
  lines.forEach((line, i) => {
    let rest = line.trim()
    if (!close) {
      const kind = kinds.find(([open]) => rest.startsWith(open))
      if (!kind) return
      close = kind[1]
      rest = rest.slice(kind[0].length)
    }
    const end = rest.indexOf(close)
    if (end < 0 || !rest.slice(end + close.length).trim()) found.add(i)
    if (end >= 0) close = null
  })
  return found
}

// A document or a comment shows intent. Only what runs shows behaviour.
export function natureOf(path, lines, from = 1, to = lines.length) {
  const name = path.split('/').at(-1).toLowerCase()
  const ext = extname(name).slice(1) || name
  // Tools read these, whatever their ending says.
  if (/^(?:cmakelists|robots|(?:.*[-_.])?(?:requirements|constraints)(?:[-_.].*)?)\.txt$/.test(name)) return 'code'
  if (documents.has(ext) || /^(?:readme|license|changelog|contributing|authors|notice)$/.test(ext)) return 'document'
  const patterns = comment.get(ext) ?? [], hidden = inBlock(lines, ext)
  const written = lines.map((line, i) => [line.trim(), i]).slice(from - 1, to).filter(([line]) => line)
  return written.length && written.every(([line, i]) => hidden.has(i) || patterns.some(p => p.test(line))) ? 'comment' : 'code'
}
