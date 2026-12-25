// The registry of the managed screens. Everything here follows from its text alone: no file is read.
// The rules of the registry are in references/screen-spec.md.
import { sha256 } from '../project-files.mjs'

export const refs = '.agent/references/'
export const registryFile = refs + 'design/screens.json'
export const indexFile = refs + 'design/README.md'
export const parentFile = refs + 'README.md'
export const templates = { tokens: 'mocks/_tokens.html', layout: 'mocks/_layout.html' }
// A project with this many screens has a registry of one or two MiB. Both limits also bound the work on a history
// that somebody else wrote.
export const maxRegistry = 4 * 1024 * 1024
export const maxScreens = 2000
// A page answers at most 500 requests in capture.py, so no capture has more files than that.
const maxResources = 500
const registryVersion = 1

// The reason is shown to the user.
export class Invalid extends Error {}
// Written by a later version of this plugin. What helps then is the opposite of what helps a broken registry.
export class Newer extends Invalid {}
function check(ok, reason) {
  if (!ok) throw new Invalid(reason)
}

const reserved = /^(con|prn|aux|nul|(com|lpt)[0-9\u00b9\u00b2\u00b3])$/i
// The rule of local-design.mjs and capture.py. tests/extra/design-ids.json holds the names that all of them
// have to accept and refuse.
export const validId = value => typeof value === 'string' &&
  /^[\p{L}\p{N}][\p{L}\p{N}_-]{0,79}$/u.test(value) && !reserved.test(value)
// Names that a file system without case would take for one file.
export const sameName = (a, b) => a.toLowerCase() === b.toLowerCase() ||
  (a.length === b.length && a.toUpperCase() === b.toUpperCase())

const plain = name => name.length <= 200 && !/[\\:*?"<>|\p{Cc}\u2028\u2029]/u.test(name) && !/^[. ]|[. ]$/.test(name) &&
  !reserved.test(name.split('.')[0])
// The main specification, from .agent/references/. One package level at most, as in structure-spec.md.
export function validSpec(value) {
  const match = typeof value === 'string' && /^specs\/(?:([^/]+)\/)?([^/]+)\.md$/.exec(value)
  if (!match) return false
  const [, folder, name] = match
  return (folder === undefined || (plain(folder) && folder.toLowerCase() !== 'archive')) &&
    plain(name) && name.toLowerCase() !== 'readme'
}

// The documents of a screen have fixed places. The registry never names an output.
export const pathsOf = id => ({ screen: `specs/screens/${id}.md`, html: `mocks/${id}.html`, png: `specs/assets/${id}.png` })

// Five of them are the digests of whole files. The two of a body tell a change of what the document says from one of
// its line ends, of the section kept in it or of the header of a specification.
const mockKeys = ['specSha256', 'specBodySha256', 'screenSha256', 'screenBodySha256', 'tokensSha256', 'layoutSha256', 'htmlSha256']
const captureKeys = ['htmlSha256', 'pngSha256', 'resources']
const order = (a, b) => a < b ? -1 : a > b ? 1 : 0
// The values of a record in their one order, without the digest of them all.
const valuesOf = {
  mock: mock => Object.fromEntries(mockKeys.map(key => [key, mock[key]])),
  capture: ({ htmlSha256, pngSha256, resources }) => ({ htmlSha256, pngSha256,
    resources: resources && resources.toSorted((a, b) => order(a.path, b.path)).map(({ path, sha256 }) => ({ path, sha256 })) })
}
const digestOf = (kind, record) => sha256(JSON.stringify(valuesOf[kind](record)))
// Whether the values of a record were recorded together. Git can put those of two branches side by side, and so can
// whoever settles a conflict or edits the file, and then nobody ever compared what the record says.
export const isWhole = (kind, record) => record.valuesSha256 === undefined || record.valuesSha256 === digestOf(kind, record)
const hash = value => typeof value === 'string' && /^[0-9a-f]{64}$/.test(value)
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const shown = value => JSON.stringify(String(value).slice(0, 60))
function keys(value, expected, name) {
  check(object(value), name + ' がオブジェクトでない')
  const found = Object.keys(value)
  for (const key of found) check(expected.includes(key), name + ' に知らないキー ' + shown(key) + ' がある')
  for (const key of expected) check(found.includes(key), name + ' にキー ' + key + ' がない')
}
const validResource = path => typeof path === 'string' && path.length <= 1000 && path.startsWith('mocks/') &&
  path.split('/').every(part => part && part !== '.' && part !== '..' && !/[\\:\p{Cc}\u2028\u2029]/u.test(part))
export function checkResources(resources, id, name) {
  check(Array.isArray(resources), name + ' が配列でない')
  check(resources.length <= maxResources, name + ' が多すぎる（' + maxResources + ' 件まで）')
  const seen = new Set()
  for (const item of resources) {
    keys(item, ['path', 'sha256'], name + ' の項目')
    check(validResource(item.path) && item.path !== pathsOf(id).html, name + ' のパス ' + shown(item.path) + ' を使えない')
    check(hash(item.sha256), name + ' の SHA-256 の形が違う')
    check(!seen.has(item.path), name + ' のパス ' + shown(item.path) + ' が重複している')
    seen.add(item.path)
  }
}

// JSON.parse keeps the last of two equal keys, which would hide the other.
function countKeys(value) {
  if (Array.isArray(value)) return value.reduce((sum, item) => sum + countKeys(item), 0)
  return object(value) ? Object.values(value).reduce((sum, item) => sum + 1 + countKeys(item), 0) : 0
}

export function parseRegistry(text) {
  let data
  try { data = JSON.parse(text.replace(/^\uFEFF/, '')) } catch { throw new Invalid('JSON として読めない') }
  check(object(data), 'オブジェクトでない')
  if (Number.isInteger(data.version) && data.version > registryVersion) {
    throw new Newer('台帳の版は ' + data.version + '、このプラグインが読めるのは ' + registryVersion + ' まで')
  }
  check(data.version === registryVersion, '版 ' + shown(data.version) + ' には対応していない（対応する版は ' + registryVersion + '）')
  keys(data, ['version', 'screens'], '台帳')
  check(Array.isArray(data.screens), 'screens が配列でない')
  check(data.screens.length <= maxScreens, '画面が多すぎる（' + maxScreens + ' 件まで）')
  let written = 0
  for (const [, key] of text.matchAll(/"(?:[^"\\]|\\.)*"(\s*:)?/g)) if (key) written++
  check(written === countKeys(data), '同じキーが重複している')
  const names = new Map()
  for (const entry of data.screens) {
    keys(entry, ['id', 'spec', 'mock', 'capture'], '画面の項目')
    const { id, spec, mock, capture } = entry
    check(validId(id), '画面 ID ' + shown(id) + ' を使えない')
    for (const key of [id.toLowerCase(), id.toUpperCase()]) {
      const other = names.get(key)
      check(other === undefined || !sameName(other, id),
        other === id ? '画面 ID ' + id + ' が重複している' : '画面 ID ' + other + ' と ' + id + ' は大文字と小文字だけが違う')
    }
    names.set(id.toLowerCase(), id).set(id.toUpperCase(), id)
    check(validSpec(spec), id + ' の主仕様 ' + shown(spec) + ' を使えない（specs/<機能>.md か specs/<パッケージ>/<機能>.md）')
    if (mock !== null) {
      keys(mock, [...mockKeys, 'valuesSha256'], id + ' の mock')
      for (const [key, value] of Object.entries(mock)) {
        check(hash(value) || (value === null && ['tokensSha256', 'layoutSha256'].includes(key)), id + ' の mock.' + key + ' の形が違う')
      }
    }
    if (capture !== null) {
      keys(capture, [...captureKeys, 'valuesSha256'], id + ' の capture')
      for (const key of ['htmlSha256', 'pngSha256', 'valuesSha256']) check(hash(capture[key]), id + ' の capture.' + key + ' の形が違う')
      if (capture.resources !== null) checkResources(capture.resources, id, id + ' の capture.resources')
    }
  }
  return data
}

// The one spelling of a registry, so that branches that add different screens merge by lines. The record of a mock or of
// an image is a line of its own: where two branches made the same one anew, Git stops and asks for one of them. A record
// that has a digest keeps it, right or wrong; a new one gets its own.
export function renderRegistry({ screens }) {
  const whole = (kind, record) => record && { ...valuesOf[kind](record), valuesSha256: record.valuesSha256 ?? digestOf(kind, record) }
  const entries = screens.toSorted((a, b) => order(a.id, b.id)).map(({ id, spec, mock, capture }) => Object.entries({
    id, spec, mock: whole('mock', mock), capture: whole('capture', capture)
  }).map(([key, value]) => '      ' + JSON.stringify(key) + ': ' + JSON.stringify(value)).join(',\n'))
  const body = entries.map(entry => '    {\n' + entry + '\n    }').join(',\n')
  return '{\n  "version": ' + registryVersion + ',\n  "screens": [' + (body && '\n' + body + '\n  ') + ']\n}\n'
}

// The folders above some paths, from the top down.
export const foldersOf = paths => new Set(paths.flatMap(path => path.split('/').slice(0, -1).map((_, i, parts) => parts.slice(0, i + 1).join('/'))))
// Those that managed files can lie in, whatever the screens are.
export const managedFolders = foldersOf([...Object.values(templates), ...Object.values(pathsOf('ID'))])
// The files that stand for the design and not for the product. Compared as whole names, never as patterns.
export function managedPaths({ screens }) {
  const paths = new Set(screens.length ? Object.values(templates) : [])
  for (const { id } of screens) for (const path of Object.values(pathsOf(id))) paths.add(path)
  return paths
}
