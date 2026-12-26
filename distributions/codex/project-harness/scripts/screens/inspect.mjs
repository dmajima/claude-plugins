// Compares the registry of the screens with the files of the work tree. Nothing is written, no history is
// read and no text of a document is printed. The codes are listed in references/screen-spec.md.
import { lstatSync, readdirSync } from 'node:fs'
import { join, posix } from 'node:path'
import { sha256, visible } from '../project-files.mjs'
import { stateFile } from '../sync-state.mjs'
import { absent, bodyOf, cells, findSection, hasLink, idsIn, indexBody, indexRow, outside, parentLink, plainRows, screenTargets, specBody } from './links.mjs'
import { Invalid, Newer, indexFile, isWhole, managedPaths, maxRegistry, parentFile, parseRegistry, pathsOf, refs, registryFile, sameName,
  templates, validId, validSpec } from './registry.mjs'

const MiB = 1024 * 1024
export const limits = { text: 8 * MiB, html: 16 * MiB, png: 64 * MiB, resource: 16 * MiB }
const maxEntries = 5000
const utf8 = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })

// [level, message, what to do next]
const texts = {
  'registry-invalid': ['error', '台帳を読めない', 'Git の履歴（git log -- ' + registryFile + '）から直前の内容を確認してから戻す。手で直したときは、もう一度検査する'],
  'registry-newer': ['error', '台帳が、このプラグインより新しい版で書かれている', 'プラグインを更新する。台帳を戻したり書き換えたりしない'],
  'registry-missing': ['error', '画面一覧はあるが台帳がない', '台帳を Git の履歴から確認してから戻す。登録の途中で止まったときは、同じ register をもう一度プレビューする'],
  'index-missing': ['error', '台帳はあるが画面一覧がない', 'refresh をプレビューし、確認してから適用する'],
  'index-mismatch': ['error', '画面の表が台帳と一致しない', 'refresh をプレビューし、確認してから適用する'],
  'section-broken': ['error', '管理欄の目印が壊れている', '目印を 1 組に直してから、refresh をプレビューして確認する'],
  'link-broken': ['error', '管理欄に、ないファイルへのリンクがある', 'ファイルの削除か改名かを確認してから、refresh（画面設計書は --link も）で表とリンクを直す'],
  'state-version': ['error', '台帳があるのに、構成仕様の版が 2.0 のまま（登録が途中で止まった）', 'refresh をプレビューし、確認してから適用する'],
  'spec-missing': ['error', '主仕様が見つからない', '主仕様の改名・移動・削除を確認してから、unregister で登録を外し、正しい主仕様で register し直す'],
  'screen-missing': ['error', '画面設計書がない', '削除なら unregister、改名なら unregister のあと新しい ID で register する。どちらかを確認してから行う'],
  'mock-lost': ['error', '記録済みのモックがない', '削除か改名かを確認してから、ファイルを Git の履歴から戻すか、意図して消したのなら record --mock --clear で記録を外す（改名なら unregister のあと新しい ID で register する）'],
  'capture-lost': ['error', '記録済みの画像がない', '削除か改名かを確認してから、ファイルを Git の履歴から戻すか撮り直す。意図して消したのなら record --capture --clear で記録を外す（改名なら unregister のあと新しい ID で register する）'],
  'template-lost': ['error', '記録時にあった共通雛形がない', '削除か改名かを確認してから、ファイルを戻すか、雛形なしの内容を確認して record --mock で記録し直す'],
  'resource-lost': ['error', '撮影に使った CSS か画像がない', '削除か改名かを確認してから、ファイルを Git の履歴から戻すか、モックの参照を直して撮り直す。今の画像のままでよければ、確認してから record --capture --reviewed で記録する'],
  'unsafe-path': ['error', 'このパスは使えない', 'リンク・ジャンクション・ハードリンク・名前の大文字と小文字を確認する。自動では直さない'],
  'sources-design-only': ['error', '主仕様は implemented だが、sources が画面の資料だけ。モックは実装の裏付けにならない', '製品コードのパスを確認してから sources を直す。実装がなければ status を戻す'],
  'spec-changed': ['review', '主仕様変更・モック要確認', '主仕様の変更が画面に影響するかを確認してから、モックを直すか、そのまま record --mock で記録する'],
  'screen-changed': ['review', '設計書変更・モック要確認', '設計書の変更を確認してから、モックを直すか、そのまま record --mock で記録する'],
  'tokens-changed': ['review', '共通雛形変更・モック要確認', '配色・文字・余白の変更を確認してから、モックを直すか、そのまま record --mock で記録する'],
  'layout-changed': ['review', '共通雛形変更・モック要確認', 'レイアウトの変更を確認してから、モックを直すか、そのまま record --mock で記録する'],
  'html-edited': ['review', 'モックの直接編集・設計との突合', '設計書と突き合わせて確認してから record --mock で記録する。設計書へは自動で反映しない'],
  'capture-html-changed': ['review', 'モック変更・再撮影候補', '画像が必要なら撮り直す。今の画像のままでよければ、確認してから record --capture --reviewed で記録する'],
  'capture-resource-changed': ['review', '撮影時の CSS・画像変更・再撮影候補', '画像が必要なら撮り直す。今の画像のままでよければ、確認してから record --capture --reviewed で記録する'],
  'png-edited': ['review', '画像の直接編集・差分確認', '画像の差分を確認してから、撮り直すか record --capture --reviewed で記録する'],
  'mock-unverified': ['review', 'モック未照合', '設計書とモックを突き合わせて確認してから record --mock で記録する'],
  'capture-unverified': ['review', '画像未照合', '撮り直すか、モックと画像の対応を確認してから record --capture --reviewed で記録する'],
  'capture-inputs-unknown': ['review', '撮影に使った CSS・画像が未確認', '確かめるには撮り直す'],
  'mock-missing': ['info', 'モック未作成', '必要なら bridge-mock で作る'],
  'capture-missing': ['info', '未撮影', '画像は任意。必要なら mock-capture で撮る'],
  'link-missing': ['info', '設計書からモックか画像に辿れない', '差分を確認してから refresh --link で設計書にリンクを加える'],
  'link-dangling': ['review', '文書の本文に、まだないファイルへのリンクがある', 'リンク先を確認する。管理欄の外は自動で直さない'],
  'form-only': ['info', '中身は記録時と同じ（改行・空行・管理欄と、主仕様の状態の記載だけの違い）', '対応は要らない。改行が違う場合は、.gitattributes で固定してから取り出し直す。記録し直さない'],
  'index-stale': ['info', '画面一覧の更新が必要', 'refresh をプレビューし、確認してから適用する'],
  ignored: ['review', '共有する資料が Git で無視されている', '除外規則を確認する。自動では変更しない'],
  unregistered: ['info', '未登録候補', '画面として管理するなら、対象を確認してから register する']
}
export function finding(code, paths, more = '', next = '') {
  const [level, message, step] = texts[code]
  return { code, level, paths, message: message + more, next: next || step }
}
// A finding about a document that lists several screens, with the ones that it concerns.
const about = (item, ids) => !ids.length ? item : { ...item, screens: ids,
  message: item.message + '（' + ids.slice(0, 20).join('、') + (ids.length > 20 ? ' など ' + ids.length + ' 画面' : '') + '）' }

export function reasonOf(error) {
  const message = String(error?.message)
  if (error instanceof Invalid) return message
  if (message.startsWith('Unexpected link')) return 'リンクかジャンクションを経由している、または名前の大文字と小文字が違う'
  if (message.startsWith('Expected a regular file')) return '通常のファイルでない（フォルダ・ハードリンクなど）'
  if (message.startsWith('File too large')) return '大きすぎる'
  if (message.startsWith('Invalid path')) return '使えないパス'
  return error instanceof TypeError ? 'UTF-8 でない' : '読めない（' + (error?.code ?? 'エラー') + '）'
}

// A file as { missing }, { problem } or { data, sha256 }. Files that cannot be used safely are not read.
export function look(files, path, limit) {
  try {
    const data = files.bytes(path, limit)
    return data === null ? { missing: true } : { data, sha256: sha256(data) }
  } catch (error) { return { problem: reasonOf(error) } }
}
export function textOf(found) {
  if (!found.data) return undefined
  try { return utf8.decode(found.data) } catch (error) { found.problem = reasonOf(error) }
}

// The digest of what a document says, worked out where it is asked for. undefined when it cannot be read.
const sections = { spec: 'screens', screen: 'links' }
export function bodySha256(found, kind) {
  if (found.body === undefined) {
    const text = textOf(found)
    const body = text === undefined ? undefined : bodyOf(text, sections[kind])
    found.body = body === undefined ? null : sha256(body)
  }
  return found.body ?? undefined
}

// Whether only the line endings of a text differ from the recorded content. An image that Git took for a text is broken.
function sameButEndings(data, recorded) {
  try { if (data.includes(0) || !utf8.decode(data)) return false } catch { return false }
  const lf = data.toString('latin1').replaceAll('\r\n', '\n')
  return [lf, lf.replaceAll('\n', '\r\n')].some(text => sha256(Buffer.from(text, 'latin1')) === recorded)
}

// The answers of a function, each asked for once. What it throws is thrown again.
function once(ask) {
  const known = new Map()
  return key => {
    if (!known.has(key)) {
      let found
      try { found = { value: ask(key) } } catch (error) { found = { error } }
      known.set(key, found)
    }
    const { value, error } = known.get(key)
    if (error) throw error
    return value
  }
}

// What a mock is made from. The value is taken before the work and has to be the same when it is recorded. Another
// screen of the same specification may be registered in between.
export function inputsOf(id, now) {
  const [spec, screen] = ['spec', 'screen'].map(kind => bodySha256(now[kind], kind))
  return spec && screen ? sha256(JSON.stringify([id, spec, screen, now.tokens.sha256 ?? null, now.layout.sha256 ?? null])) : null
}

// Reads each file once. Of an image only the digest is kept: the images of a project are large together.
export function openLook(files) {
  const seen = new Map()
  const at = (path, limit, keep = true) => {
    if (!seen.has(path)) {
      const found = look(files, path, limit)
      if (found.data && !keep) found.data = true
      seen.set(path, found)
    }
    return seen.get(path)
  }
  return entry => {
    const { screen, html, png } = pathsOf(entry.id)
    return { spec: at(refs + entry.spec, limits.text), screen: at(screen, limits.text), html: at(html, limits.html),
      png: at(png, limits.png, false), tokens: at(templates.tokens, limits.html), layout: at(templates.layout, limits.html),
      resource: path => at(path, limits.resource) }
  }
}
export const existsOf = now => Object.fromEntries(['spec', 'screen', 'html', 'png'].map(kind => [kind, Boolean(now[kind].data)]))
export const lostOf = (entry, now) => ({ html: Boolean(entry.mock) && !now.html.data, png: Boolean(entry.capture) && !now.png.data })

// The findings that already say that a file cannot be reached.
const gone = new Set(['spec-missing', 'screen-missing', 'mock-lost', 'capture-lost', 'unsafe-path'])

// The names in a folder, or nothing when it is not there.
function list(files, folder) {
  let entries
  try { entries = readdirSync(files.inside(folder), { withFileTypes: true }) } catch (error) {
    if (['ENOENT', 'ENOTDIR'].includes(error.code)) return { entries: [] }
    return { entries: [], problem: reasonOf(error) }
  }
  if (entries.length > maxEntries) return { entries: [], problem: 'ファイルが多すぎる（' + maxEntries + ' 件まで）' }
  return { entries: entries.sort((a, b) => a.name < b.name ? -1 : 1) }
}

// The documents, mocks and images in the fixed places, by screen ID. Only these three folders are looked at.
// registered holds the IDs of the registry, or null when nobody can tell because it is unreadable.
export function candidates(files, registered = []) {
  const screens = new Map(), invalid = []
  for (const [kind, folder, extension] of [['screen', 'specs/screens', '.md'], ['html', 'mocks', '.html'], ['png', 'specs/assets', '.png']]) {
    const { entries, problem } = list(files, folder)
    if (problem) invalid.push({ path: folder, reason: problem })
    for (const item of entries) {
      if (!item.name.toLowerCase().endsWith(extension)) continue
      const id = item.name.slice(0, -extension.length)
      // Templates are not screens, and a README beside the documents is an index.
      if ((kind === 'html' && id.startsWith('_')) || (kind === 'screen' && id.toLowerCase() === 'readme')) continue
      const path = folder + '/' + item.name
      // A name that is not UTF-8 comes back altered, and nothing is found under it.
      const info = lstatSync(join(files.inside(folder), item.name), { throwIfNoEntry: false })
      const reason = !info ? '読めない名前（UTF-8 でない文字がある）' : !item.isFile() || info.nlink !== 1 ? '通常のファイルでない（リンク・フォルダ・ハードリンク）' : !item.name.endsWith(extension) ? '拡張子が ' + extension + ' でない' :
        validId(id) ? undefined : '画面 ID に使えない名前'
      if (reason) invalid.push({ path, reason })
      else screens.set(id, { ...screens.get(id), id, [kind]: path })
    }
  }
  for (const id of registered ?? []) if (!screens.has(id)) screens.set(id, { id })
  const names = [...screens.keys()]
  return { screens: [...screens.values()].sort((a, b) => a.id < b.id ? -1 : 1).map(({ id, screen = null, html = null, png = null }) =>
    ({ id, registered: registered && registered.includes(id), screen, html, png, conflicts: names.filter(other => other !== id && sameName(other, id)).sort() })), invalid }
}

// The header of a document, read as far as status and sources need it.
function frontmatter(text) {
  const rows = text.replace(/^\uFEFF/, '').split(/\r?\n/)
  const end = rows.indexOf('---', 1)
  if (rows[0] !== '---' || end < 0) return {}
  const clean = value => value.replace(/(?<!\s)\s+#.*$/, '').trim().replace(/^(['"])(.*)\1$/, '$2')
  const found = {}
  for (let i = 1; i < end; i++) {
    const [, key, value] = /^(status|sources):(.*)$/.exec(rows[i]) ?? []
    if (key === 'status') found.status ??= clean(value)
    if (key !== 'sources') continue
    const inline = /^\[(.*)\]$/.exec(clean(value))
    if (inline) found.sources = inline[1].split(',').map(clean).filter(Boolean)
    else for (found.sources = []; i + 1 < end && /^\s*(?:-\s|-$|#|$)/.test(rows[i + 1]); i++) {
      const item = /^\s*-\s+([^]*)$/.exec(rows[i + 1])?.[1]
      if (item && clean(item)) found.sources.push(clean(item))
    }
  }
  return found
}

// Whether the items fit the parts, where a star stands for any number of items. On a mismatch only the last star
// takes one more, so the steps are bounded however many stars a document holds.
function fits(items, parts, star, same) {
  let i = 0, j = 0, open = -1, from = 0
  while (i < items.length) {
    if (j < parts.length && parts[j] === star) { open = j++; from = i }
    else if (j < parts.length && same(items[i], parts[j])) { i++; j++ }
    else if (open >= 0) { j = open + 1; i = ++from }
    else return false
  }
  while (parts[j] === star) j++
  return j === parts.length
}
// The globs of structure-spec.md, section 5.1.
function matcher(source) {
  const parts = source.replace(/^(?:\.\/|\/)+/, '').replace(/\/$/, '/**').split('/')
  return path => fits(path.split('/'), parts, '**', (name, part) => fits([...name], [...part], '*', (a, b) => a === b))
}
// Whether all that the sources name is there to design the screens. Paths outside mocks/ and specs/ are the product's.
function designOnly(files, sources, design) {
  const found = new Map()
  const below = top => {
    if (!found.has(top)) {
      const paths = [], open = [top]
      while (open.length && paths.length <= maxEntries) {
        const folder = open.pop()
        for (const item of list(files, folder).entries) {
          if (item.isDirectory()) open.push(folder + '/' + item.name)
          else paths.push(folder + '/' + item.name)
        }
      }
      found.set(top, paths)
    }
    return found.get(top)
  }
  return sources.length > 0 && sources.every(source => {
    const top = /^(?:\.\/|\/)*(mocks|specs)\//.exec(source)?.[1]
    if (!top) return false
    const paths = below(top).filter(matcher(source))
    return paths.length > 0 && paths.every(path => design.has(path))
  })
}

const order = ['不整合', '要確認', '再撮影候補', '未照合', '未作成', '記録時から変更なし']
// What the state of a screen says besides 不整合 and 要確認. A link in the text of the document says nothing about
// whether the mock still follows the design.
const states = { 'capture-html-changed': '再撮影候補', 'capture-resource-changed': '再撮影候補', 'mock-unverified': '未照合',
  'capture-unverified': '未照合', 'capture-inputs-unknown': '未照合', 'mock-missing': '未作成', 'link-dangling': '記録時から変更なし' }
const stateOf = findings => order[Math.min(...findings.map(({ code, level }) => order.indexOf(level === 'error' ? '不整合' :
  states[code] ?? (level === 'review' ? '要確認' : '記録時から変更なし'))), order.length - 1)]

// unregistered and holding are asked for the candidates of a repair. form takes the files whose content is the recorded
// one in another form.
function screenFindings(files, entry, now, { unregistered, holding }, form) {
  const { id } = entry
  // A record whose values do not belong together says nothing.
  const [mock, capture] = ['mock', 'capture'].map(kind => entry[kind] && isWhole(kind, entry[kind]) ? entry[kind] : null)
  const mixed = '（記録の値の組み合わせが、記録したときのものでない。ブランチの統合か手作業で混ざった）'
  const text = textOf(now.screen)
  textOf(now.spec) // A document that is not UTF-8 is one that cannot be used.
  const paths = { spec: refs + entry.spec, ...pathsOf(id), ...templates }
  const found = []
  const add = (...args) => found.push(finding(...args))
  const unsafe = kind => now[kind].problem && add('unsafe-path', [paths[kind]], '（' + now[kind].problem + '）')
  // Whether a file is the recorded one, in the same form or in another.
  const same = (path, file, recorded, only = () => sameButEndings(file.data, recorded)) => {
    if (file.sha256 === recorded) return true
    if (!file.data || !recorded || !only()) return false
    form.add(path)
    return true
  }
  const changed = (code, kind, recorded, more = '') => {
    if (!same(paths[kind], now[kind], recorded)) add(code, [paths[kind]], more)
  }
  const document = (code, kind) => {
    if (!same(paths[kind], now[kind], mock[kind + 'Sha256'], () => bodySha256(now[kind], kind) === mock[kind + 'BodySha256'])) add(code, [paths[kind]])
  }
  // A file of another name that still has the recorded content, or the names that are not registered.
  const others = (kind, recorded) => {
    const free = unregistered().filter(item => item[kind])
    const same = recorded ? free.filter(item => now.resource(item[kind]).sha256 === recorded) : []
    const names = (same.length ? same : free).slice(0, 5).map(item => item[kind])
    return !names.length ? '' : (same.length ? '。同じ内容のファイル（改名の候補）: ' : '。未登録のファイル: ') + names.join('、')
  }
  const lost = (code, kind, recorded) => add(code, [paths[kind]], '', texts[code][2] + others(kind, recorded))
  if (now.spec.missing) {
    const moved = holding(id)
    add('spec-missing', [paths.spec], '', texts['spec-missing'][2] + (moved.length ? '。この画面の表がある仕様（改名か移動の候補）: ' + moved.join('、') : ''))
  } else unsafe('spec')
  if (now.screen.missing) lost('screen-missing', 'screen', mock?.screenSha256)
  else unsafe('screen')
  unsafe('html')
  unsafe('png')
  for (const kind of ['tokens', 'layout']) unsafe(kind)

  if (mock) {
    if (now.spec.data) document('spec-changed', 'spec')
    if (now.screen.data) document('screen-changed', 'screen')
    for (const kind of ['tokens', 'layout']) {
      const recorded = mock[kind + 'Sha256']
      if (now[kind].missing && recorded) add('template-lost', [paths[kind]])
      else if (now[kind].data) changed(kind + '-changed', kind, recorded, recorded ? '' : '（記録時にはなかった雛形）')
    }
    if (now.html.missing) lost('mock-lost', 'html', mock.htmlSha256)
    else if (now.html.data) changed('html-edited', 'html', mock.htmlSha256)
  } else if (now.html.missing) entry.mock ? lost('mock-lost', 'html') : add('mock-missing', [paths.html])
  else if (now.html.data) add('mock-unverified', [paths.html], entry.mock ? mixed : '')

  if (capture) {
    if (now.png.missing) lost('capture-lost', 'png', capture.pngSha256)
    else if (now.png.data && now.png.sha256 !== capture.pngSha256) add('png-edited', [paths.png])
    if (now.html.data) changed('capture-html-changed', 'html', capture.htmlSha256)
    if (!capture.resources) add('capture-inputs-unknown', [paths.png])
    const [away, here] = [true, false].map(missing => (capture.resources ?? []).filter(item => Boolean(now.resource(item.path).missing) === missing))
      .map(items => items.filter(item => !same(item.path, now.resource(item.path), item.sha256)).map(item => item.path))
    // A file that was renamed or given up takes a change of what named it along, and then the image is an old one. While
    // all of that is as it was captured, the mock still asks for a file that is not there.
    const asked = away.length > 0 && !here.length && same(paths.html, now.html, capture.htmlSha256)
    if (asked) add('resource-lost', away)
    else if (here.length + away.length) add('capture-resource-changed', [...here, ...away], away.length ? '（なくなったファイル: ' + away.join('、') + '）' : '')
  } else if (now.png.missing) entry.capture ? lost('capture-lost', 'png') : add('capture-missing', [paths.png])
  else if (now.png.data) add('capture-unverified', [paths.png], entry.capture ? mixed : '')

  if (text !== undefined) {
    const to = screenTargets(id)
    try {
      const section = findSection(text, 'links')
      const own = outside(text, 'links')
      const body = section?.body ?? []
      // Links to an earlier name of the screen are found here too.
      const broken = brokenLinks(files, paths.screen, body).filter(path => !found.some(item => gone.has(item.code) && item.paths.includes(path)))
      if (broken.length) add('link-broken', [paths.screen, ...broken])
      // A mock or an image that is still to be made is named above.
      const dangling = brokenLinks(files, paths.screen, [prose(own)]).filter(path => !found.some(item => item.paths.includes(path)))
      if (dangling.length) add('link-dangling', [paths.screen, ...dangling])
      const unlinked = ['html', 'png'].filter(kind => now[kind].data && ![body.join('\n'), own].some(text => hasLink(text, to[kind])))
      if (unlinked.length) add('link-missing', [paths.screen, ...unlinked.map(kind => paths[kind])])
    } catch (error) { add('section-broken', [paths.screen], '（' + reasonOf(error) + '）') }
  }
  return found
}

// Where the links of a text lead, as a path from the root and as the name to show. Only relative ones count.
function* targets(from, text) {
  const full = to => posix.normalize(posix.join(posix.dirname(from), to))
  for (const [, raw] of text.matchAll(/\]\(((?:[^()\s]|\([^()\s]*\))*)(?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'))?\)/g)) {
    const to = raw.replace(/^<(.*)>$/, '$1').split(/[?#]/)[0]
    if (!to || /^(?:[a-z][a-z0-9+.-]*:|\/)/i.test(to)) continue
    let path
    try { path = full(decodeURIComponent(to)) } catch { path = full(to) }
    // Shown as a name, not as the text that an encoded target could spell out.
    yield { path, name: (/[\s\p{Cc}]/u.test(path) ? full(to) : path).slice(0, 300) }
  }
}
// The links that name something that is not there, or outside the project.
function brokenLinks(files, from, body) {
  const names = new Set()
  const there = path => { try { return Boolean(files.stat(path)) } catch { return false } }
  for (const { path, name } of targets(from, body.join('\n'))) {
    if (path.startsWith('../') || !there(path.replace(/\/$/, ''))) names.add(name)
    if (names.size === 20) break
  }
  return [...names]
}

// Without the examples in code, whose links lead nowhere on purpose. Each line is looked at once, however long the
// runs of marks in it are.
function prose(text) {
  const kept = []
  let fence
  for (const line of text.split('\n')) {
    const [, mark, rest] = /^[ \t]*(`{3,}(?=[^`]*$)|~{3,})(.*)/.exec(line) ?? []
    if (fence) { if (mark?.startsWith(fence) && !rest.trim()) fence = undefined }
    else if (mark) fence = mark
    else kept.push(withoutSpans(line))
  }
  return kept.join('\n')
}
// Code within a line goes from a run of marks to the next one of the same length.
function withoutSpans(line) {
  const parts = line.split(/(`+)/)
  const end = [], next = new Map()
  for (let i = parts.length - 2; i > 0; i -= 2) {
    end[i] = next.get(parts[i].length)
    next.set(parts[i].length, i)
  }
  let text = ''
  for (let i = 0; i < parts.length; i++) {
    if (end[i]) i = end[i]
    else text += parts[i]
  }
  return text
}

// A table that differs from the one that the registry gives: rows that are missing, left over or altered, links
// that lead nowhere, or only cells that are out of date because a file has appeared. How it is laid out does not
// matter. A file that is missed by a screen itself is already reported there, so its links are not named again.
function compareTable(files, path, section, wanted, reported) {
  const [body, expected] = [section, wanted].map(plainRows)
  if (body.join('\n') === expected.join('\n')) return []
  let stale = false
  const matching = body.length === expected.length && body.every((line, i) => {
    if (line === expected[i]) return true
    const [a, b] = [cells(line), cells(expected[i])]
    return a.length === b.length && a.length > 1 && a[0] === b[0] && a.every((cell, n) => {
      const old = n > 0 && Object.values(absent).includes(cell)
      if (cell !== b[n] && old) stale = true
      return cell === b[n] || old || brokenLinks(files, path, [cell]).length > 0
    })
  })
  const broken = brokenLinks(files, path, body).filter(item => !reported.has(item))
  const [now, then] = [body, expected].map(lines => new Map(lines.map(line => [cells(line)[0], line])))
  const differ = idsIn([...body, ...expected]).filter(id => now.get(id) !== then.get(id))
  const astray = differ.filter(id => now.has(id) && broken.length && targets(path, now.get(id)).some(({ name }) => broken.includes(name)))
  return [...(broken.length ? [about(finding('link-broken', [path, ...broken]), astray)] : []),
    ...(!matching ? [about(finding('index-mismatch', [path]), differ)] : stale ? [about(finding('index-stale', [path]), differ)] : [])]
}

// Every specification that holds a table of screens, registered for them or not.
export function specsWithSection(files) {
  const found = []
  const folders = [refs + 'specs']
  for (const folder of folders) {
    for (const item of list(files, folder).entries) {
      const path = folder + '/' + item.name
      if (item.isDirectory()) {
        if (folders.length <= maxEntries && folder === refs + 'specs' && item.name.toLowerCase() !== 'archive') folders.push(path)
      } else if (item.isFile() && validSpec(path.slice(refs.length))) {
        const text = textOf(look(files, path, limits.text))
        if (text?.includes('<!-- project-harness:screens:')) found.push(path.slice(refs.length))
      }
    }
  }
  return found
}

function stateVersion(files) {
  try { return JSON.parse(textOf(look(files, stateFile, maxRegistry)).replace(/^\uFEFF/, '')).harness_spec_version } catch { return undefined }
}

// ids narrows the screens that are reported. ignored answers which of the given files Git ignores, or undefined.
export function inspect(given, { ids, full = false, ignored = () => undefined } = {}) {
  // A document can name one file a hundred thousand times, and it is looked for once.
  const files = { ...given, stat: once(given.stat) }
  const project = [], notes = []
  const result = (managed, screens = []) => {
    const errors = [...screens.flatMap(({ id, findings }) => findings.filter(item => item.level === 'error')
      .map(({ level, code, ...item }) => ({ code, screen: id, ...item }))),
    ...project.map(({ level, code, ...item }) => ({ code, screen: null, ...item }))]
    return { managed, ok: !errors.length, errors, screens, notes: notes.map(({ level, ...item }) => item) }
  }
  const registry = look(files, registryFile, maxRegistry)
  const index = look(files, indexFile, limits.text)
  const indexText = textOf(index)
  let section, broken
  try { section = indexText === undefined ? undefined : findSection(indexText, 'screens') } catch (error) { broken = error }
  if (registry.missing) {
    // A folder of this name without our marks is the user's own.
    if (!section && !broken) return result(false)
    project.push(finding('registry-missing', [registryFile, indexFile]))
    return result(true)
  }
  let entries
  try {
    if (registry.problem) throw new Invalid(registry.problem)
    const text = textOf(registry)
    if (text === undefined) throw new Invalid(registry.problem)
    entries = parseRegistry(text).screens
  } catch (error) {
    project.push(finding(error instanceof Newer ? 'registry-newer' : 'registry-invalid', [registryFile], '（' + reasonOf(error) + '）'))
    return result(true)
  }
  if (stateVersion(files) === '2.0') project.push(finding('state-version', [stateFile, registryFile]))

  const lookAt = openLook(files)
  const now = new Map(entries.map(entry => [entry.id, lookAt(entry)]))
  let free
  const unregistered = () => free ??= candidates(files, entries.map(entry => entry.id)).screens.filter(item => !item.registered)
  // The specifications with a table that has the screen in it. A renamed one takes its table along.
  let tables
  const holding = id => {
    tables ??= specsWithSection(files).map(spec => {
      try { return [refs + spec, idsIn(findSection(textOf(look(files, refs + spec, limits.text)), 'screens').body)] } catch { return [refs + spec, []] }
    })
    return tables.filter(([, ids]) => ids.includes(id)).map(([path]) => path)
  }
  const all = entries.map(entry => {
    const form = new Set()
    const findings = screenFindings(files, entry, now.get(entry.id), { unregistered, holding }, form)
    return { form, screen: { id: entry.id, spec: entry.spec, state: stateOf(findings), inputs: inputsOf(entry.id, now.get(entry.id)), findings } }
  }).filter(({ screen }) => !ids || ids.includes(screen.id))
  const screens = all.map(({ screen }) => screen)
  const reported = new Set(screens.flatMap(({ findings }) => findings.filter(item => gone.has(item.code)).flatMap(item => item.paths)))

  const place = item => (item.level === 'error' ? project : notes).push(item)
  if (index.problem) place(finding('unsafe-path', [indexFile], '（' + index.problem + '）'))
  else if (broken) place(finding('section-broken', [indexFile], '（' + reasonOf(broken) + '）'))
  else if (!section) place(finding('index-missing', [indexFile]))
  else {
    const rows = entries.toSorted((a, b) => a.id < b.id ? -1 : 1).map(entry => {
      const found = now.get(entry.id)
      return indexRow(entry, existsOf(found), lostOf(entry, found))
    })
    for (const item of compareTable(files, indexFile, section.body, indexBody(rows), reported)) place(item)
    const dangling = brokenLinks(files, indexFile, [prose(outside(indexText, 'screens'))])
    if (dangling.length) place(finding('link-dangling', [indexFile, ...dangling]))
  }
  const parent = textOf(look(files, parentFile, limits.text))
  if (!parent?.includes(parentLink)) place(finding('index-mismatch', [parentFile], '（親の索引に画面一覧がない）'))

  const design = managedPaths({ screens: entries })
  for (const entry of entries) for (const item of entry.capture?.resources ?? []) design.add(item.path)
  for (const spec of [...new Set([...entries.map(entry => entry.spec), ...specsWithSection(files)])].sort()) {
    const path = refs + spec
    const found = now.get(entries.find(entry => entry.spec === spec)?.id)?.spec ?? look(files, path, limits.text)
    const text = textOf(found)
    if (text === undefined) continue
    const expected = specBody(spec, entries.filter(entry => entry.spec === spec).map(entry => entry.id).sort(), id => Boolean(now.get(id).screen.data))
    try {
      const table = findSection(text, 'screens')
      if (!table && expected) place(finding('index-mismatch', [path], '（主仕様に画面の表がない）'))
      else if (table && !expected) {
        // Where a specification was renamed, taking its table away would be the wrong way round.
        const moved = idsIn(table.body).filter(id => now.get(id)?.spec.missing)
        place(moved.length ? about(finding('index-mismatch', [path], '（主仕様が見つからない画面の表がある。改名か移動の候補）',
          '改名か移動なら、unregister で登録を外してから、この仕様で register し直す。先に refresh を行うと、この表は消える'), moved) :
          about(finding('index-mismatch', [path], '（登録のない画面の表が残っている）'), idsIn(table.body)))
      }
      else if (table) for (const item of compareTable(files, path, table.body, expected, reported)) place(item)
    } catch (error) { place(finding('section-broken', [path], '（' + reasonOf(error) + '）')) }
    // Without a status the specification counts as implemented (structure-spec.md, section 5.2).
    const { status = 'implemented', sources = [] } = frontmatter(text)
    if (expected && status === 'implemented' && designOnly(files, sources, design)) place(finding('sources-design-only', [path]))
  }

  const shared = [registryFile, indexFile, ...new Set(entries.flatMap(entry => {
    const { spec, resource, ...own } = now.get(entry.id)
    const paths = { ...pathsOf(entry.id), ...templates }
    return Object.keys(own).filter(kind => own[kind].data).map(kind => paths[kind])
  }))]
  const form = new Set(all.flatMap(item => [...item.form]))
  if (form.size) place(finding('form-only', [...form].sort()))
  const hidden = ignored(shared)
  if (hidden?.length) place(finding('ignored', hidden))
  if (full) {
    const { invalid } = candidates(files)
    for (const { id, screen, html, png, conflicts } of unregistered()) {
      place(finding('unregistered', [screen, html, png].filter(Boolean), ' ' + id + (conflicts.length ? '（大文字と小文字だけが違う: ' + conflicts.join('、') + '）' : '')))
    }
    for (const { path, reason } of invalid) place(finding('unregistered', [path], '（' + reason + '）', '名前か置き場所を確認する。自動では直さない'))
  }
  return result(true, screens)
}

// The same answer in short, for a look at a whole project: how many screens are in each state, and which reasons the
// ones have that are not as they were recorded. Of a long list the first ten are enough.
const brief = ({ paths, screens, message, ...item }) => ({ ...item, message: message + (paths.length > 10 ? '（ほか ' + (paths.length - 10) + ' 件）' : ''),
  paths: paths.slice(0, 10), ...(screens && { screens: screens.slice(0, 10) }) })
export function summary({ screens, errors, notes, ...rest }) {
  const states = {}
  for (const { state } of screens) states[state] = (states[state] ?? 0) + 1
  return { ...rest, errors: errors.map(brief), notes: notes.map(brief), states, screens: screens.filter(({ state }) => state !== order.at(-1))
    .map(({ id, state, findings }) => ({ id, state, codes: findings.map(({ code }) => code) })) }
}

// One line for a person, whatever the names in it hold.
export const describe = ({ screen, message, paths, next }) =>
  visible(((screen ? screen + ': ' : '') + message + '（' + paths.join('、') + '） → ' + next).replaceAll('\n', '?'))

// Which of the files Git ignores while it does not track them. undefined without a Git repository.
export const ignoredBy = git => paths => {
  const { status, stdout } = git.ask(paths.join('\0') + '\0', 'check-ignore', '-z', '--stdin')
  return status === 0 ? stdout.split('\0').filter(Boolean) : status === 1 ? [] : undefined
}
