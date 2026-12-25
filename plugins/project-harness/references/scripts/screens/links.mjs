// The parts of the documents that this plugin keeps, each between two marker lines. Everything outside them is
// the user's and stays byte for byte, line endings and a byte order mark included.
import { posix } from 'node:path'
import { Invalid, indexFile, pathsOf, refs, validId } from './registry.mjs'

const marker = (kind, end) => `<!-- project-harness:${kind}:${end} -->`
// A name in Markdown, and the same name as the target of a link.
const label = text => text.replace(/[\\[\]`*<>]/g, '\\$&')
const target = path => path.replace(/[\x00-\x20%#?()<>"[\]\\`|^{}]/g, c => '%' + c.charCodeAt(0).toString(16).padStart(2, '0').toUpperCase())
const linkTo = (from, to) => target(posix.relative(posix.dirname(from), to))
const link = (from, to, text) => `[${label(text)}](${linkTo(from, to)})`

// The lines of a text with their offsets. A line keeps its own line break.
function lines(text) {
  let start = 0
  return (text.match(/[^\n]*\n|[^\n]+$/g) ?? []).map(raw => {
    const line = { text: raw.replace(/\r?\n$/, ''), start, end: start + raw.length }
    start = line.end
    return line
  })
}

// The section of a kind: undefined when no marker is there, and an error when the markers do not make one pair.
export function findSection(text, kind) {
  const rows = lines(text)
  const at = end => rows.flatMap((row, i) => row.text.replace(/^\uFEFF/, '').trim() === marker(kind, end) ? [i] : [])
  const [begin, end] = [at('begin'), at('end')]
  if (!begin.length && !end.length) return undefined
  if (begin.length !== 1 || end.length !== 1 || begin[0] > end[0]) {
    throw new Invalid('管理欄の目印が壊れている（' + marker(kind, 'begin') + ' と ' + marker(kind, 'end') + ' は 1 組だけ、この順に置く）')
  }
  return { rows, begin: begin[0], end: end[0], body: rows.slice(begin[0] + 1, end[0]).map(row => row.text) }
}
export const outside = (text, kind) => {
  const section = findSection(text, kind)
  return section ? text.slice(0, section.rows[section.begin].start) + text.slice(section.rows[section.end].end) : text
}

// The sentence of authoring-spec.md, section 1.1, that a specification has until it is implemented. Like the status it
// tells how far the work is, and nothing about a screen.
const agreement = '> **注記**: 本書は合意ベース（ユーザとの対話・提供資料に基づく記載）であり、実装による検証を経ていない。'
// The two lines that a document of a screen gets, and any others in its section. A person who adds one there has written
// something about the screen.
const mockLine = id => `- モック　[${id}.html](${screenTargets(id).html})`
const imageLine = id => `![画面イメージ](${screenTargets(id).png})`
function written(line) {
  try {
    const id = decodeURIComponent(/\/([^/]+)\.(?:html|png)\)$/.exec(line)?.[1] ?? '')
    return validId(id) && [mockLine(id), imageLine(id)].includes(line.replace(/^[*+] /, '- '))
  } catch { return false }
}
export const foreignLines = text => (findSection(text, 'links')?.body ?? []).map(line => line.trim()).filter(line => line && !written(line))
// What a document says: without the section kept here, what a specification tells about its own state, and the form of
// its line ends and empty lines. undefined while the marks are broken.
export function bodyOf(text, kind) {
  let body
  try { body = [outside(text, kind), ...(kind === 'links' ? foreignLines(text) : [])].join('\n') } catch { return undefined }
  body = body.replace(/^\uFEFF/, '').replaceAll('\r\n', '\n')
  if (kind === 'screens') body = body.replace(/^---\n[\s\S]*?\n---(?:\n|$)/, '').replace(agreement, '')
  return body.replace(/\n{3,}/g, '\n\n').trim()
}

// The lines of a section in the form that all formatters agree on: without empty lines, without padding in a table,
// and with one width for its delimiter row.
export const cells = line => line.split(/(?<!\\)\|/).slice(1, -1).map(cell => cell.trim())
const plainRow = line => /^\s*\|/.test(line) ? '| ' + cells(line).map(cell => /^:?-+:?$/.test(cell) ? '---' : cell).join(' | ') + ' |' : line.trim()
export const plainRows = lines => lines.map(plainRow).filter(Boolean)
// The screens that have a row of their own.
export const idsIn = lines => [...new Set(lines.map(line => cells(line)[0]).filter(validId))]

// The text with the given lines in its section, or as it is when they are there already in another layout. No lines
// take the section away, together with the empty line that was put before it, unless that one parts what is left.
export function withSection(text, kind, body) {
  const eol = text.includes('\r\n') ? '\r\n' : '\n'
  const section = findSection(text, kind)
  if (!section) {
    if (!body) return text
    const gap = !text ? '' : (text.endsWith('\n') ? '' : eol) + eol
    return text + gap + [marker(kind, 'begin'), '', ...body, '', marker(kind, 'end')].join(eol) + eol
  }
  const { rows, begin, end } = section
  if (body) {
    if (plainRows(section.body).join('\n') === plainRows(body).join('\n')) return text
    return text.slice(0, rows[begin].end) + ['', ...body, ''].map(line => line + eol).join('') + text.slice(rows[end].start)
  }
  const first = begin > 0 && rows[begin - 1].text === '' && !rows[end + 1]?.text ? begin - 1 : begin
  return text.slice(0, rows[first].start) + text.slice(rows[end].end)
}

// What stands for a file that a table cannot link to.
export const absent = { spec: '欠落', screen: '欠落', html: '未作成', png: '未撮影', lost: '欠落' }
const header = ['| 画面 ID | 機能仕様 | 画面設計書 | モック | 画像 |', '|---|---|---|---|---|']
const noScreens = '登録された画面はない。'

// One row for each screen. exists tells which of its files are there, and lost which recorded ones are gone.
export function indexRow(entry, exists, lost) {
  const paths = { spec: refs + entry.spec, ...pathsOf(entry.id) }
  const cell = kind => exists[kind] ? link(indexFile, paths[kind], kind === 'spec' ? entry.spec : posix.basename(paths[kind])) :
    lost?.[kind] ? absent.lost : absent[kind]
  return ['', entry.id, cell('spec'), cell('screen'), cell('html'), cell('png'), ''].join(' | ').trim()
}
export const indexBody = rows => rows.length ? [...header, ...rows] : [noScreens]

// Where a specification leads to the documents of its screens. exists tells whether the document of an ID is there.
export function specBody(spec, ids, exists) {
  if (!ids.length) return null
  return ['## 画面', '', '画面ごとの表示・操作・状態は、画面設計書を正本とする。', '', '| 画面 ID | 画面設計書 |', '|---|---|',
    ...ids.map(id => `| ${id} | ${exists(id) ? link(refs + spec, pathsOf(id).screen, pathsOf(id).screen) : absent.screen} |`)]
}

// The links of a screen's document to its mock and image, unless its own text already has them.
export const screenTargets = id => {
  const { screen, html, png } = pathsOf(id)
  return { html: linkTo(screen, html), png: linkTo(screen, png) }
}
export const hasLink = (text, to) => ['](' + to + ')', '](' + to + ' ', '](' + to + '#', '](<' + to + '>'].some(form => text.includes(form))
export function screenBody(id, text, exists) {
  const own = outside(text, 'links')
  const to = screenTargets(id)
  const body = []
  if (exists.html && !hasLink(own, to.html)) body.push(mockLine(id))
  if (exists.png && !hasLink(own, to.png)) body.push(...(body.length ? [''] : []), imageLine(id))
  return body.length ? body : null
}

// The entry of the screen list in the index of references/, in the form that the index already has.
export const parentLink = '](design/README.md)'
export function withParentEntry(text) {
  if (text.includes(parentLink)) return text
  const eol = text.includes('\r\n') ? '\r\n' : '\n'
  const rows = lines(text)
  const last = pattern => rows.findLast(row => pattern.test(row.text))
  const item = last(/^\s*[-*+] .*\]\([^()\s/]+\/README\.md\)/)
  const row = item ? undefined : rows.findLast(({ text }) => text.trimEnd().endsWith('|') && /^\s*\|.*\]\([^()\s/]+\/README\.md\)/.test(text))
  const at = item ?? row
  let line = '- [画面一覧' + parentLink
  if (item) line = /^\s*[-*+] /.exec(item.text)[0] + line.slice(2)
  if (row) {
    const width = row.text.trim().split(/(?<!\\)\|/).length - 2
    const cells = ['`design/`', '画面一覧（画面ごとの機能仕様・画面設計書・モック・画像の対応）', '[design/README.md' + parentLink]
    // Another number of columns than the template has: the link alone, and empty cells after it.
    line = '| ' + (width === 3 ? cells : ['[画面一覧' + parentLink, ...Array(Math.max(width - 1, 0)).fill('')]).join(' | ') + ' |'
  }
  if (!at) return text + (text.endsWith('\n') ? '' : eol) + (text.trim() ? eol : '') + line + eol
  // The last line may have no line break of its own.
  const broken = text.slice(0, at.end).endsWith('\n')
  return text.slice(0, at.end) + (broken ? '' : eol) + line + (broken ? eol : '') + text.slice(at.end)
}
