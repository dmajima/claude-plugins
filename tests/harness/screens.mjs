// The registry of the screens, the sections kept in the documents, and what a check says about changed files.
// Projects are thrown away afterwards. Copies of the scripts with one defense removed have to fail the same checks.
// Run: node tests/harness/screens.mjs [path of bash]. The copies are looked at in processes of their own, side by
// side: node tests/harness/screens.mjs <path of bash> 2/4 is the second of four.
import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { existsSync, linkSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { join, posix } from 'node:path'
import { pathToFileURL } from 'node:url'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { both, captured, changedPlugin, create, files, folderLink, forward, html, open, page, plugin, png, recordCapture, recordMock, refs,
  sha256, spec, task, win, withScreens } from './lib.mjs'

const [bash, share] = process.argv.slice(2)
assert.ok(bash || !process.env.CI, 'CI has to pass the path of bash')
const home = sandbox('screens-')
const load = (tools, file) => import(pathToFileURL(join(tools, 'references/scripts', file)).href)
const S1 = 'S001_login', S2 = 'S002_reset'
const login = refs + 'specs/login-screen.md'
const doc = id => 'specs/screens/' + id + '.md', mock = id => 'mocks/' + id + '.html', image = id => 'specs/assets/' + id + '.png'

// Another program that writes at the very moment, and a write that fails. The preload acts inside the command.
const preload = join(home, 'interfere.cjs')
writeFileSync(preload, `'use strict'
const fs = require('node:fs')
const { FAIL_AT, KEEP, OTHER_WRITER } = process.env
const { renameSync, unlinkSync, writeFileSync } = fs
let refused = 0
fs.unlinkSync = path => {
  const [name, times] = KEEP?.split('*') ?? []
  if (KEEP && String(path).endsWith(name) && refused++ < Number(times ?? Infinity)) throw Object.assign(Error('simulated'), { code: 'EBUSY' })
  return unlinkSync(path)
}
let writes = 0
fs.renameSync = (from, to) => {
  if (String(FAIL_AT) === String(++writes)) throw Object.assign(Error('simulated'), { code: 'EACCES' })
  return renameSync(from, to)
}
fs.writeFileSync = (path, data, options) => {
  if (!/\\.(draft|lock)$/.test(path) && String(FAIL_AT) === String(++writes)) throw Object.assign(Error('simulated'), { code: 'EACCES' })
  if (OTHER_WRITER && String(path).startsWith(OTHER_WRITER + '.') && path.endsWith('.draft')) writeFileSync(OTHER_WRITER, fs.readFileSync(OTHER_WRITER, 'utf8') + 'ほかの人の変更\\n')
  if (OTHER_WRITER === String(path)) writeFileSync(OTHER_WRITER, 'ほかの人のファイル\\n')
  return writeFileSync(path, data, options)
}
require('node:module').syncBuiltinESMExports()
`)

// --- The registry on its own: names, paths and forms -------------------------------------------------------
async function registryRules(tools) {
  const { managedPaths, parseRegistry, renderRegistry, sameName, validId, validSpec } = await load(tools, 'screens/registry.mjs')
  const ids = JSON.parse(readFileSync(join(repo, 'tests/extra/design-ids.json'), 'utf8')).screens
  assert.deepEqual(ids.accepted.filter(id => !validId(id)), [])
  assert.deepEqual(ids.refused.filter(validId), [])
  for (const [a, b, same] of [['S001', 's001', true], ['ΑΣ', 'ας', true], ['ΑΣ', 'ασ', true], ['S001', 'S002', false], ['画面', '画面', true],
    ['straße', 'strasse', false]]) assert.equal(sameName(a, b), same, a + ' ' + b)
  for (const good of ['specs/login-screen.md', 'specs/web/login.md', 'specs/ログイン 画面.md', 'specs/a.b.md']) assert.ok(validSpec(good), good)
  for (const bad of ['login.md', 'specs/README.md', 'specs/readme.md', 'specs/web/README.md', 'specs/archive/login.md', 'specs/Archive/x.md',
    'specs/a/b/c.md', 'specs/../x.md', '../specs/x.md', 'specs/./x.md', 'specs//x.md', '/specs/x.md', 'specs\\x.md', 'specs/x\\y.md',
    'specs/C:x.md', 'specs/x.txt', 'specs/.md', 'specs/.x.md', 'specs/x .md', 'specs/x\n.md', 'specs/con.md', 'specs/nul/x.md', 'specs/a|b.md',
    'system-designs/x.md', '', 'specs/' + 'x'.repeat(201) + '.md', undefined, 1]) assert.ok(!validSpec(bad), String(bad))

  const hash = '0'.repeat(64)
  const mocked = { specSha256: hash, specBodySha256: hash, screenSha256: hash, screenBodySha256: hash, tokensSha256: null, layoutSha256: hash, htmlSha256: hash, valuesSha256: hash }
  const shot = { htmlSha256: hash, pngSha256: hash, resources: [{ path: 'mocks/css/a.css', sha256: hash }], valuesSha256: hash }
  const entry = (id, more = {}) => ({ id, spec: 'specs/x.md', mock: null, capture: null, ...more })
  const registry = (...screens) => ({ version: 1, screens })
  for (const good of [registry(), registry(entry('A', { mock: mocked, capture: shot })), registry(entry('A', { capture: { ...shot, resources: null } })),
    registry(entry('A', { capture: { ...shot, resources: [] } }), entry('B', { spec: 'specs/web/x.md' }))]) {
    const text = JSON.stringify(good)
    assert.deepEqual(parseRegistry(text), good)
    assert.deepEqual(parseRegistry('\uFEFF' + JSON.stringify(good, null, '\t').replaceAll('\n', '\r\n')), good)
    assert.equal(renderRegistry(parseRegistry(renderRegistry(good))), renderRegistry(good))
  }
  // One spelling whatever the order of writing: by ID, two spaces, a line break at the end.
  const sorted = renderRegistry(registry(entry('画面'), entry('b'), entry('A', { capture: { ...shot, resources: [{ path: 'mocks/z.png', sha256: hash }, { path: 'mocks/a.css', sha256: hash }] } })))
  assert.deepEqual(JSON.parse(sorted).screens.map(item => item.id), ['A', 'b', '画面'])
  assert.deepEqual(JSON.parse(sorted).screens[0].capture.resources.map(item => item.path), ['mocks/a.css', 'mocks/z.png'])
  assert.ok(sorted.startsWith('{\n  "version": 1,\n') && sorted.endsWith('\n}\n'))
  assert.equal(renderRegistry(registry()), '{\n  "version": 1,\n  "screens": []\n}\n')
  assert.deepEqual(renderRegistry(registry(entry('A', { mock: mocked, capture: shot }), entry('B'))).split('\n').map(line => line.replace(/[0-9a-f]{64}/g, '…')), [
    '{', '  "version": 1,', '  "screens": [', '    {', '      "id": "A",', '      "spec": "specs/x.md",',
    '      "mock": {"specSha256":"…","specBodySha256":"…","screenSha256":"…","screenBodySha256":"…","tokensSha256":null,"layoutSha256":"…","htmlSha256":"…","valuesSha256":"…"},',
    '      "capture": {"htmlSha256":"…","pngSha256":"…","resources":[{"path":"mocks/css/a.css","sha256":"…"}],"valuesSha256":"…"}', '    },',
    '    {', '      "id": "B",', '      "spec": "specs/x.md",', '      "mock": null,', '      "capture": null', '    }', '  ]', '}', ''])
  const without = (value, key) => Object.fromEntries(Object.entries(value).filter(([name]) => name !== key))
  // A record gets the digest of its values when it is new. One that has a digest keeps it, so that no rewriting makes a
  // record good that is not.
  const [fresh] = parseRegistry(renderRegistry(registry(entry('A', { mock: without(mocked, 'valuesSha256'), capture: without(shot, 'valuesSha256') })))).screens
  assert.deepEqual([fresh.mock.valuesSha256, fresh.capture.valuesSha256], [without(mocked, 'valuesSha256'), without(shot, 'valuesSha256')].map(values => sha256(JSON.stringify(values))))
  assert.equal(parseRegistry(renderRegistry(registry(entry('A', { mock: mocked })))).screens[0].mock.valuesSha256, hash)
  for (const [bad, reason] of [
    ['', /JSON/], ['{', /JSON/], ['[]', /オブジェクトでない/], ['null', /オブジェクトでない/], ['{"version":1,"screens":[],"version":1}', /重複/],
    ['{"version":1,"screens":[{"id":"A","id":"B","spec":"specs/x.md","mock":null,"capture":null}]}', /重複/],
    [{ version: 2, screens: [] }, /台帳の版は 2、このプラグインが読めるのは 1 まで/], [{ version: 0, screens: [] }, /版 "0" には対応していない/], [{ version: '1', screens: [] }, /対応していない/], [{ screens: [] }, /対応していない/],
    [{ version: 1 }, /キー screens がない/], [{ version: 1, screens: {} }, /配列でない/], [{ version: 1, screens: [], more: 1 }, /知らないキー "more"/],
    [registry(null), /オブジェクトでない/], [registry(without(entry('A'), 'mock')), /キー mock がない/], [registry(entry('A', { html: 'x.html' })), /知らないキー "html"/],
    [registry(entry('_tokens')), /画面 ID "_tokens"/], [registry(entry('../x')), /画面 ID/], [registry(entry('nul')), /画面 ID/], [registry(entry(1)), /画面 ID/],
    [registry(entry('A'), entry('A')), /A が重複/], [registry(entry('S001'), entry('s001')), /S001 と s001 は大文字と小文字だけ/],
    [registry(entry('A', { spec: '../secret.md' })), /主仕様/], [registry(entry('A', { spec: null })), /主仕様/],
    [registry(entry('A', { mock: {} })), /mock にキー/], [registry(entry('A', { mock: undefined })), /mock/], [registry(entry('A', { mock: { ...mocked, more: hash } })), /知らないキー/],
    [registry(entry('A', { mock: { ...mocked, specSha256: null } })), /mock.specSha256/], [registry(entry('A', { mock: { ...mocked, htmlSha256: hash.slice(1) } })), /mock.htmlSha256/],
    [registry(entry('A', { mock: { ...mocked, tokensSha256: 'F'.repeat(64) } })), /mock.tokensSha256/],
    [registry(entry('A', { mock: without(mocked, 'valuesSha256') })), /キー valuesSha256/], [registry(entry('A', { capture: { ...shot, valuesSha256: null } })), /capture.valuesSha256/],
    [registry(entry('A', { capture: { ...shot, pngSha256: null } })), /capture.pngSha256/], [registry(entry('A', { capture: without(shot, 'resources') })), /キー resources/],
    ...['css/a.css', 'mocks/../secret', 'mocks//a', 'mocks/a\\b', 'mocks/C:a', 'mocks/A.html', '/mocks/a', 'mocks/'].map(path =>
      [registry(entry('A', { capture: { ...shot, resources: [{ path, sha256: hash }] } })), /resources のパス/]),
    ...['mocks/a\nb', 'mocks/a\u0085b', 'mocks/a\u2028b', 'mocks/a\0b', 'mocks/' + 'x'.repeat(1000)].map(path =>
      [registry(entry('A', { capture: { ...shot, resources: [{ path, sha256: hash }] } })), /resources のパス/]),
    [registry(...Array.from({ length: 2001 }, (_, i) => entry('S' + i))), /画面が多すぎる（2000 件まで）/],
    [registry(entry('A', { capture: { ...shot, resources: Array.from({ length: 501 }, (_, i) => ({ path: 'mocks/' + i, sha256: hash })) } })), /多すぎる（500 件まで）/],
    [registry(entry('A', { capture: { ...shot, resources: [...shot.resources, ...shot.resources] } })), /重複/],
    [registry(entry('A', { capture: { ...shot, resources: [{ path: 'mocks/a', sha256: 'x' }] } })), /SHA-256/]
  ]) assert.throws(() => parseRegistry(typeof bad === 'string' ? bad : JSON.stringify(bad)), error => reason.test(error.message), JSON.stringify(bad))
  assert.equal(parseRegistry(JSON.stringify(registry(...Array.from({ length: 2000 }, (_, i) => entry('S' + i))))).screens.length, 2000)
  assert.deepEqual([...managedPaths(registry())], [])
  assert.deepEqual([...managedPaths(registry(entry('A')))].sort(), ['mocks/A.html', 'mocks/_layout.html', 'mocks/_tokens.html', 'specs/assets/A.png', 'specs/screens/A.md'])
}

// --- The sections: only the lines between the marks change --------------------------------------------------
async function sectionRules(tools) {
  const { findSection, outside, withParentEntry, withSection } = await load(tools, 'screens/links.mjs')
  const [begin, end] = ['begin', 'end'].map(word => '<!-- project-harness:screens:' + word + ' -->')
  for (const eol of ['\n', '\r\n']) for (const mark of ['', '\uFEFF']) for (const last of ['', eol]) {
    const text = mark + ['# 題', '', '本文  ', '\tend'].join(eol) + last
    const added = withSection(text, 'screens', ['a', 'b'])
    assert.ok(added.startsWith(text), 'the text before the section changed')
    assert.equal(added.slice(text.length), (last ? '' : eol) + eol + [begin, '', 'a', 'b', '', end].join(eol) + eol)
    assert.equal(withSection(added, 'screens', ['a', 'b']), added)
    const more = added + '後' + eol
    const changed = withSection(more, 'screens', ['c'])
    assert.equal(changed, more.replace('a' + eol + 'b', 'c'))
    assert.deepEqual(findSection(changed, 'screens').body, ['', 'c', ''])
    assert.equal(outside(changed, 'screens'), text + (last ? '' : eol) + eol + '後' + eol)
    // Taking the section away leaves the text that was there before it was added, and what follows it stays a paragraph.
    assert.equal(withSection(changed, 'screens', null), text + (last ? '' : eol) + eol + '後' + eol)
    assert.equal(withSection(changed, 'screens', null), outside(changed, 'screens'))
    assert.equal(withSection(added, 'screens', null), text + (last ? '' : eol))
    assert.equal(withSection(text, 'screens', null), text)
  }
  // A formatter pads the cells, widens the delimiter row and moves the empty lines. The same table stays as it is
  // then, and another one is written in our own way.
  const rows = ['| 画面 ID | 画面設計書 |', '|---|---|', '| S1 | [a \\| b](a.md) |']
  for (const laid of [[...rows], ['', '', ...rows, ''], ['', '| 画面 ID | 画面設計書      |', '| :------ | --------------: |', '|   S1    | [a \\| b](a.md) |  ', '']]) {
    const text = ['前', '', begin, ...laid, end, '後', ''].join('\n')
    assert.equal(withSection(text, 'screens', rows), text)
    assert.equal(withSection(text, 'screens', rows.with(2, '| S1 | [a](a.md) |')), ['前', '', begin, '', ...rows.with(2, '| S1 | [a](a.md) |'), '', end, '後', ''].join('\n'))
  }
  // Lines with other endings than the first stay as they are.
  const mixed = 'a\r\nb\nc\r\n'
  assert.ok(withSection(mixed, 'screens', ['x']).startsWith(mixed))
  assert.equal(findSection('本文に ' + begin + ' と書いただけ', 'screens'), undefined)
  assert.equal(findSection([begin, end].join('\n').replaceAll('screens', 'links'), 'screens'), undefined)
  for (const broken of [[begin], [end], [end, begin], [begin, begin, end], [begin, end, end], [begin, end, begin, end]]) {
    assert.throws(() => findSection(broken.join('\n'), 'screens'), /目印が壊れている/)
  }
  const entry = '- [画面一覧](design/README.md)'
  const row = '| `design/` | 画面一覧（画面ごとの機能仕様・画面設計書・モック・画像の対応） | [design/README.md](design/README.md) |'
  // A long row takes no longer than its length.
  const long = '| ' + '[x](x/README.md) '.repeat(40000), from = performance.now()
  assert.ok(withParentEntry('# 索引\n\n' + long + '\n').endsWith('\n\n' + entry + '\n'))
  assert.ok(performance.now() - from < 4000, 'a long row took ' + Math.round(performance.now() - from) + ' ms')
  for (const eol of ['\n', '\r\n']) for (const [before, at, line] of [
    [['# 索引', '', '- [仕様](specs/README.md)', '- [用語集](glossary.md)', ''], 3, entry],
    [['* [仕様](specs/README.md)', '* [構成](architecture/README.md)'], 2, entry.replace('-', '*')],
    [['| フォルダ | 用途 | 索引 |', '|---|---|---|', '| `specs/` | 仕様 | [specs/README.md](specs/README.md) |', '| `glossary.md` | 用語 | |', ''], 3, row],
    [['| 索引 | 用途 |', '|---|---|', '| [仕様](specs/README.md) | 仕様 |', ''], 3, '| [画面一覧](design/README.md) |  |'],
    [['# 索引', '本文', ''], 3, entry]
  ]) {
    const text = before.join(eol)
    const made = withParentEntry(text)
    const expected = before.toSpliced(at, 0, line)
    if (at === before.length && before.at(-1) === '') expected.splice(0, expected.length, ...before, line, '')
    assert.equal(made, expected.join(eol))
    assert.equal(withParentEntry(made), made)
  }
}

// --- What a check says, straight from the module: only files are needed, no Git -------------------------------
// The user's guide names every code of a check, and none that does not exist.
function documentedCodes() {
  const code = readFileSync(join(plugin, 'references/scripts/screens/inspect.mjs'), 'utf8')
  const guide = readFileSync(join(plugin, 'references/screen-spec.md'), 'utf8').replaceAll('\r\n', '\n')
  const known = [.../^const texts = \{\n([\s\S]*?)\n\}\n/m.exec(code)[1].matchAll(/^ {2}'?([a-z-]+)'?: \[/gm)].map(match => match[1])
  const table = guide.slice(guide.indexOf('| code | 表示 | 次の操作 |'), guide.indexOf('\n## 7.'))
  const listed = [...table.matchAll(/^\| (`[^|]+) \|/gm)].flatMap(match => [...match[1].matchAll(/`([a-z-]+)`/g)].map(item => item[1]))
  assert.deepEqual(listed.toSorted(), known.toSorted())
}

// The specification with another status and other sources.
const headerOf = table => (status, sources) => spec('ログイン', '\n' + table).replace('sources: []', sources).replace('status: agreed', 'status: ' + status)

// A project with both screens and their lists, written by hand and without Git, and what a check says about it.
async function workbench(tools) {
  const { openFiles } = await load(tools, 'project-files.mjs')
  const { inspect } = await load(tools, 'screens/inspect.mjs')
  const root = join(home, '検査 ' + Math.random().toString(36).slice(2))
  mkdirSync(root)
  const project = withScreens(open(root, home))
  const look = options => inspect(openFiles(root), options)
  const read = (id, options) => {
    const { state, findings } = look(options).screens.find(item => item.id === id)
    return [state, ...findings.map(item => item.code)]
  }
  const digest = path => sha256(readFileSync(project.at(path)))
  const list = (rows, name = 'screens') => ['<!-- project-harness:' + name + ':begin -->', ...rows, '<!-- project-harness:' + name + ':end -->', ''].join('\n')
  const registry = change => {
    const screens = [S1, S2].map(id => ({ id, spec: 'specs/login-screen.md', mock: null, capture: null }))
    change?.(Object.fromEntries(screens.map(entry => [entry.id, entry])), screens)
    const sealed = values => values && { ...values, valuesSha256: values.valuesSha256 ?? sha256(JSON.stringify({ ...values,
      ...(values.resources && { resources: values.resources.toSorted((a, b) => a.path < b.path ? -1 : 1) }) })) }
    project.put(files.registry, JSON.stringify({ version: 1, screens: screens.map(({ mock, capture, ...entry }) => ({ ...entry, mock: sealed(mock), capture: sealed(capture) })) }))
  }
  const cells = (id, htmlCell = `[${id}.html](../../../${mock(id)})`, pngCell = '未撮影') =>
    `| ${id} | [specs/login-screen.md](../specs/login-screen.md) | [${id}.md](../../../${doc(id)}) | ${htmlCell} | ${pngCell} |`
  const table = rows => '# 画面一覧\n\n' + list(['| 画面 ID | 機能仕様 | 画面設計書 | モック | 画像 |', '|---|---|---|---|---|', ...rows])
  const specTable = ids => ['## 画面', '', '画面ごとの表示・操作・状態は、画面設計書を正本とする。', '', '| 画面 ID | 画面設計書 |', '|---|---|',
    ...ids.map(id => `| ${id} | [${doc(id)}](../../../${doc(id)}) |`)]
  // What a document says, worked out here on its own: no kept section, no header of a specification, plain line ends.
  const said = (path, name) => sha256(project.load(path).replaceAll('\r\n', '\n').replace(name === 'screens' ? /^---\n[^]*?\n---\n/ : /^(?!)/, '')
    .replace(RegExp('<!-- project-harness:' + name + ':begin -->[^]*<!-- project-harness:' + name + ':end -->'), '').replace(/\n\n\n+/g, '\n\n').trim())
  const recorded = id => ({ specSha256: digest(login), specBodySha256: said(login, 'screens'), screenSha256: digest(doc(id)), screenBodySha256: said(doc(id), 'links'), tokensSha256: digest('mocks/_tokens.html'),
    layoutSha256: digest('mocks/_layout.html'), htmlSha256: digest(mock(id)) })
  const shot = id => ({ htmlSha256: digest(mock(id)), pngSha256: digest(image(id)), resources: [{ path: 'mocks/css/site.css', sha256: digest('mocks/css/site.css') }] })
  // Puts a file back after a change.
  const during = (path, body, use) => {
    const before = readFileSync(project.at(path))
    if (body === null) project.remove(path)
    else project.put(path, body)
    try { use() } finally { project.put(path, before) }
  }
  return { root, project, look, read, digest, list, registry, cells, table, specTable, recorded, shot, during }
}

async function inspectionRules(tools) {
  const { root, project, look, read, digest, list, registry, cells, table, specTable, recorded, shot, during } = await workbench(tools)
  const unmanaged = { managed: false, ok: true, errors: [], screens: [], notes: [] }
  assert.deepEqual(look({ full: true }), unmanaged)
  // A folder of the same name that the user keeps is no list of screens.
  project.put(files.index, '# 設計の覚え書き\n')
  assert.deepEqual(look({ full: true }), unmanaged)
  project.put(files.parent, '- [仕様](specs/README.md)\n- [画面一覧](design/README.md)\n')
  project.put(login, spec('ログイン', '\n' + list(specTable([S1, S2]))))
  project.put(files.index, table([cells(S1), cells(S2)]))
  assert.deepEqual(look().errors.map(item => item.code), ['registry-missing'])
  registry()
  assert.deepEqual([look().ok, look().errors, look().notes], [true, [], []])
  assert.deepEqual(read(S1), ['未照合', 'mock-unverified', 'capture-missing', 'link-missing'])
  assert.deepEqual(look({ ids: [S2] }).screens.map(item => item.id), [S2])
  // A specification that is not UTF-8 is named, also where one screen has it and nothing is recorded yet.
  registry((_, screens) => screens.pop())
  during(login, Buffer.concat([readFileSync(project.at(login)), Buffer.from([0x83, 0x8d])]), () =>
    assert.ok(look().errors.some(item => item.screen === S1 && item.code === 'unsafe-path' && item.paths[0] === login && /UTF-8 でない/.test(item.message))))
  registry()

  // Every recorded value on its own, for the one screen that it concerns.
  project.put(image(S1), png('1'))
  project.put(files.index, table([cells(S1, undefined, `[${S1}.png](../../../${image(S1)})`), cells(S2)]))
  project.put(doc(S1), page(S1) + list([`- モック　[${S1}.html](../../${mock(S1)})`, '', `![画面イメージ](../assets/${S1}.png)`], 'links'))
  registry(screens => { screens[S1].mock = recorded(S1); screens[S1].capture = shot(S1); screens[S2].mock = recorded(S2) })
  assert.deepEqual(read(S1), ['記録時から変更なし'])
  const calm = ['記録時から変更なし', 'capture-missing', 'link-missing']
  assert.deepEqual(read(S2), calm)
  const css = 'mocks/css/site.css'
  const formOnly = (path, body) => during(path, body, () => {
    assert.deepEqual([read(S1), read(S2), look().ok], [['記録時から変更なし'], calm, true], path)
    const [note, ...more] = look().notes
    assert.deepEqual([note?.code, note?.paths, more], ['form-only', [path], []])
    assert.match(note.next, /\.gitattributes.*記録し直さない/)
    assert.deepEqual(look({ ids: [S2] }).notes.length, [login, 'mocks/_tokens.html', 'mocks/_layout.html'].includes(path) ? 1 : 0, 'only what concerns the screen that was asked for')
  })
  for (const [path, first, second] of [
    [login, ['要確認', 'spec-changed'], ['要確認', 'spec-changed', 'capture-missing', 'link-missing']],
    [doc(S1), ['要確認', 'screen-changed'], calm],
    ['mocks/_tokens.html', ['要確認', 'tokens-changed'], ['要確認', 'tokens-changed', 'capture-missing', 'link-missing']],
    ['mocks/_layout.html', ['要確認', 'layout-changed'], ['要確認', 'layout-changed', 'capture-missing', 'link-missing']],
    [mock(S1), ['要確認', 'html-edited', 'capture-html-changed'], calm],
    [css, ['再撮影候補', 'capture-resource-changed'], calm],
    [image(S1), ['要確認', 'png-edited'], calm]
  ]) {
    during(path, Buffer.concat([readFileSync(project.at(path)), Buffer.from('追記\n')]), () => {
      assert.deepEqual([read(S1), read(S2)], [first, second], path)
      assert.ok(look().ok, path + ' is not an inconsistency')
      const [found] = look().screens[0].findings
      assert.deepEqual([found.paths.length, found.paths[0], found.level], [1, path, 'review'])
    })
    // Different line endings are found as well. Nothing else changed, so the state stays and a note names the file.
    if (path !== image(S1)) {
      formOnly(path, project.load(path).replaceAll('\n', '\r\n'))
      during(path, (project.load(path) + '追記\n').replaceAll('\n', '\r\n'), () => assert.deepEqual([read(S1), read(S2)], [first, second], path))
    }
  }
  // So do the header of a specification and its table of screens. A document of a screen has no header of ours.
  formOnly(login, project.load(login).replace('sources: []', 'sources:\n  - src/login/**').replace('status: agreed', 'status: implemented').replace('2026-12-25', '2027-01-08'))
  formOnly(login, '\uFEFF' + project.load(login).replace(/\n+<!-- project-harness[^]*/, '\n\n\n' + list(specTable([S1, S2]))))
  // The sentence that a specification has until it is implemented, as its template gives it.
  const agreement = /^> \*\*注記\*\*: .*$/m.exec(readFileSync(join(plugin, 'references/templates/spec.md'), 'utf8'))[0]
  formOnly(login, project.load(login).replace('# ログイン仕様\n', '# ログイン仕様\n\n' + agreement + '\n'))
  formOnly(login, project.load(login).replace('# ログイン仕様\n', '# ログイン仕様\n\n\n'))
  during(login, project.load(login).replace('# ログイン仕様\n', '# ログイン仕様\n\n' + agreement.replace('経ていない', '経た') + '\n'), () => assert.equal(read(S1)[1], 'spec-changed'))
  during(doc(S1), project.load(doc(S1)) + '\n' + agreement + '\n', () => assert.equal(read(S1)[1], 'screen-changed', 'it means nothing in the document of a screen'))
  during(doc(S1), '---\ntitle: x\n---\n' + project.load(doc(S1)), () => assert.deepEqual(read(S1), ['要確認', 'screen-changed']))
  // Whatever somebody writes into the section with the links is a part of the document. The links themselves are not.
  for (const line of ['## 入力の規則', '- 会員番号は 8 桁', '- モック　[S001_login.html](../../mocks/S001_login.html) は必須', '![別の画像](../assets/S001_login.png)', '- モック　[会員番号は 8 桁.html](../../mocks/S001_login.html)']) {
    during(doc(S1), project.load(doc(S1)).replace('<!-- project-harness:links:end', '\n' + line + '\n<!-- project-harness:links:end'), () => assert.deepEqual(read(S1), ['要確認', 'screen-changed'], line))
  }
  formOnly(doc(S1), project.load(doc(S1)).replace(/^- (?=モック)/m, '* '))
  during(doc(S1), project.load(doc(S1)).replace(/<!-- project-harness:links:begin -->[^]*links:end -->\n/, ''), () => assert.deepEqual(read(S1), ['記録時から変更なし', 'link-missing']))
  during(doc(S1), project.load(doc(S1)) + '文言\n', () => assert.match(look().screens[0].findings[0].message, /^設計書変更・モック要確認$/))
  during(mock(S1), html(S1, '別'), () => assert.match(look().screens[0].findings[1].message, /再撮影候補/))
  // Several reasons stand side by side.
  during(doc(S1), page(S1, '別'), () => during('mocks/_tokens.html', 'x', () => during(css, 'y', () =>
    assert.deepEqual(read(S1).slice(0, 4), ['要確認', 'screen-changed', 'tokens-changed', 'capture-resource-changed']))))
  // A recorded file that is gone is an inconsistency, a file that was never recorded is not.
  for (const [path, id, code] of [[doc(S1), S1, 'screen-missing'], [mock(S1), S1, 'mock-lost'], [image(S1), S1, 'capture-lost']]) {
    during(path, null, () => {
      assert.ok(read(id).includes(code) && read(id)[0] === '不整合', path)
      assert.ok(look().errors.some(item => item.code === code && item.screen === id && item.paths[0] === path && item.next.includes('確認')))
    })
  }
  during('mocks/_tokens.html', null, () => assert.deepEqual([read(S1)[1], read(S2)[1]], ['template-lost', 'template-lost']))
  during(login, null, () => assert.ok(read(S1).includes('spec-missing') && read(S2).includes('spec-missing')))
  during(css, null, () => assert.deepEqual([read(S1), look().ok, look().errors.map(item => [item.screen, item.code, ...item.paths])], [['不整合', 'resource-lost'], false, [[S1, 'resource-lost', css]]]))
  // An image is broken when its line ends were turned, and a file that is too large is not looked at, whatever it holds.
  const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 10, 0x4a, 0x46, 10, 0x49, 10, 0xff, 0xd9]), huge = Buffer.alloc(16 * 1024 * 1024 + 1, 10)
  for (const [body, later] of [[jpeg, Buffer.from(jpeg.toString('latin1').replaceAll('\n', '\r\n'), 'latin1')], [Buffer.from('GIF89a\0\n;'), Buffer.from('GIF89a\0\r\n;')], [huge, huge]]) {
    project.put('mocks/img/a.jpg', later)
    registry(screens => { screens[S1].mock = recorded(S1); screens[S2].mock = recorded(S2)
      screens[S1].capture = { ...shot(S1), resources: [{ path: 'mocks/img/a.jpg', sha256: sha256(body) }] } })
    assert.deepEqual([read(S1), look().notes], [['再撮影候補', 'capture-resource-changed'], []], body.length + ' bytes')
  }
  project.remove('mocks/img')
  registry(screens => { screens[S1].mock = recorded(S1); screens[S1].capture = shot(S1); screens[S2].mock = recorded(S2) })
  // Once the mock, or another file that it used, no longer asks for it, the image is an old one and nothing is broken.
  during(css, null, () => during(mock(S1), project.load(mock(S1)).replace('site.css', 'main.css'), () => {
    assert.deepEqual([read(S1), look().ok], [['要確認', 'html-edited', 'capture-html-changed', 'capture-resource-changed'], true])
    assert.match(look().screens[0].findings.at(-1).message, /なくなったファイル: mocks\/css\/site\.css/)
  }))
  // The same goes for one that was edited elsewhere and may still ask for the file, which is named then as well.
  during(css, null, () => during(mock(S1), html(S1, '別の画面'), () => {
    assert.deepEqual([read(S1), look().ok], [['要確認', 'html-edited', 'capture-html-changed', 'capture-resource-changed'], true])
    assert.match(look().screens[0].findings.at(-1).message, /なくなったファイル: mocks\/css\/site\.css/)
  }))
  project.put('mocks/css/base.css', '@import "site.css";\n')
  registry(screens => { screens[S1].mock = recorded(S1); screens[S2].mock = recorded(S2)
    screens[S1].capture = { ...shot(S1), resources: [...shot(S1).resources, { path: 'mocks/css/base.css', sha256: digest('mocks/css/base.css') }] } })
  during(css, null, () => {
    assert.deepEqual(read(S1), ['不整合', 'resource-lost'])
    during('mocks/css/base.css', '@import "main.css";\n', () => assert.deepEqual([read(S1), look().screens[0].findings[0].paths], [['再撮影候補', 'capture-resource-changed'], ['mocks/css/base.css', css]]))
  })
  project.remove('mocks/css/base.css')
  registry(screens => { screens[S1].mock = recorded(S1); screens[S1].capture = shot(S1); screens[S2].mock = recorded(S2) })
  // Values that were never recorded together say nothing, although each of them fits the files that are there now.
  const [mocked, taken] = [recorded(S1), shot(S1)]
  registry(screens => { screens[S1].mock = { ...mocked, valuesSha256: sha256(JSON.stringify({ ...mocked, htmlSha256: 'a'.repeat(64) })) }
    screens[S1].capture = { ...taken, valuesSha256: sha256(JSON.stringify({ ...taken, pngSha256: 'a'.repeat(64) })) }; screens[S2].mock = recorded(S2) })
  assert.deepEqual([read(S1), read(S2), look().ok], [['未照合', 'mock-unverified', 'capture-unverified'], calm, true])
  for (const { message } of look().screens[0].findings) assert.match(message, /未照合（記録の値の組み合わせが、記録したときのものでない/)
  during(mock(S1), null, () => assert.ok(read(S1).includes('mock-lost')))
  during(image(S1), null, () => assert.ok(read(S1).includes('capture-lost')))
  registry(screens => { screens[S1].mock = recorded(S1); screens[S1].capture = shot(S1); screens[S2].mock = recorded(S2) })
  // The candidates for a repair: the same content under another name, or the files that are not registered.
  during(doc(S1), null, () => {
    project.put(doc('S009_other'), 'x')
    assert.match(look().errors.find(item => item.code === 'screen-missing').next, /未登録のファイル: specs\/screens\/S009_other\.md/)
    project.remove(doc('S009_other'))
  })
  // A specification under another name took its table along. That is the candidate, and the table must not be emptied.
  {
    const renamed = refs + 'specs/web/sign-in.md'
    during(login, null, () => {
      project.put(renamed, spec('ログイン', '\n' + list(specTable([S1, S2]))))
      const { errors } = look()
      for (const id of [S1, S2]) assert.match(errors.find(item => item.code === 'spec-missing' && item.screen === id).next, /改名か移動の候補）: \.agent\/references\/specs\/web\/sign-in\.md/)
      const left = errors.find(item => item.code === 'index-mismatch')
      assert.deepEqual([left.paths, left.screens], [[renamed], [S1, S2]])
      assert.match(left.next, /register し直す。先に refresh を行うと、この表は消える/)
      project.remove(refs + 'specs/web')
      assert.doesNotMatch(look().errors.find(item => item.code === 'spec-missing').next, /候補/)
    })
  }
  {
    const text = project.load(doc(S1))
    project.put(doc('S001_new'), text)
    during(doc(S1), null, () => assert.match(look().errors.find(item => item.code === 'screen-missing').next, /改名の候補）: specs\/screens\/S001_new\.md/))
    project.remove(doc('S001_new'))
  }
  // A template that appeared after the record.
  registry(screens => { screens[S1].mock = { ...recorded(S1), tokensSha256: null } })
  assert.match(look().screens[0].findings.find(item => item.code === 'tokens-changed').message, /記録時にはなかった雛形/)
  registry(screens => { screens[S1].mock = recorded(S1); screens[S1].capture = { ...shot(S1), resources: null } })
  assert.deepEqual(read(S1), ['未照合', 'capture-inputs-unknown'])
  registry(screens => { screens[S1].mock = recorded(S1); screens[S1].capture = { ...shot(S1), htmlSha256: 'a'.repeat(64), resources: null } })
  assert.deepEqual(read(S1), ['再撮影候補', 'capture-html-changed', 'capture-inputs-unknown'], 'an old image weighs more than one whose inputs are unknown')
  registry(screens => { screens[S1].mock = recorded(S1) })
  assert.deepEqual(read(S1), ['未照合', 'capture-unverified'])

  // The list of the screens and the table in the specification.
  registry(screens => { screens[S1].capture = shot(S1) })
  const good = project.load(files.index)
  const errors = () => look().errors.map(item => item.code)
  assert.deepEqual(errors(), [])
  // A formatter at work is no inconsistency, whatever it does to the table.
  const formatted = text => text.replace(/(begin -->\n)/, '$1\n').replace(/(\n<!-- project-harness:screens:end)/, '\n$1').replace(/^\|---.*$/gm, '| :-------- | --- | ---------------: | --- | --- |').replaceAll(' | ', '    |  ')
  for (const [path, text] of [[files.index, good], [login, project.load(login)]]) {
    assert.notEqual(formatted(text), text)
    during(path, path === files.index ? formatted(text) : text.replace('|---|---|', '| ------- | :-------------- |').replace('begin -->\n', 'begin -->\n\n'), () => assert.deepEqual([errors(), look().notes.map(item => item.code)], [[], []], path))
  }
  for (const [change, expected, note, about] of [
    [text => text.replace(`[${S1}.png](../../../${image(S1)})`, '未撮影'), [], 'index-stale', [S1]],
    [text => text.replace(`[${S2}.html](../../../${mock(S2)})`, '未作成'), [], 'index-stale', [S2]],
    [text => text.replace(mock(S2), 'mocks/none.html'), ['link-broken'], undefined, [S2]],
    [text => text.replace(mock(S2), mock(S1)), ['index-mismatch'], undefined, [S2]],
    [text => text.replace(cells(S2) + '\n', ''), ['index-mismatch'], undefined, [S2]],
    [text => text.replace(cells(S2), cells(S2) + '\n' + cells('S009_other').replaceAll(/\[[^\]]*\]\([^)]*\)/g, '未作成')), ['index-mismatch'], undefined, ['S009_other']],
    [text => text.replaceAll('../../../', '../../../../'), ['link-broken'], undefined, [S1, S2]],
    [() => '# 画面一覧\n', ['index-missing']], [text => text.replace('screens:end', 'screens:x'), ['section-broken']],
    [text => text + '\n[古い画面](../../../specs/screens/gone.md) [外](https://example.invalid/x)\n', [], 'link-dangling'],
    [text => text + '\n[フォルダ](../specs/)\n', []]
  ]) {
    during(files.index, change(good), () => {
      assert.deepEqual([errors(), look().notes.map(item => item.code)], [expected, note ? [note] : []], change + '')
      // The screens that a reason is about are named for a program and for a person.
      const [reason] = [...look().errors, ...look().notes]
      assert.deepEqual(reason?.screens, about, change + '')
      for (const id of about ?? []) assert.ok(reason.message.includes(id), reason.message)
    })
  }
  during(files.index, null, () => assert.deepEqual(errors(), ['index-missing']))
  during(files.parent, '# 索引\n', () => assert.deepEqual(errors(), ['index-mismatch']))
  during(login, spec('ログイン'), () => assert.deepEqual(errors(), ['index-mismatch']))
  during(login, spec('ログイン', '\n' + list(specTable([S1]))), () => assert.deepEqual(errors(), ['index-mismatch']))
  during(login, project.load(login).replace('screens:begin', 'screens:x'), () => assert.deepEqual(errors(), ['section-broken']))
  project.put(refs + 'specs/web/old.md', spec('旧', '\n' + list(specTable([S1]))))
  assert.match(look().errors[0].message, /登録のない画面の表が残っている/)
  project.remove(refs + 'specs/web')
  during(doc(S1), project.load(doc(S1)).replace(mock(S1), 'mocks/none.html'), () => assert.deepEqual(errors(), ['link-broken']))
  during(doc(S1), project.load(doc(S1)) + '[なし](none.md) [ある](../assets/) [外](https://example.invalid/)\n\n```md\n[例](example.md)\n```\n\n`[例](example.md)` ```[例](example.md)``` ``[例](a.md) ` [例](b.md)``\n\n~~~~\n~~~\n[例](example.md)\n~~~~ 終わりでない\n[例](example.md)\n~~~~\n\n```\n[例](example.md)\n', () =>
    assert.deepEqual([errors(), look().screens[0].findings.find(item => item.code === 'link-dangling').paths], [[], [doc(S1), 'specs/screens/none.md']]))
  registry()
  project.remove(image(S1))
  assert.deepEqual(errors(), ['link-broken', 'link-broken'], 'the document and the list both lead to the image that is gone')
  registry(screens => { screens[S1].capture = { htmlSha256: digest(mock(S1)), pngSha256: 'a'.repeat(64), resources: [] } })
  assert.deepEqual(errors(), ['capture-lost'], 'a file that the screen misses is named once')
  registry()
  project.put(doc(S1), page(S1) + `![後で撮る](../assets/${S1}.png)\n`)
  project.put(files.index, table([cells(S1), cells(S2)]))
  assert.deepEqual(read(S1), ['未照合', 'mock-unverified', 'capture-missing', 'link-missing'], 'an image that is still to be made is named once')
  // Links in the text, in the forms that Markdown knows. They are named, and leave the state of the screen alone.
  const linked = (text, ...missing) => during(doc(S1), page(S1) + text + '\n', () => {
    const { state, findings } = look().screens[0]
    assert.deepEqual([state, findings.find(item => item.code === 'link-dangling')?.paths.slice(1) ?? []], ['未照合', missing], text)
  })
  linked('[a](<../../mocks/none.html>) [b](<S001_login.md>) [c](S001_login.md?x=1#y) [d](#y) [e](//example.invalid/x) [f](mailto:a@example.invalid)', 'mocks/none.html')
  linked('[a](none.md "題名") [b](S001_login.md \'題名\') [c](none(1).md) [d](%E3%81%82.md) [e]( ) [f]()', 'specs/screens/none.md', 'specs/screens/none(1).md', 'specs/screens/あ.md')
  linked('[a](../../../elsewhere/x.md) [b](..\\assets\\x.png) [c](%zz.md)', '../elsewhere/x.md', 'specs/screens/..\\assets\\x.png', 'specs/screens/%zz.md')

  // The mock of a screen is no evidence of an implementation.
  const header = headerOf(list(specTable([S1, S2])))
  for (const [status, sources, bad] of [
    ['implemented', 'sources:\n  - mocks/S001_login.html', true], ['implemented', 'sources: [mocks/S001_login.html, "specs/screens/*.md"]', true],
    ['implemented', "sources:\n  # 注記\n  - './mocks/*.html'   # 注記\n  - specs/screens/", true], ['"implemented"', 'sources: [mocks/**/*.html]', true],
    ['implemented', 'sources:\n  - mocks/S001_login.html\n  - src/login/**', false], ['implemented', 'sources: [mocks/**]', false],
    ['implemented', 'sources: [src/mocks/S001_login.html]', false], ['agreed', 'sources: [mocks/S001_login.html]', false],
    ['implemented', 'sources: [mocks/none.html]', false], ['implemented', 'sources: []', false],
    // Without a status a specification counts as implemented.
    [undefined, 'sources: [mocks/S001_login.html]', true], [undefined, 'sources: [src/**]', false], [undefined, 'sources: []', false]
  ]) during(login, status ? header(status, sources) : header('x', sources).replace('status: x\n', ''), () => assert.deepEqual(errors(), bad ? ['sources-design-only'] : [], sources))

  // For a whole project a long list is cut, and says so.
  const { describe, summary } = await load(tools, 'screens/inspect.mjs')
  const paths = Array.from({ length: 25 }, (_, i) => 'p' + i), item = { code: 'x', paths, message: 'm', next: 'n' }
  assert.deepEqual(summary({ managed: true, ok: true, errors: [{ ...item, screen: null, screens: paths }], notes: [item, { ...item, paths: ['p'] }], screens: [] }), { managed: true, ok: true, states: {}, screens: [],
    errors: [{ code: 'x', screen: null, paths: paths.slice(0, 10), screens: paths.slice(0, 10), message: 'm（ほか 15 件）', next: 'n' }],
    notes: [{ code: 'x', paths: paths.slice(0, 10), message: 'm（ほか 15 件）', next: 'n' }, { code: 'x', paths: ['p'], message: 'm', next: 'n' }] })
  // A target that is written in code points is named as it is written, and lines for a person hold no controls.
  during(doc(S1), page(S1) + '[x](%1b%5b31m%20%E6%8C%87%E7%A4%BA.md)\n', () => {
    const { paths } = look().screens[0].findings.find(item => item.code === 'link-dangling')
    assert.deepEqual(paths, [doc(S1), 'specs/screens/%1b%5b31m%20%E6%8C%87%E7%A4%BA.md'])
  })
  assert.equal(describe({ screen: 'A', message: 'm', paths: ['a\u001b[31m\nb\u202ec'], next: 'n' }), 'A: m（a?[31m?b?c） → n')
  assert.equal(describe({ screen: 'A', message: 'm', paths: ['a\u200bb\u{e0049}c\u2028d\u009be\u3164f'], next: 'n' }), 'A: m（a?b?c?d?e?f） → n')
  // A registry that cannot be used names its reason, and nothing is guessed from the files.
  // One that a later version of the plugin wrote is not broken, and must not be taken back.
  for (const [body, reason, code, next] of [['{', /JSON/, 'registry-invalid', /git log/], [Buffer.from([0xff, 0xfe]), /UTF-8/, 'registry-invalid', /git log/],
    [JSON.stringify({ version: 'x', screens: [] }), /版 "x"/, 'registry-invalid', /git log/],
    [JSON.stringify({ version: 9, screens: [], more: {} }), /台帳の版は 9/, 'registry-newer', /^プラグインを更新する。台帳を戻したり書き換えたりしない$/]]) {
    during(files.registry, body, () => {
      const found = look()
      assert.deepEqual([found.managed, found.ok, found.errors.map(item => item.code), found.screens], [true, false, [code], []])
      assert.match(found.errors[0].message, reason)
      assert.match(found.errors[0].next, next)
    })
  }
  project.put(files.state, JSON.stringify({ harness_spec_version: '2.0' }))
  assert.deepEqual(errors(), ['state-version'])
  project.put(files.state, JSON.stringify({ harness_spec_version: '2.1' }))
  assert.deepEqual(errors(), [])

  // Files in the fixed places that nobody registered.
  for (const path of [doc('S003_new'), mock('S003_new'), mock('s001_LOGIN2'), image('S004'), mock('a b'), 'specs/screens/README.md', 'mocks/_part.html', 'mocks/data.json']) project.put(path, 'x')
  const extra = look({ full: true }).notes
  assert.deepEqual(extra.map(item => [item.code, ...item.paths]), [['unregistered', doc('S003_new'), mock('S003_new')], ['unregistered', image('S004')],
    ['unregistered', mock('s001_LOGIN2')], ['unregistered', mock('a b')]])
  assert.match(extra.at(-1).message, /使えない名前/)
  assert.deepEqual(look().notes, [], 'only the full check looks for them')
  // A name that is not UTF-8 is listed altered, and nothing is found under it. It stops neither command.
  if (process.platform === 'linux') {
    const bad = Buffer.concat([Buffer.from(project.at('mocks') + '/'), Buffer.from([0x83, 0x8d]), Buffer.from('.html')])
    writeFileSync(bad, 'x')
    assert.match(look({ full: true }).notes.find(item => item.message.includes('UTF-8 でない')).message, /読めない名前/)
    during(doc(S1), null, () => assert.ok(look().errors.some(item => item.code === 'screen-missing')))
    unlinkSync(bad)
  }
  if (!win) {
    project.put(mock('S001_LOGIN'), 'x')
    assert.match(look({ full: true }).notes[0].message, /大文字と小文字だけが違う: S001_login/)
    project.remove(mock('S001_LOGIN'))
  }

  // Links and other names of a file are not read, whatever they lead to.
  const outside = join(home, 'outside ' + Math.random().toString(36).slice(2))
  mkdirSync(outside)
  writeFileSync(join(outside, S1 + '.html'), html(S1))
  const kept = readFileSync(project.at(mock(S1)))
  project.remove(mock(S1))
  linkSync(join(outside, S1 + '.html'), project.at(mock(S1)))
  assert.ok(look().errors.some(item => item.code === 'unsafe-path' && item.paths[0] === mock(S1)))
  project.remove(mock(S1))
  project.put(mock(S1), kept)
  renameSync(project.at('mocks'), project.at('moved'))
  symlinkSync(project.at('moved'), project.at('mocks'), folderLink)
  assert.ok(look().errors.filter(item => item.code === 'unsafe-path').length >= 4)
  unlinkSync(project.at('mocks'))
  renameSync(project.at('moved'), project.at('mocks'))
  mkdirSync(project.at('src'), { recursive: true })
  if (win) {
    renameSync(project.at(doc(S1)), project.at(doc('X')))
    renameSync(project.at(doc('X')), project.at(doc('S001_LOGIN')))
    assert.match(look().errors.find(item => item.code === 'unsafe-path').message, /大文字と小文字/)
    renameSync(project.at(doc('S001_LOGIN')), project.at(doc('X')))
    renameSync(project.at(doc('X')), project.at(doc(S1)))
  }
}

// --- What is too large, not a file of its own or not UTF-8, and lines that take a slow pattern minutes ----------
async function limitRules(tools) {
  const { project, look, registry, list, cells, table, specTable, recorded, shot, during } = await workbench(tools)
  project.put(files.parent, '- [仕様](specs/README.md)\n- [画面一覧](design/README.md)\n')
  project.put(login, spec('ログイン', '\n' + list(specTable([S1, S2]))))
  project.put(image(S1), png('1'))
  project.put(files.index, table([cells(S1, undefined, `[${S1}.png](../../../${image(S1)})`), cells(S2)]))
  registry(screens => { screens[S1].mock = recorded(S1); screens[S1].capture = shot(S1); screens[S2].mock = recorded(S2) })
  assert.equal(look().ok, true)
  const header = headerOf(list(specTable([S1, S2])))
  // Whatever the kind of file: another name of it, one that is too large, and a document that is not UTF-8.
  const large = { [login]: 8, [doc(S1)]: 8, [mock(S1)]: 16, [image(S1)]: 64, 'mocks/_tokens.html': 16, [files.index]: 8 }
  for (const [path, MiB] of Object.entries(large)) {
    const unusable = reason => {
      const { ok, errors } = look()
      const found = errors.filter(item => item.code === 'unsafe-path' && item.paths[0] === path)
      assert.deepEqual([ok, found.length > 0, found.every(item => reason.test(item.message))], [false, true, true], path + ' ' + reason)
    }
    const other = join(home, 'another name')
    linkSync(project.at(path), other)
    try { unusable(/ハードリンク/) } finally { unlinkSync(other) }
    during(path, Buffer.alloc(MiB * 1024 * 1024 + 1, 32), () => unusable(/大きすぎる/))
    if (path.endsWith('.md')) during(path, Buffer.concat([readFileSync(project.at(path)), Buffer.from([0x83, 0x8d])]), () => unusable(/UTF-8 でない/))
  }
  // A long line takes no longer than its length. Each of these took from ten seconds to minutes in a pattern that starts over.
  const long = 400000
  for (const [path, body] of [[login, header('agreed', 'sources:\n  - ' + ' '.repeat(long) + 'x\u2028y')], [login, header('draft' + ' '.repeat(long) + 'x', 'sources: []')], [login, header('agreed', 'sources: [a' + ' '.repeat(long) + 'x]')],
    [doc(S1), page(S1) + '`'.repeat(long)], [doc(S1), page(S1) + 'x' + '`'.repeat(long) + 'x\n'], [doc(S1), page(S1) + Array.from({ length: 800 }, (_, i) => '`'.repeat(i + 1)).join('x') + '\n'],
    [doc(S1), page(S1) + '~'.repeat(long)], [doc(S1), page(S1) + '```\n'.repeat(long / 4) + '`'], [doc(S1), page(S1) + ']('.repeat(long / 2)]]) {
    during(path, body, () => {
      const at = performance.now()
      look()
      assert.ok(performance.now() - at < 4000, path + ' ' + body.slice(-20) + ' took ' + Math.round(performance.now() - at) + ' ms')
    })
  }
  // However often a document names a file, it is looked for once, and so is one that is not there.
  const { inspect } = await load(tools, 'screens/inspect.mjs'), opened = (await load(tools, 'project-files.mjs')).openFiles(project.root)
  let asked = 0
  const counting = { ...opened, stat: path => { asked++; return opened.stat(path) } }
  const rows = Array.from({ length: 5000 }, (_, i) => '| X' + i + ' | [a](b' + i + '.md) |\n').join('')
  for (const [path, body] of [[doc(S1), page(S1) + '[a](../../src/app.txt) [b](missing.md) '.repeat(20000)],
    [files.index, project.load(files.index).replace('<!-- project-harness:screens:end -->', rows + '\n$&')]]) {
    during(path, body, () => {
      asked = 0
      assert.ok(inspect(counting).ok === (path === doc(S1)))
      assert.ok(asked < 200, asked + ' lookups for ' + path)
    })
  }
}

// --- The commands: a plan first, then exactly that plan -------------------------------------------------------
function commandRules() {
  // A harness of version 2.0 with documents of its own. Its state has another layout than this plugin writes.
  const project = withScreens(create(home, '画面 案件'))
  const { baseline } = project.harness(['check', '--host', 'both'])
  const old = '{"harness_spec_version" : "2.0",\r\n "last_synced_commit":"' + baseline + '","last_synced_at":"2026-01-01","initialized_at":"2025-01-01","threshold_commits":7}'
  project.put(files.state, old)
  const list = '\uFEFF# 仕様と規約\r\n\r\n- [仕様](specs/README.md)\r\n- [詳細設計](system-designs/README.md)\r\n- [画面と操作](flows/README.md)\r\n' +
    '- [検証環境](environments/README.md)\r\n- [開発規約](conventions/README.md)\r\n- [構成](architecture/README.md)\r\n- [設計判断](decisions/README.md)\r\n- [用語集](glossary.md)\r\n\r\n手書きの行\r\n'
  project.put(files.parent, list)
  const windows = '\uFEFF' + page(S1).replaceAll('\n', '\r\n')
  project.put(doc(S1), windows)
  project.put('.gitignore', project.load('.gitignore') + '/specs/assets/\n')
  project.commit('documents')
  const plain = project.harness(['check', '--host', 'both'])
  assert.deepEqual(Object.keys(plain), ['mode', 'files', 'baseline', 'head', 'drift', 'threshold', 'stale'], 'a project without screens gets the answer it always got')
  assert.deepEqual(project.check(), { managed: false, ok: true, errors: [], screens: [], notes: [] })
  // Acceptance 01: looking, sorting the changes and initialising again leave a project of version 2.0 as it is.
  const untouched = project.tree()
  assert.deepEqual(project.harness(['init', '--host', 'both', '--apply']).files, [])
  assert.deepEqual(Object.keys(project.harness(['changes'])), ['baseline', 'head', 'product', 'design', 'harness'])
  project.screens(['refresh'], /台帳がない/)
  assert.deepEqual(project.tree(), untouched)
  const candidates = project.screens(['candidates'])
  assert.deepEqual(candidates.screens.map(item => [item.id, item.registered, item.screen, item.html, item.png]),
    [S1, S2].map(id => [id, false, doc(id), mock(id), null]))

  // What is not usable stops before anything is written.
  const calm = project.tree()
  const refused = (args, reason, code = 1) => {
    project.screens(args, reason, code)
    assert.deepEqual(project.tree(), calm, args.join(' '))
  }
  for (const [args, reason] of [
    [['register'], /--screen/], [['register', '--screen', S1], /画面 ID を使えない/], [['register', '--screen', S1 + '=login.md'], /主仕様は/],
    [['register', '--screen', '../x=specs/login-screen.md'], /画面 ID/], [['register', '--screen', '_tokens=specs/login-screen.md'], /画面 ID/],
    [['register', '--screen', S1 + '=specs/../../../secret.md'], /主仕様は/], [['register', ...both, ...both], /重複/],
    [['register', '--screen', 'S001=specs/login-screen.md', '--screen', 's001=specs/login-screen.md'], /大文字と小文字だけ/],
    [['register', ...both, '--apply'], /--expect/], [['register', ...both, '--expect', 'a'.repeat(64)], /--expect/], [['register', ...both, '--apply', '--expect', 'x'], /64 桁/],
    [['check', '--apply', '--expect', 'a'.repeat(64)], /使えない/], [['check', '--unknown'], /引数/], [['paint'], /コマンド/], [[], /コマンド/], [['register', 'extra', ...both], /コマンド/],
    [['register', ...both, '--link', '--link'], /重複/], [['check', '--screen', 'nul'], /画面 ID/], [['refresh', '--link'], /--link と --screen/], [['refresh', '--screen', S1], /--link と --screen/],
    [['candidates', '--full'], /使えない/]
  ]) refused(args, reason, 2)
  assert.equal(project.node('screens.mjs', ['check']).status, 2, 'without --root')
  for (const [args, reason] of [
    [['register', '--screen', S1 + '=specs/none.md'], /主仕様がない: .*none\.md/], [['register', '--screen', 'S009_none=specs/login-screen.md'], /画面設計書がない: specs\/screens\/S009_none\.md/],
    [['unregister', '--screen', S1], /登録されていない/], [['record', '--screen', S1, '--mock', '--inputs', 'a'.repeat(64)], /登録されていない/],
    [['register', ...both, '--apply', '--expect', 'a'.repeat(64)], /内容が変わった/]
  ]) refused(args, reason)
  // The baseline has to be sound before a screen is registered, and the version one that is known.
  for (const [state, reason] of [[null, /同期状態がない/], [old.replace('"2.0"', '"3.0"'), /Review harness version.*section 1/s], [old.replace(baseline, 'x'), /Invalid sync SHA.*section 1/s],
    [old.replace(baseline, '0'.repeat(40)), /Unreachable baseline.*section 1/s], ['{', /Invalid sync state JSON/]]) {
    if (state === null) project.remove(files.state)
    else project.put(files.state, state)
    const before = project.tree()
    project.screens(['register', ...both], reason)
    if (state !== null) assert.match(project.harness(['check', '--host', 'both'], reason), reason)
    assert.deepEqual(project.tree(), before)
    project.put(files.state, old)
  }

  // Registration: both screens of one specification, the lists, and the version of the harness alone.
  const done = project.apply(['register', ...both])
  assert.deepEqual(done.files.map(item => [item.path, item.action]), [[login, 'update'], [files.index, 'create'], [files.parent, 'update'], [files.registry, 'create'], [files.state, 'update']])
  assert.equal(project.load(files.state), old.replace('"2.0"', '"2.1"'))
  assert.equal(project.load(files.parent), list.replace('- [用語集]', '- [画面一覧](design/README.md)\r\n- [用語集]'))
  assert.equal(project.load(doc(S1)), windows, 'the document of a screen changes only when it is asked for')
  assert.deepEqual(project.apply(['register', ...both]).files, [], 'the second time changes nothing')
  assert.deepEqual(project.apply(['refresh']).files, [])
  assert.deepEqual(project.harness(['init', '--host', 'both', '--apply']).files, [])
  project.screens(['check', '--screen', 'S009_none'], /S009_none は台帳に登録されていない/)
  project.screens(['refresh', '--link', '--screen', 'S009_none'], /S009_none は台帳に登録されていない/)
  // From the specification and the list, every file of a screen is one link away.
  const reach = from => [...project.load(from).matchAll(/\]\(([^)]+)\)/g)].map(match => posix.normalize(posix.join(posix.dirname(from), match[1])))
  assert.deepEqual([S1, S2].filter(id => !reach(login).includes(doc(id))), [])
  for (const id of [S1, S2]) for (const path of [login, doc(id), mock(id)]) assert.ok(reach(files.index).includes(path), id + ' ' + path)
  assert.ok(reach(files.parent).includes(files.index))
  for (const path of [...reach(login), ...reach(files.index)]) assert.ok(project.exists(path), path)

  // The document gets its links on request, in its own line endings, and the text before them stays.
  project.apply(['refresh', '--link', '--screen', S1, '--screen', S2])
  assert.ok(project.load(doc(S1)).startsWith(windows + '\r\n<!-- project-harness:links:begin -->\r\n'))
  assert.ok(!/[^\r]\n/.test(project.load(doc(S1))))
  assert.deepEqual(project.apply(['refresh', '--link', '--screen', S1, '--screen', S2]).files, [])
  const { screens: [, second] } = project.check()
  assert.deepEqual(second.findings.map(item => item.code), ['mock-unverified', 'capture-missing'])

  // Recording a mock takes the inputs that were read before the work, and each of them counts.
  const { inputs } = project.check(S1).screens[0]
  for (const path of [login, doc(S1), 'mocks/_tokens.html', 'mocks/_layout.html']) {
    const before = project.load(path)
    for (const change of [() => project.put(path, before + '変更\r\n'), ...(path.startsWith('mocks') ? [() => project.remove(path)] : [])]) {
      change()
      project.screens(['record', '--screen', S1, '--mock', '--inputs', inputs], /着手前に控えた入力/)
      project.put(path, before)
    }
  }
  // Neither an empty mock nor one that was made from a template that cannot be used is recorded.
  for (const [path, change, reason] of [[mock(S1), () => project.put(mock(S1), ' \n'), /モックが空か/], ['mocks/_tokens.html', () => linkSync(project.at('mocks/_tokens.html'), join(home, 'second name')), /共通雛形を使えない/]]) {
    const before = readFileSync(project.at(path))
    change()
    project.screens(['record', '--screen', S1, '--mock', '--inputs', inputs], reason)
    rmSync(join(home, 'second name'), { force: true })
    project.put(path, before)
  }
  for (const [args, reason] of [[['--mock'], /--inputs/], [['--mock', '--capture'], /どちらか/], [[], /どちらか/], [['--mock', '--inputs', inputs, '--reviewed'], /--capture で使う/],
    [['--capture'], /--task/], [['--capture', '--reviewed', '--task', task], /一緒に使えない/], [['--capture', '--inputs', inputs], /--mock で使う/]]) {
    project.screens(['record', '--screen', S1, ...args], reason, 2)
  }
  project.screens(['record', '--screen', S1, '--capture', '--reviewed'], /画像がない/)
  recordMock(project, S1)
  recordMock(project, S2)
  assert.deepEqual([project.codes(S1), project.codes(S2)], [[S1, S2].map(() => ['記録時から変更なし', 'capture-missing'])].flat())
  assert.deepEqual(recordMock(project, S1).files, [])
  // Registering a screen once more keeps what is recorded for it.
  const recordedBefore = project.load(files.registry)
  assert.deepEqual(project.apply(['register', ...both]).files, [])
  assert.equal(project.load(files.registry), recordedBefore)
  // In a checkout that turned the line ends, the same commands change nothing either, and nothing is out of date.
  {
    const paths = [login, files.index, files.parent, files.registry, doc(S1), doc(S2), mock(S1), mock(S2), 'mocks/_tokens.html', 'mocks/_layout.html']
    const kept = paths.map(path => [path, readFileSync(project.at(path))])
    for (const path of paths) project.put(path, project.load(path).replace(/\r?\n/g, '\r\n'))
    for (const args of [['register', ...both], ['refresh'], ['refresh', '--link', '--screen', S1, '--screen', S2]]) assert.deepEqual(project.screens(args).files, [], args.join(' '))
    assert.deepEqual([project.check().ok, project.check().screens.map(item => item.state)], [true, [S1, S2].map(() => '記録時から変更なし')])
    // Nor where a formatter gave every value a line of its own.
    project.put(files.registry, JSON.stringify(JSON.parse(project.load(files.registry)), null, 2) + '\n')
    assert.deepEqual([project.screens(['refresh']).files, project.check().screens.map(item => item.state)], [[], [S1, S2].map(() => '記録時から変更なし')])
    for (const [path, body] of kept) project.put(path, body)
  }

  // Adding the image and its link: the same document stays the recorded one, for this screen alone.
  project.put(doc(S2), project.load(doc(S2)).replace('項目', '変更した項目'))
  for (const id of [S1, S2]) {
    project.put(image(id), png(id))
    // Files that Git ignores are named when they are recorded: nobody else would get them.
    const { notes } = recordCapture(project, id, captured(project, id), '--link')
    assert.deepEqual(notes.map(item => [item.code, ...item.paths]), [['ignored', image(id)]])
  }
  assert.ok(project.load(doc(S1)).includes('\r\n\r\n![画面イメージ](../assets/' + S1 + '.png)\r\n'))
  assert.deepEqual(project.codes(S1), ['記録時から変更なし'])
  assert.deepEqual(project.codes(S2), ['要確認', 'screen-changed'], 'the change that was not reflected stays visible')
  // A line of the user in the section would be lost. The command stops, and says where the line belongs.
  {
    const kept = readFileSync(project.at(doc(S1)))
    project.put(doc(S1), project.load(doc(S1)).replace('<!-- project-harness:links:end', '会員番号は 8 桁\r\n<!-- project-harness:links:end'))
    project.screens(['refresh', '--link', '--screen', S1], /管理欄に、プラグインが書いた行以外の記述がある.*S001_login\.md/)
    assert.deepEqual(project.codes(S1), ['要確認', 'screen-changed'])
    project.put(doc(S1), kept)
  }
  // The same for the specification, when another screen of it is registered.
  project.put(doc('S003_menu'), page('S003_menu'))
  project.apply(['register', '--screen', 'S003_menu=specs/login-screen.md'])
  assert.deepEqual([project.codes(S1), project.codes(S2)[1], project.codes('S003_menu')], [['記録時から変更なし'], 'screen-changed', ['未作成', 'capture-missing', 'mock-missing']])
  assert.deepEqual(project.check(S2).screens[0].findings.map(item => item.code), ['screen-changed'], 'and nothing else is claimed to have changed')
  project.put(login, project.load(login).replace('目的と', '目的・'))
  project.apply(['unregister', '--screen', 'S003_menu'])
  assert.ok(project.codes(S1).includes('spec-changed'), 'a change of the text is not taken for one of the section')
  assert.ok(project.exists(doc('S003_menu')) && !project.load(files.registry).includes('S003_menu') && !project.load(login).includes('S003_menu'))
  // A link that the document already has in its own text is not added again.
  project.put(doc('S003_menu'), page('S003_menu') + '[モック](../../mocks/S003_menu.html)\n')
  project.put(mock('S003_menu'), html('S003_menu'))
  assert.deepEqual(project.apply(['register', '--screen', 'S003_menu=specs/login-screen.md', '--link']).files.map(item => item.path).includes(doc('S003_menu')), false)
  project.apply(['unregister', '--screen', 'S003_menu'])
  for (const id of [S1, S2]) recordMock(project, id)

  // The records of a capture: what was rendered, never what lies there now.
  project.put(mock(S1), html(S1, '新しい画面'))
  assert.deepEqual(project.codes(S1), ['要確認', 'capture-html-changed', 'html-edited'])
  recordMock(project, S1)
  assert.deepEqual(project.codes(S1), ['再撮影候補', 'capture-html-changed'], 'chapter 2: the old image is a candidate for another capture')
  const wrong = (change, reason, more = {}) => project.screens(['record', '--screen', more.id ?? S1, '--capture', '--task', more.task ?? task, '--entry', more.entry ?? captured(project, S1, change)], reason, more.code)
  wrong({ result: 'confirm', existingSha256: 'a'.repeat(64) }, /書いていない撮影/)
  wrong({ result: 'failed', reason: 'timeout', pngSha256: null, inputs: null, resources: null }, /書いていない撮影/)
  wrong({ screen: S2 }, /別の画面/)
  wrong({ pngSha256: 'a'.repeat(64) }, /画像が変わっている/)
  // The names of the files that were rendered come from the project. What the registry cannot hold is not written.
  const names = (...paths) => ({ resources: paths.map(path => ({ path, sha256: 'a'.repeat(64) })) })
  for (const change of [names('../secret'), names('mocks/../secret'), names('css/site.css'), names('mocks/a\nb.css'), names('mocks/a\u0007.css'),
    names('mocks/a.css', 'mocks/a.css'), names(mock(S1)), names('mocks/' + 'x'.repeat(1000)), names(...Array.from({ length: 501 }, (_, i) => 'mocks/' + i)),
    { resources: ['mocks/a.css'] }, { resources: [{ path: 'mocks/a.css' }] }, { resources: [{ path: 'mocks/a.css', sha256: 'x' }] }]) {
    const kept = project.load(files.registry)
    wrong(change, /撮影の記録を台帳に書けない.*何も記録していない/)
    assert.equal(project.load(files.registry), kept)
  }
  recordCapture(project, S1, captured(project, S1, names(...Array.from({ length: 500 }, (_, i) => 'mocks/' + i))))
  assert.equal(JSON.parse(project.load(files.registry)).screens[0].capture.resources.length, 500)
  wrong({}, /指定した行がない/, { entry: 'a'.repeat(64) })
  wrong({}, /撮影の記録がない/, { task: '20261225_09_none' })
  wrong({}, /--task/, { task: '../x', code: 2 })
  wrong({}, /登録されていない/, { id: 'S009_none' })
  // The inputs changed after the rendering that was approved: the image is the old one.
  const stale = { mockSha256: 'b'.repeat(64), inputs: 'changed' }
  recordCapture(project, S1, captured(project, S1, stale))
  assert.deepEqual(project.codes(S1), ['再撮影候補', 'capture-html-changed'])
  recordCapture(project, S1, captured(project, S1))
  assert.deepEqual(project.codes(S1), ['記録時から変更なし'])
  // A capture that found the same image there already is as good as one that wrote it.
  project.apply(['record', '--screen', S1, '--capture', '--clear'])
  recordCapture(project, S1, captured(project, S1, { result: 'unchanged' }))
  assert.deepEqual(project.codes(S1), ['記録時から変更なし'])
  // Without the record of the rendering nothing is claimed.
  for (const change of [{ inputs: 'unrecorded', mockSha256: null, resources: null }, { resources: undefined }, { mockSha256: null }, { inputs: undefined }, { inputs: 'guessed' }]) {
    const { notes } = recordCapture(project, S1, captured(project, S1, change))
    assert.equal(notes[0].code, 'capture-unverified')
    assert.deepEqual(project.codes(S1), ['未照合', 'capture-unverified'])
    recordCapture(project, S1, captured(project, S1))
  }
  // A person compared the image with the mock: the files of the last rendering are taken as they are now.
  project.put('mocks/css/site.css', 'p { color: red }\n')
  assert.deepEqual(project.codes(S1), ['再撮影候補', 'capture-resource-changed'])
  project.apply(['record', '--screen', S1, '--capture', '--reviewed'])
  assert.deepEqual(project.codes(S1), ['記録時から変更なし'])
  project.remove('mocks/css')
  assert.deepEqual([project.node('screens.mjs', ['check', '--root', project.root]).status, project.node('harness.mjs', ['check', '--host', 'both', '--root', project.root]).status], [1, 1])
  project.apply(['record', '--screen', S1, '--capture', '--reviewed'])
  assert.deepEqual(project.codes(S1), ['未照合', 'capture-inputs-unknown'])
  project.put('mocks/css/site.css', 'p { color: red }\n')
  recordCapture(project, S1, captured(project, S1))

  // Shared files that Git ignores are named, and the rules stay as they are.
  assert.deepEqual(project.check().notes.map(item => [item.code, ...item.paths]), [['ignored', image(S1), image(S2)]])
  const rules = project.load('.gitignore')
  project.put('.gitignore', rules + '/.agent/references/design/\n')
  project.screens(['refresh'], /Git で共有できない/)
  project.put('.gitignore', rules.replace('/specs/assets/\n', ''))
  assert.deepEqual(project.check().notes, [])

  // The baseline belongs to the product. One that HEAD does not reach stops the check of the harness and the change
  // of the version, but no work on the screens.
  const current = project.load(files.state)
  project.put(files.state, current.replace(baseline, '0'.repeat(40)))
  project.harness(['check', '--host', 'both'], /Unreachable baseline/)
  assert.deepEqual(project.apply(['refresh']).files, [])
  project.apply(['record', '--screen', S1, '--mock', '--clear'])
  recordMock(project, S1)
  project.put(files.state, project.load(files.state).replace('"2.1"', '"2.0"'))
  project.screens(['refresh'], /Unreachable baseline/)
  project.put(files.state, current)

  // The version, the baseline, the dates and the threshold of the product were never touched.
  assert.equal(project.load(files.state), old.replace('"2.0"', '"2.1"'))
  // The check of the harness tells the same in short.
  assert.deepEqual(project.harness(['check', '--host', 'both']).screens, { managed: true, ok: true, errors: [], notes: [], states: { 記録時から変更なし: 1, 再撮影候補: 1 },
    screens: [{ id: S2, state: '再撮影候補', codes: ['capture-resource-changed'] }] })
  recordCapture(project, S2, captured(project, S2))
  assert.deepEqual(project.harness(['check', '--host', 'both']).screens, { managed: true, ok: true, errors: [], notes: [], states: { 記録時から変更なし: 2 }, screens: [] })
  project.remove(doc(S2))
  const broken = project.node('harness.mjs', ['check', '--host', 'both', '--root', project.root])
  assert.equal(broken.status, 1)
  assert.deepEqual([JSON.parse(broken.stdout).screens.errors[0].code, JSON.parse(broken.stdout).baseline], ['screen-missing', baseline])
  assert.match(broken.stderr, /S002_reset: 画面設計書がない.*specs\/screens\/S002_reset\.md/)
  // A broken screen is taken out of the registry, and the others can still be worked on.
  project.apply(['refresh'])
  assert.match(project.load(files.index), /S002_reset \| .* \| 欠落 \|/)
  assert.match(project.load(login), /\| S002_reset \| 欠落 \|/)
  assert.deepEqual(project.apply(['refresh']).files, [])
  assert.deepEqual(project.check(S1).screens[0].findings, [])
  project.apply(['unregister', '--screen', S2])
  assert.equal(project.check().ok, true)
  project.apply(['unregister', '--screen', S1])
  assert.deepEqual([project.check().ok, JSON.parse(project.load(files.registry)).screens], [true, []])
  assert.ok(!project.load(login).includes('project-harness:screens') && project.load(files.index).includes('登録された画面はない'))
  for (const path of [doc(S1), mock(S1), mock(S2), image(S1)]) assert.ok(project.exists(path), path + ' has to stay')
  assert.equal(project.harness(['check', '--host', 'both']).screens.managed, true)
  return baseline
}

// --- Acceptance 04: files that several screens share change after a version was saved -------------------------
function sharedRules() {
  const project = withScreens(create(home, '保存後 案件'))
  project.apply(['register', ...both, '--link'])
  for (const id of [S1, S2]) {
    recordMock(project, id)
    project.put(image(id), png(id))
    recordCapture(project, id, captured(project, id), '--link')
  }
  const head = project.commit('screens')
  project.put(files.state, project.load(files.state).replace(/"last_synced_commit": "[^"]+"/, '"last_synced_commit": "' + head + '"'))
  project.commit('synchronised')
  const local = join(plugin, 'references/scripts/local-design.mjs')
  const progress = '.agent/.local/work/' + task + '/progress.md'
  project.put(progress, '# 進捗\n')
  const version = (action, id, ...more) => {
    const run = spawnSync(process.execPath, [local, action, '--root', project.root, '--task', task, '--screen', id, ...more], project.options)
    assert.equal(run.status, 0, run.stderr)
    return JSON.parse(run.stdout)
  }
  for (const id of [S1, S2]) {
    const { sha256: expect, progressSha256 } = version('snapshot', id)
    version('snapshot', id, '--apply', '--expect', expect, '--expect-progress', progressSha256)
  }
  const saved = () => [S1, S2].map(id => Object.values(version('status', id).files).map(item => item.state))
  const calm = ['記録時から変更なし']
  const same = [['unchanged', 'unchanged'], ['unchanged', 'unchanged']]
  // The same answer without a commit, with one, and from the check of the harness, which has nothing to synchronise.
  const seen = expected => {
    for (const { screens } of [project.check(), project.check(undefined, '--full')]) {
      assert.deepEqual(screens.map(item => [item.state, ...item.findings.map(found => found.code)]), expected)
    }
    const { drift, stale, screens } = project.harness(['check', '--host', 'both'])
    assert.deepEqual([drift, stale, screens.screens.map(item => [item.state, ...item.codes])], [0, false, expected.filter(([state]) => state !== '記録時から変更なし')])
  }
  seen([calm, calm])
  assert.deepEqual(saved(), same)
  for (const [path, body, states, texts = same] of [
    ['mocks/_tokens.html', '<style>:root { --main: #654321 }</style>\n', [['要確認', 'tokens-changed'], ['要確認', 'tokens-changed']]],
    ['mocks/_layout.html', '<main class="wide"></main>\n', [['要確認', 'layout-changed'], ['要確認', 'layout-changed']]],
    [doc(S1), project.load(doc(S1)).replace('項目', '別の項目'), [['要確認', 'screen-changed'], calm], [['changed', 'unchanged'], same[1]]],
    [mock(S2), html(S2, '別の画面'), [calm, ['要確認', 'html-edited', 'capture-html-changed']], [same[0], ['unchanged', 'changed']]],
    ['mocks/css/site.css', 'p { color: red }\n', [['再撮影候補', 'capture-resource-changed'], ['再撮影候補', 'capture-resource-changed']]],
    [image(S1), png('別の画像'), [['要確認', 'png-edited'], calm]]
  ]) {
    const before = readFileSync(project.at(path))
    project.put(path, body)
    seen(states)
    assert.deepEqual(saved(), texts, path)
    if (path !== 'mocks/css/site.css') {
      project.commit('a change of ' + path)
      seen(states)
    }
    project.put(path, before)
    if (path !== 'mocks/css/site.css') project.commit('back to the recorded ' + path)
    seen([calm, calm])
  }
}

// --- Putting a project in order again after files or the registry went missing ---------------------------------
function repairRules() {
  const project = withScreens(create(home, '修復'))
  const codes = () => {
    const run = project.node('screens.mjs', ['check', '--root', project.root])
    return JSON.parse(run.stdout).errors.map(item => [item.screen, item.code].join(' '))
  }
  project.put(refs + 'specs/menu.md', spec('メニュー'))
  project.put(refs + 'specs/README.md', '- [ログイン](login-screen.md)\n- [メニュー](menu.md)\n')
  project.put(doc('S003_menu'), page('S003_menu'))
  project.apply(['register', ...both, '--screen', 'S003_menu=specs/menu.md', '--link'])
  project.put(image(S2), png('2'))
  recordMock(project, S2)
  recordCapture(project, S2, captured(project, S2), '--link')
  // A renamed screen: the old ID leaves the registry although nothing of it is there, and the new one enters.
  for (const [from, to] of [[doc(S2), doc('S002_new')], [mock(S2), mock('S002_new')], [image(S2), image('S002_new')]]) renameSync(project.at(from), project.at(to))
  assert.deepEqual(codes(), [S2 + ' screen-missing', S2 + ' mock-lost', S2 + ' capture-lost'])
  const { errors } = JSON.parse(project.node('screens.mjs', ['check', '--root', project.root]).stdout)
  assert.match(errors[1].next, /改名の候補）: mocks\/S002_new\.html/)
  assert.match(errors[2].next, /改名の候補）: specs\/assets\/S002_new\.png/)
  // The others can be registered, recorded and put in order meanwhile.
  project.put(doc('S004_help'), page('S004_help'))
  project.apply(['register', '--screen', 'S004_help=specs/menu.md'])
  const { inputs } = JSON.parse(project.node('screens.mjs', ['check', '--screen', S1, '--root', project.root]).stdout).screens[0]
  project.apply(['record', '--screen', S1, '--mock', '--inputs', inputs])
  project.apply(['unregister', '--screen', S2])
  project.apply(['register', '--screen', 'S002_new=specs/login-screen.md'])
  const links = JSON.parse(project.node('screens.mjs', ['check', '--root', project.root]).stdout).errors
  assert.deepEqual(links.map(item => [item.screen, item.code, ...item.paths]), [['S002_new', 'link-broken', doc('S002_new'), mock(S2), image(S2)]], 'the document still leads to the old names')
  project.apply(['refresh', '--link', '--screen', 'S002_new'])
  assert.deepEqual([codes(), project.codes('S002_new')], [[], ['未照合', 'capture-unverified', 'mock-unverified']])
  // A specification under another name: its screens leave the registry and come back with the new one.
  renameSync(project.at(refs + 'specs/menu.md'), project.at(refs + 'specs/top.md'))
  project.put(refs + 'specs/README.md', project.load(refs + 'specs/README.md').replace('menu.md', 'top.md'))
  assert.deepEqual(codes(), ['S003_menu spec-missing', 'S004_help spec-missing', ' index-mismatch'])
  project.apply(['unregister', '--screen', 'S003_menu', '--screen', 'S004_help'])
  project.apply(['register', '--screen', 'S003_menu=specs/top.md', '--screen', 'S004_help=specs/top.md'])
  assert.deepEqual(codes(), [])
  for (const [from, to] of [['top.md', 'menu.md']]) {
    project.apply(['unregister', '--screen', 'S003_menu', '--screen', 'S004_help'])
    renameSync(project.at(refs + 'specs/' + from), project.at(refs + 'specs/' + to))
    project.put(refs + 'specs/README.md', project.load(refs + 'specs/README.md').replace(from, to))
    project.apply(['register', '--screen', 'S003_menu=specs/menu.md', '--screen', 'S004_help=specs/menu.md'])
  }
  // A specification that was archived, and one that is gone together with every file of its screens.
  mkdirSync(project.at(refs + 'specs/archive'))
  renameSync(project.at(refs + 'specs/menu.md'), project.at(refs + 'specs/archive/menu.md'))
  assert.deepEqual(codes(), ['S003_menu spec-missing', 'S004_help spec-missing'])
  project.remove(doc('S003_menu'))
  project.apply(['unregister', '--screen', 'S003_menu', '--screen', 'S004_help'])
  assert.deepEqual(codes(), [])
  // An image that was removed on purpose: its record goes, the one of the mock stays, and the document loses the link
  // on request. The same for a mock.
  project.put(image(S1), png('1'))
  recordCapture(project, S1, captured(project, S1), '--link')
  assert.deepEqual([codes(), project.codes(S1)], [[], ['記録時から変更なし']])
  const recorded = () => JSON.parse(project.load(files.registry)).screens.find(entry => entry.id === S1)
  const full = recorded()
  project.remove(image(S1))
  assert.deepEqual(codes(), [S1 + ' capture-lost'])
  assert.match(JSON.parse(project.node('screens.mjs', ['check', '--root', project.root]).stdout).errors[0].next, /確認してから.*Git の履歴から戻す.*record --capture --clear/)
  // The list says that the image is gone, and not that there never was one.
  assert.match(project.node('screens.mjs', ['refresh', '--root', project.root]).stdout, /\| 欠落 \|"/)
  for (const more of [['--inputs', 'a'.repeat(64)], ['--task', task, '--entry', 'a'.repeat(64)], ['--reviewed'], ['--mock']]) {
    project.screens(['record', '--screen', S1, '--capture', '--clear', ...more], /--clear は|どちらか/, 2)
  }
  project.screens(['record', '--screen', S1, '--clear'], /どちらか/, 2)
  const cleared = project.apply(['record', '--screen', S1, '--capture', '--clear'])
  assert.deepEqual(cleared.files.map(item => item.path), [files.index, files.registry])
  assert.deepEqual(recorded(), { ...full, capture: null })
  assert.deepEqual([codes(), project.load(files.index).includes('| 未撮影 |')], [[S1 + ' link-broken'], true])
  project.apply(['record', '--screen', S1, '--capture', '--clear', '--link'])
  assert.deepEqual([codes(), project.codes(S1), project.load(doc(S1)).includes('assets')], [[], ['記録時から変更なし', 'capture-missing'], false])
  assert.deepEqual(project.apply(['record', '--screen', S1, '--capture', '--clear', '--link']).files, [], 'nothing is left to clear')
  project.put(image(S1), png('1'))
  recordCapture(project, S1, captured(project, S1))
  const { capture } = recorded()
  const kept = project.load(mock(S1))
  project.remove(mock(S1))
  assert.deepEqual(codes(), [S1 + ' mock-lost'])
  project.apply(['record', '--screen', S1, '--mock', '--clear', '--link'])
  assert.deepEqual([codes(), recorded().mock, recorded().capture, project.exists(image(S1))], [[], null, capture, true])
  project.put(mock(S1), kept)
  project.apply(['record', '--screen', S1, '--capture', '--clear', '--link'])
  assert.deepEqual([recorded().capture, project.exists(image(S1))], [null, true], 'the file itself stays')
  project.remove(image(S1))
  project.apply(['refresh', '--link', '--screen', S1])
  recordMock(project, S1, '--link')
  // The version alone was left behind.
  const state = project.load(files.state)
  project.put(files.state, state.replace('"2.1"', '"2.0"'))
  assert.deepEqual(codes(), [' state-version'])
  assert.deepEqual(project.apply(['refresh']).files.map(item => item.path), [files.state])
  assert.equal(project.load(files.state), state)
  // A registry that cannot be restored is taken away, and the screens are registered anew without their records.
  project.put(files.registry, '<<<<<<< HEAD\n')
  assert.deepEqual(codes(), [' registry-invalid'])
  project.screens(['register', ...both.slice(0, 2)], /台帳を読めない/)
  project.remove(files.registry)
  assert.deepEqual(codes(), [' registry-missing'])
  project.apply(['register', ...both.slice(0, 2)])
  assert.deepEqual([codes(), project.codes(S1)], [[], ['未照合', 'capture-missing', 'mock-unverified']])
  project.apply(['register', '--screen', 'S002_new=specs/login-screen.md'])
  assert.deepEqual(codes(), [])

  // What lies in the fixed places, by ID: also a mock or an image alone, names that no screen can have, and IDs
  // that differ in case from another one.
  project.remove(doc('S004_help'))
  for (const path of [mock('S005_mock'), image('S006_image'), image('s001_LOGIN'), mock('a b'), image('-x'), 'mocks/S007.HTML', 'mocks/_part.html']) project.put(path, 'x')
  mkdirSync(project.at(mock('S008_folder')))
  const none = { screen: null, html: null, png: null, conflicts: [] }
  assert.deepEqual(project.screens(['candidates']), { managed: true, screens: [
    { id: S1, registered: true, ...none, screen: doc(S1), html: mock(S1), conflicts: ['s001_LOGIN'] },
    { id: 'S002_new', registered: true, ...none, screen: doc('S002_new'), html: mock('S002_new'), png: image('S002_new') },
    { id: 'S005_mock', registered: false, ...none, html: mock('S005_mock') },
    { id: 'S006_image', registered: false, ...none, png: image('S006_image') },
    { id: 's001_LOGIN', registered: false, ...none, png: image('s001_LOGIN'), conflicts: [S1] }
  ], invalid: [{ path: 'mocks/S007.HTML', reason: '拡張子が .html でない' }, { path: mock('S008_folder'), reason: '通常のファイルでない（リンク・フォルダ・ハードリンク）' },
    { path: mock('a b'), reason: '画面 ID に使えない名前' }, { path: image('-x'), reason: '画面 ID に使えない名前' }] })
  project.remove(doc(S1))
  project.remove(mock(S1))
  assert.deepEqual(project.screens(['candidates']).screens[0], { id: S1, registered: true, ...none, conflicts: ['s001_LOGIN'] }, 'a registered screen without any file is listed too')
  project.put(files.registry, '{')
  assert.deepEqual(project.screens(['candidates']).screens.map(item => item.registered), [null, null, null, null], 'an unreadable registry leaves it open')
  // A folder of the project is no project, but one without a repository can be read.
  for (const command of ['check', 'candidates']) {
    assert.match(project.node('screens.mjs', [command, '--root', project.at('specs')]).stderr, /作業ツリーのルート/)
  }
  const bare = open(join(home, 'Git なし'), home)
  bare.put(mock('S001'), 'x')
  const alone = bare.node('screens.mjs', ['candidates', '--root', bare.root], { env: { GIT_CEILING_DIRECTORIES: forward(home) } })
  assert.deepEqual([alone.status, JSON.parse(alone.stdout).screens.map(item => item.id)], [0, ['S001']], alone.stderr)
}

// --- Two branches that recorded the same screen --------------------------------------------------------------------
// Each side looked at its own files. Git must not make a record out of both that nobody ever looked at, whatever the
// two sides changed, and whichever record is kept, the check names what it does not cover.
async function branchRules(tools = plugin, formatted = false) {
  const project = withScreens(create(home, '分岐 ' + Math.random().toString(36).slice(2), {}, { tools }))
  const { git } = project
  const commit = message => {
    if (formatted) project.put(files.registry, JSON.stringify(JSON.parse(project.load(files.registry)), null, 2) + '\n')
    return project.commit(message)
  }
  project.apply(['register', ...both])
  for (const id of [S1, S2]) recordMock(project, id)
  project.put(image(S1), png('1'))
  recordCapture(project, S1, captured(project, S1))
  project.put(doc('S003_menu'), page('S003_menu'))
  const base = commit('recorded')
  const change = { spec: () => project.put(login, project.load(login).replace('目的と', '目的・')), screen: () => project.put(doc(S1), project.load(doc(S1)).replace('項目', '別の項目')),
    tokens: () => project.put('mocks/_tokens.html', '<style>:root { --main: #654321 }</style>\n'), layout: () => project.put('mocks/_layout.html', '<main class="wide"></main>\n'),
    html: () => project.put(mock(S1), html(S1, '別の画面')), css: () => project.put('mocks/css/site.css', 'p { color: red }\n'), png: () => project.put(image(S1), png('2')) }
  let mixed = 0
  const record = { mock: () => recordMock(project, S1), capture: () => recordCapture(project, S1, captured(project, S1)) }
  for (const [ours, theirs, kind] of [['screen', 'html', 'mock'], ['spec', 'html', 'mock'], ['tokens', 'html', 'mock'], ['spec', 'layout', 'mock'], ['html', 'css', 'capture'], ['css', 'png', 'capture']]) {
    for (const [name, what] of [['ours', ours], ['theirs', theirs]]) {
      git('checkout', '-q', '-B', name, base)
      change[what]()
      record[kind]()
      assert.ok(!project.codes(S1).some(code => code.startsWith(kind === 'mock' ? 'spec-' : 'capture-')), what)
      commit(what)
    }
    git('checkout', '-q', 'ours')
    const merged = spawnSync('git', ['-C', project.root, '-c', 'user.name=Sample', '-c', 'user.email=sample@example.invalid', 'merge', '-q', '--no-edit', 'theirs'], project.options)
    const pair = ours + ' and ' + theirs
    assert.deepEqual([merged.status, git('diff', '--name-only', '--diff-filter=U')], [1, files.registry], pair + ' were put together')
    for (const side of ['--ours', '--theirs']) {
      git('checkout', '-q', side, '--', files.registry)
      const { screens: [found], ok } = project.check(S1)
      assert.deepEqual([ok, found.findings.some(item => item.level === 'review')], [true, true], pair + ' with the record of ' + side)
    }
    git('merge', '--abort')
    // Settled by a rule for the lines in conflict, the rest comes from both sides. Where a formatter gave every value a
    // line, that is one record out of two, which nothing may make a good one any more.
    for (const rule of ['ours', 'theirs']) {
      git('merge', '-q', '--no-edit', '-X', rule, 'theirs')
      const { screens: [found], ok } = project.check(S1)
      const unverified = () => project.check(S1).screens[0].findings.some(item => item.code === kind + '-unverified' && /混ざった/.test(item.message))
      assert.deepEqual([ok, found.findings.some(item => item.level === 'review')], [true, true], pair + ' settled for ' + rule)
      if (unverified()) {
        mixed++
        project.screens(['refresh'])
        project.apply(['register', '--screen', 'S003_menu=specs/login-screen.md'])
        assert.ok(unverified(), 'writing the file made a good record of it')
        // Nor does whoever confirms the image: which files it was made with, nobody knows any more.
        if (kind === 'capture') {
          project.apply(['record', '--screen', S1, '--capture', '--reviewed'])
          const { capture } = JSON.parse(project.load(files.registry)).screens.find(item => item.id === S1)
          assert.deepEqual([capture.resources, project.codes(S1).includes('capture-inputs-unknown')], [null, true])
        }
      }
      git('reset', '-q', '--hard', 'HEAD~1')
    }
  }
  assert.equal(mixed > 1, formatted, mixed + ' records were mixed')
  if (formatted) return
  // Different screens still come together without a conflict.
  for (const [name, id] of [['ours', S1], ['theirs', S2]]) {
    git('checkout', '-q', '-B', name, base)
    project.put(mock(id), html(id, '新しい ' + id))
    recordMock(project, id)
    project.commit(id)
  }
  git('merge', '-q', '--no-edit', 'ours')
  assert.deepEqual([S1, S2].map(id => project.codes(id)[0]), ['再撮影候補', '記録時から変更なし'])
}

// --- Two hosts and other writers: nothing of theirs is written over -------------------------------------------
function conflictRules() {
  const project = withScreens(create(home, '競合'))
  project.put(refs + 'specs/web/order.md', spec('注文'))
  project.put(refs + 'specs/web/README.md', '- [注文](order.md)\n')
  project.put(refs + 'specs/README.md', '- [ログイン](login-screen.md)\n- [web](web/README.md)\n')
  project.put(doc('S010_order'), page('S010_order'))
  project.put(mock('S010_order'), html('S010_order'))
  // Anything that the plan was made from may change before it is applied.
  const args = ['register', '--screen', S1 + '=specs/login-screen.md', '--screen', 'S010_order=specs/web/order.md', '--link']
  const { plan } = project.screens(args)
  for (const path of [login, doc(S1), mock(S1), files.parent, refs + 'specs/web/order.md']) {
    const before = project.load(path)
    project.put(path, before + 'ほかの人の変更\n')
    const now = project.tree()
    project.screens([...args, '--apply', '--expect', plan], /内容が変わった/)
    assert.deepEqual(project.tree(), now, path)
    project.put(path, before)
  }
  project.screens([...args.slice(0, -1), '--apply', '--expect', plan], /内容が変わった/)
  const before = project.tree()
  const total = project.screens(args).files.length
  assert.equal(total, 7)
  // Back to the documents as they were. Nothing of them is committed.
  function restore() {
    project.git('checkout', '--', '.agent')
    project.git('clean', '-qfd', '--', '.agent')
    for (const [path, body] of [[doc(S1), page(S1)], [doc('S010_order'), page('S010_order')], [login, spec('ログイン')], [refs + 'specs/web/order.md', spec('注文')],
      [refs + 'specs/web/README.md', '- [注文](order.md)\n'], [refs + 'specs/README.md', '- [ログイン](login-screen.md)\n- [web](web/README.md)\n']]) project.put(path, body)
    assert.deepEqual(project.tree(), before)
  }
  const interrupted = (extra, reason) => project.screens([...args, '--apply', '--expect', plan], reason, 1, { preload, env: extra })
  const message = interrupted({ OTHER_WRITER: project.at(login) }, /ほかの更新と競合/)
  assert.match(message, /書いたファイル: specs\/screens\/S001_login\.md、specs\/screens\/S010_order\.md\n書いていないファイル: \.agent\/references\/specs\/login-screen\.md/)
  assert.ok(project.load(login).endsWith('ほかの人の変更\n') && !project.load(login).includes('project-harness:'))
  assert.ok(!Object.keys(project.tree()).some(path => path.endsWith('.draft')))
  assert.ok(!project.exists(files.registry))
  assert.equal(project.check().managed, false, 'documents alone do not make a screen registered')
  restore()
  // The same for a file that is new to both: whoever makes it first keeps it.
  for (const path of [files.index, files.registry]) {
    interrupted({ OTHER_WRITER: project.at(path) }, /ほかの更新と競合/)
    assert.equal(project.load(path), 'ほかの人のファイル\n')
    restore()
  }
  // Stopped before each of the files in turn: what is missing is named, the check does not call it done, and the
  // same command finishes the work.
  for (let at = 1; at <= total; at++) {
    const text = interrupted({ FAIL_AT: String(at) }, /書けない（EACCES）/)
    assert.equal(/書いたファイル: (.*)/.exec(text)[1].split('、').filter(name => name !== 'なし').length, at - 1)
    assert.equal(/書いていないファイル: (.*)/.exec(text)[1].split('、').length, total - at + 1)
    assert.match(text, /再開: /)
    const check = project.node('screens.mjs', ['check', '--root', project.root])
    // Until the list is written nothing says that a screen is registered. From there on the check asks for the rest.
    assert.equal(check.status, at > 5 ? 1 : 0, 'stopped at ' + at + ': ' + check.stdout)
    const { files: rest } = project.screens(args)
    project.screens([...args, '--apply', '--expect', project.screens(args).plan])
    assert.equal(rest.length, total - at + 1)
    assert.equal(project.check().ok, true)
    if (at < total) restore()
  }
  // A specification of a package lies one level deeper.
  assert.ok(project.load(refs + 'specs/web/order.md').includes('](../../../../specs/screens/S010_order.md)'))
  // A name with spaces and brackets: the links lead to the files all the same, from the list and back.
  const odd = refs + 'specs/ログイン 画面 (旧) [1] #2.md'
  project.put(odd, spec('旧'))
  project.put(refs + 'specs/README.md', project.load(refs + 'specs/README.md') + '- [旧](<ログイン 画面 (旧) [1] #2.md>)\n')
  project.put(doc('S011_old'), page('S011_old'))
  project.apply(['register', '--screen', 'S011_old=' + odd.slice(refs.length)])
  const targets = path => [...project.load(path).matchAll(/\]\(([^()\s]+)\)/g)].map(([, to]) => posix.normalize(posix.join(posix.dirname(path), decodeURIComponent(to))))
  assert.ok(targets(files.index).includes(odd) && targets(odd).includes(doc('S011_old')), project.load(files.index))
  assert.ok(project.load(files.index).includes('[specs/ログイン 画面 (旧) \\[1\\] #2.md]('), 'a name is no Markdown of its own')
  assert.equal(project.check().ok, true)
  project.apply(['unregister', '--screen', 'S011_old'])
  project.remove(odd)
  // A list whose registry was taken away is taken up again, and the screens that it would lose are named.
  project.remove(files.registry)
  assert.match(project.node('screens.mjs', ['check', '--root', project.root]).stdout, /registry-missing/)
  project.screens(['refresh'], /台帳がない/)
  const [loses] = project.screens(['register', '--screen', S1 + '=specs/login-screen.md']).notes
  assert.match(loses.message, /S010_order は台帳にないので、表から外れる/)
  assert.equal(project.screens(args).notes, undefined)

  // Names that differ in case, another specification, links and a registry that someone else broke.
  project.apply(args)
  project.put(doc(win ? 'x' : 's001_login'), page('x'))
  project.screens(['register', '--screen', 's001_login=specs/login-screen.md'], /大文字と小文字だけが違う/)
  project.screens(['register', '--screen', S1 + '=specs/web/order.md'], /specs\/login-screen\.md に登録済み/)
  const outside = join(home, 'elsewhere')
  mkdirSync(outside)
  writeFileSync(join(outside, S2 + '.md'), page(S2))
  renameSync(project.at('specs/screens'), project.at('kept'))
  symlinkSync(outside, project.at('specs/screens'), folderLink)
  project.screens(['register', '--screen', S2 + '=specs/login-screen.md', '--link'], /リンクかジャンクション/)
  assert.deepEqual([readdirSync(outside), readFileSync(join(outside, S2 + '.md'), 'utf8')], [[S2 + '.md'], page(S2)])
  unlinkSync(project.at('specs/screens'))
  renameSync(project.at('kept'), project.at('specs/screens'))
  renameSync(project.at(refs + 'design'), project.at('kept'))
  symlinkSync(project.at('kept'), project.at(refs + 'design'), folderLink)
  project.screens(['register', '--screen', S2 + '=specs/login-screen.md'], /リンクかジャンクション|Unexpected link/)
  unlinkSync(project.at(refs + 'design'))
  renameSync(project.at('kept'), project.at(refs + 'design'))
  const good = project.load(files.registry)
  project.put(files.registry, good.replace('"version": 1', '"version": 2'))
  const broken = project.tree()
  for (const command of [['refresh'], ['unregister', '--screen', S1], ['register', '--screen', S2 + '=specs/login-screen.md']]) project.screens(command, /台帳の版は 2.*プラグインを更新する/)
  assert.deepEqual(project.tree(), broken)
  project.put(files.registry, good)
  // Another process at work: nothing is written, and the lock of someone else stays. It lies where Git ignores it.
  const lock = '.agent/.local/plugins/project-harness/screens.lock'
  assert.equal(project.git('check-ignore', '--no-index', '--', lock), lock)
  project.put(lock, '1\n')
  const locked = project.tree()
  const waiting = ['unregister', '--screen', S1]
  project.screens([...waiting, '--apply', '--expect', project.screens(waiting).plan], /ほかの更新が進行中（.*screens\.lock）。何も変えていない/)
  assert.deepEqual(project.tree(), locked)
  project.remove('.agent/.local')
  // Where the place of the lock leads out of the project, nothing is written, neither there nor here.
  const away = join(home, 'away')
  mkdirSync(away)
  symlinkSync(away, project.at('.agent/.local'), folderLink)
  project.screens([...waiting, '--apply', '--expect', project.screens(waiting).plan], /Unexpected link/)
  assert.deepEqual([readdirSync(away), project.load(files.registry)], [[], good])
  unlinkSync(project.at('.agent/.local'))
  // One that cannot be taken away does not undo what was done, and is named.
  const busy = project.node('screens.mjs', [...waiting, '--apply', '--expect', project.screens(waiting).plan, '--root', project.root], { preload, env: { KEEP: 'screens.lock' } })
  assert.deepEqual([busy.status, JSON.parse(busy.stdout).mode, /screens\.lock を消せなかった/.test(busy.stderr), project.exists(lock)], [0, 'apply', true, true], busy.stderr)
  assert.ok(!project.load(files.registry).includes(S1))
  project.remove('.agent/.local')
  // One that is held for a moment goes.
  const again = ['register', '--screen', S1 + '=specs/login-screen.md']
  const held = project.node('screens.mjs', [...again, '--apply', '--expect', project.screens(again).plan, '--root', project.root], { preload, env: { KEEP: 'screens.lock*3' } })
  assert.deepEqual([held.status, held.stderr, project.exists(lock)], [0, '', false])
  const marked = project.load(login)
  project.put(login, marked.replace('screens:end', 'screens:begin'))
  project.screens(['refresh'], /目印が壊れている.*login-screen\.md/)
  project.put(login, marked)
  // The root itself is named without a link.
  const alias = join(home, '別名')
  symlinkSync(project.root, alias, folderLink)
  assert.match(project.node('screens.mjs', ['refresh', '--root', alias]).stderr, /リンクか別名/)
  assert.equal(JSON.parse(project.node('screens.mjs', ['check', '--root', alias]).stdout).managed, true, 'reading through the real path is harmless')
  assert.match(project.node('screens.mjs', ['refresh', '--root', project.at('specs')]).stderr, /作業ツリーのルート/)
  // A program that the project holds does not start in the place of git.
  if (win) {
    writeFileSync(project.at('git.exe'), readFileSync(join(process.env.SystemRoot, 'System32/where.exe')))
    assert.equal(project.harness(['check', '--host', 'both']).screens.ok, true)
    project.screens(['refresh'])
    project.remove('git.exe')
  }
}

// --- The other two readers of the same judgement ---------------------------------------------------------------
function validatorRules() {
  const validator = join(plugin, 'references/scripts/validate/validate_harness.sh')
  const project = withScreens(create(home, '検証 案件'))
  const run = (target = project) => spawnSync(bash, ['--noprofile', '--norc', forward(validator), '--host', 'both', '.'], { ...target.options, cwd: target.root })
  const said = (status, ...patterns) => {
    const result = run()
    assert.equal(result.status, status, result.stdout + result.stderr)
    for (const pattern of patterns) assert.match(result.stdout, pattern)
  }
  said(0, /\[9\] 画面の管理\n+ {2}OK {2}画面の台帳なし/, /全項目合格/)
  project.apply(['register', ...both])
  said(0, /OK {2}画面 2 件/, /-- {2}S001_login: モック未照合（mocks\/S001_login\.html）/, /全項目合格/)
  // Keys and tokens in what is registered, by their form alone. Words of a form, examples and the inside of an image
  // that lies in the page are none, and a file that nobody registered is the user's own.
  const sample = 'ghp' + '_' + 'a1B2'.repeat(9)
  const [text, page2] = [doc(S1), mock(S2)].map(path => project.load(path))
  for (const [first, second] of [[sample, '-----BEGIN ' + 'RSA PRIVATE KEY-----'], ['"' + 'AKIA' + 'ABCDEFGH12345678' + '"', "'" + 'sk-' + 'a1B2c3D4'.repeat(3) + "'"]]) {
    project.put(doc(S1), text + first + '\n')
    project.put(mock(S2), page2 + '<p>' + second + '</p>\n')
    const { status, stdout } = run()
    assert.deepEqual([status, ...[doc(S1), mock(S2)].map(path => stdout.includes('秘匿値らしい記述: ' + path))], [1, true, true], stdout)
    assert.ok(![first, second].some(value => stdout.includes(value)))
  }
  const tokens = project.load('mocks/_tokens.html')
  project.put('mocks/_tokens.html', tokens + '<!-- ' + sample + ' -->\n')
  said(1, /秘匿値らしい記述: mocks\/_tokens\.html/)
  project.put('mocks/_tokens.html', tokens)
  // A name that a terminal does not show as it is.
  project.put(refs + 'specs/a\u009b\u200b\u202e\u{e0049}b.md', spec('x'))
  const { status, stdout } = run()
  assert.equal(status, 1)
  assert.match(stdout, /a\?{4}b\.md/)
  assert.doesNotMatch(stdout, /[\u0080-\u009f\u200b-\u200f\u2028-\u202e\u{e0000}-\u{e007f}]/u)
  project.remove(refs + 'specs/a\u009b\u200b\u202e\u{e0049}b.md')
  for (const path of [doc(S1), mock(S2)]) {
    project.put(path, (path === doc(S1) ? text : page2) + ['<label>password: 半角 8 文字</label> pwd=abcdef', 'data:image/png;base64,iVBOR' + 'AKIA' + 'ABCDEFGH12345678' + 'x',
      '-----BEGIN CERTIFICATE-----', 'Authorization: Bearer YOUR_API_KEY', ''].join('\n'))
  }
  project.put(mock('S009_other'), sample)
  said(0, /秘匿値パターンの混入なし/)
  project.remove(mock('S009_other'))
  project.put(doc(S1), text)
  project.put(mock(S2), page2)
  const list = project.load(files.index)
  for (const [path, reason] of [[files.registry, /NG {2}画面一覧はあるが台帳がない.* → 台帳を Git の履歴から/], [files.index, /NG {2}台帳はあるが画面一覧がない.* → refresh/], [doc(S1), /NG {2}S001_login: 画面設計書がない/]]) {
    const before = project.load(path)
    project.remove(path)
    said(1, reason)
    project.harness(['check', '--host', 'both'], /台帳|画面設計書がない/)
    project.put(path, before)
  }
  assert.equal(project.load(files.index), list)
  // Without a Node.js that can look, the registry was not checked, and that is no pass.
  const shim = join(home, 'no node')
  mkdirSync(shim, { recursive: true })
  writeFileSync(join(shim, 'node'), '#!/bin/sh\nexit 1\n', { mode: 0o755 })
  const blind = spawnSync(bash, ['--noprofile', '--norc', '-c', 'PATH="$1:$PATH" exec "$BASH" "$2" --host both .', 'x', forward(shim).replace(/^([A-Za-z]):/, (_, drive) => '/' + drive.toLowerCase()), forward(validator)], { ...project.options, cwd: project.root })
  assert.equal(blind.status, 1)
  assert.match(blind.stdout, /NG {2}画面の台帳を検査できない/)
  project.put(files.registry, '{')
  said(1, /NG {2}台帳を読めない（JSON/)
  // Before the first commit there is no baseline and no HEAD, and the documents are checked all the same.
  const early = withScreens(create(home, '初回 前', {}, { init: false }))
  rmSync(early.at('.git'), { recursive: true })
  early.git('init', '-q', '-b', 'main')
  early.put('.agent/project.md', '[索引](references/README.md)\n')
  early.put('CLAUDE.md', '@.agent/project.md\n')
  early.put('AGENTS.md', '[索引](.agent/project.md)\n')
  for (const name of ['', 'design/']) early.put(refs + name + 'README.md', '# 索引\n')
  const first = run(early)
  assert.match(first.stdout, /画面の台帳なし/)
  assert.doesNotMatch(first.stdout, /NG {2}(?!\.sync-state)/)
  assert.match(early.node('screens.mjs', ['register', ...both, '--root', early.root]).stderr, /同期状態がない/)
  assert.equal(early.check().managed, false)
}

// --- Copies with one defense taken out ----------------------------------------------------------------------------
async function weakened([at, of]) {
  const mine = (_, i) => i % of === at - 1
  const inspection = 'screens/inspect.mjs', registry = 'screens/registry.mjs', links = 'screens/links.mjs'
  const cases = [
    [registryRules, [registry, "check(other === undefined || !sameName(other, id),", 'check(other !== id,']],
    [registryRules, [registry, "check(written === countKeys(data), '同じキーが重複している')", '']],
    [registryRules, [registry, 'check(data.version === registryVersion,', 'check(data.version >= registryVersion,']],
    [registryRules, [registry, "part !== '..' && ", '']],
    [registryRules, [registry, '&& !reserved.test(value)', '']],
    [registryRules, [registry, "check(expected.includes(key), name + ' に知らないキー", "check(true, name + ' に知らないキー"]],
    [registryRules, [registry, 'screens.toSorted((a, b) => order(a.id, b.id))', 'screens']],
    [registryRules, [registry, "folder.toLowerCase() !== 'archive'", 'true']],
    [registryRules, [registry, 'data.screens.length <= maxScreens', 'true']],
    // Each value in a line of its own, as JSON is usually written.
    [branchRules, [registry, 'JSON.stringify(value)).join(', "JSON.stringify(value, null, 2)).join("]],
    [tools => branchRules(tools, true), [registry, 'record.valuesSha256 === undefined || record.valuesSha256 === digestOf(kind, record)', 'true']],
    [tools => branchRules(tools, true), [registry, 'record.valuesSha256 ?? digestOf(kind, record)', 'digestOf(kind, record)']],
    [tools => branchRules(tools, true), ['screens.mjs', "entry.capture && isWhole('capture', entry.capture) && ", 'entry.capture && ']],
    [inspectionRules, [inspection, "entry.capture ? mixed : ''", "''"]],
    [sectionRules, [links, 'begin.length !== 1 || end.length !== 1 || begin[0] > end[0]', 'begin.length !== end.length']],
    [sectionRules, [links, "const eol = text.includes('\\r\\n') ? '\\r\\n' : '\\n'\n  const section", "const eol = '\\n'\n  const section"]],
    [sectionRules, [links, 'if (text.includes(parentLink)) return text', '']],
    [sectionRules, [links, " && !rows[end + 1]?.text ? begin - 1 : begin", ' ? begin - 1 : begin']],
    [sectionRules, [links, "if (plainRows(section.body).join('\\n') === plainRows(body).join('\\n')) return text", '']],
    [inspectionRules, [links, "cells(line).map(cell => /^:?-+:?$/.test(cell) ? '---' : cell)", 'cells(line)']],
    [inspectionRules, [links, 'lines.map(plainRow).filter(Boolean)', 'lines']],
    [inspectionRules, [inspection, "if (asked) add('resource-lost', away)\n    else if", 'if']],
    [inspectionRules, [inspection, 'away.length > 0 && !here.length && same(paths.html, now.html, capture.htmlSha256)', 'away.length > 0 && !here.length']],
    [inspectionRules, [inspection, 'away.length > 0 && !here.length && same(paths.html, now.html, capture.htmlSha256)', 'away.length > 0 && same(paths.html, now.html, capture.htmlSha256)']],
    [inspectionRules, [links, ".replace(agreement, '')", '']],
    [inspectionRules, [links, "...(kind === 'links' ? foreignLines(text) : [])", '']],
    [inspectionRules, [links, "[mockLine(id), imageLine(id)].includes(line.replace(/^[*+] /, '- '))", 'true']],
    [sectionRules, [links, "rows.findLast(({ text }) => text.trimEnd().endsWith('|') && /^\\s*\\|.*\\]\\([^()\\s/]+\\/README\\.md\\)/.test(text))", "last(/^\\s*\\|.*\\]\\([^()\\s/]+\\/README\\.md\\).*\\|\\s*$/)"]],
    [limitRules, [inspection, 'stat: once(given.stat)', 'stat: given.stat']],
    [limitRules, [inspection, 'broken.length && targets(path, now.get(id)).some(({ name }) => broken.includes(name))', 'brokenLinks(files, path, [now.get(id)]).some(item => broken.includes(item))']],
    [limitRules, [inspection, '/^\\s*-\\s+([^]*)$/', '/^\\s*-\\s+(.*)$/']],
    [inspectionRules, [links, "body.replace(/\\n{3,}/g, '\\n\\n').trim()", 'body.trim()']],
    [inspectionRules, [inspection, 'textOf(now.spec) //', '//']],
    [limitRules, [inspection, "  unsafe('png')\n", '']],
    [limitRules, [inspection, "for (const kind of ['tokens', 'layout']) unsafe(kind)", '']],
    [limitRules, [inspection, "if (index.problem) place(finding('unsafe-path'", "if (index.problem) ((...args) => {})(finding('unsafe-path'"]],
    [limitRules, [inspection, 'png: 64 * MiB', 'png: Infinity']],
    [limitRules, [inspection, 'text: 8 * MiB', 'text: Infinity']],
    [inspectionRules, [inspection, 'ids.includes(id)).map(([path]) => path)', 'false).map(([path]) => path)']],
    [inspectionRules, [inspection, 'place(moved.length ? about(', 'place(false ? about(']],
    [inspectionRules, [inspection, "const { status = 'implemented', sources = [] }", 'const { status, sources = [] }']],
    [limitRules, [inspection, '(?<!\\s)\\s+#.*$', '\\s+#.*$']],
    [inspectionRules, [inspection, 'if (mark?.startsWith(fence) && !rest.trim()) fence = undefined', 'if (mark) fence = undefined']],
    [inspectionRules, ['project-files.mjs', '\\p{Cf}\\p{Zl}\\p{Zp}\\p{Default_Ignorable_Code_Point}', '\\p{Zl}\\p{Zp}\\u202a-\\u202e']],
    [inspectionRules, [inspection, "document('spec-changed', 'spec')", 'undefined']],
    [inspectionRules, [inspection, "document('screen-changed', 'screen')", 'undefined']],
    [inspectionRules, [inspection, "bodySha256(now[kind], kind) === mock[kind + 'BodySha256']", 'true']],
    [inspectionRules, [inspection, "bodySha256(now[kind], kind) === mock[kind + 'BodySha256']", 'false']],
    [inspectionRules, [inspection, 'only = () => sameButEndings(file.data, recorded)', 'only = () => false']],
    [inspectionRules, [inspection, 'if (data.includes(0) || !utf8.decode(data)) return false', '']],
    [inspectionRules, [inspection, 'if (data.includes(0) || !utf8.decode(data)) return false', 'if (!utf8.decode(data)) return false']],
    [inspectionRules, [inspection, 'resource: 16 * MiB', 'resource: Infinity']],
    [inspectionRules, [inspection, "'capture-html-changed': '再撮影候補'", "'capture-html-changed': '未照合'"]],
    [inspectionRules, [inspection, "if (form.size) place(finding('form-only', [...form].sort()))", '']],
    [inspectionRules, [inspection, "error instanceof Newer ? 'registry-newer' : 'registry-invalid'", "'registry-invalid'"]],
    [inspectionRules, [links, "if (kind === 'screens') body = body.replace(", 'if (false) body = body.replace(']],
    [inspectionRules, [links, "if (kind === 'screens') body = body.replace(", 'if (true) body = body.replace(']],
    [inspectionRules, [inspection, "changed(kind + '-changed', kind, recorded,", '(() => {})(kind, recorded,']],
    [inspectionRules, [inspection, "changed('html-edited', 'html', mock.htmlSha256)", 'undefined']],
    [inspectionRules, [inspection, "changed('capture-html-changed', 'html', capture.htmlSha256)", 'undefined']],
    [inspectionRules, [inspection, "else if (here.length + away.length) add('capture-resource-changed'", "else if (false) add('capture-resource-changed'"]],
    [inspectionRules, [inspection, 'now.png.sha256 !== capture.pngSha256', 'false']],
    [inspectionRules, [inspection, "if (now.png.missing) lost('capture-lost'", "if (false) lost('capture-lost'"]],
    [inspectionRules, [inspection, "if (now.html.missing) lost('mock-lost'", "if (false) lost('mock-lost'"]],
    [inspectionRules, [inspection, "add('mock-unverified', [paths.html], entry.mock ? mixed : '')", 'undefined']],
    [inspectionRules, [inspection, "add('capture-unverified', [paths.png], entry.capture ? mixed : '')", 'undefined']],
    [inspectionRules, [inspection, "if (!capture.resources) add('capture-inputs-unknown', [paths.png])", '']],
    [inspectionRules, [inspection, 'if (!section && !broken) return result(false)', 'if (!section) return result(false)\n    if (section) return result(false)']],
    [inspectionRules, [inspection, "if (path.startsWith('../') || !there(path.replace(/\\/$/, ''))) names.add(", 'if (false) names.add(']],
    [inspectionRules, [inspection, "status === 'implemented' && designOnly(files, sources, design)", 'false']],
    [inspectionRules, [inspection, "if (stateVersion(files) === '2.0')", 'if (false)']],
    [inspectionRules, [inspection, "if (!parent?.includes(parentLink))", 'if (false)']],
    [inspectionRules, ['project-files.mjs', "info.isFile() && info.nlink === 1, 'Expected", "info.isFile(), 'Expected"]],
    [inspectionRules, ['project-files.mjs', '!info.isSymbolicLink() && realpathSync.native(path) === path', 'true']]
  ]
  let count = 0
  for (const [i, [rules, ...edits]] of [...cases.entries()].filter(mine)) {
    count++
    const tools = changedPlugin(home, 'weak-' + i, edits)
    await assert.rejects(() => rules(tools), assert.AssertionError, 'went unnoticed: ' + edits[0][1])
  }
  // The commands, each on a project of its own.
  const steps = {
    'the plan is not compared': [['screens.mjs', "check(args.expect === made.plan, 'プレビュー", "check(true, 'プレビュー"], project => {
      const { plan } = project.screens(['register', ...both])
      project.put(login, spec('別の内容'))
      project.screens(['register', ...both, '--apply', '--expect', plan], /内容が変わった/)
    }],
    ...Object.fromEntries([['specification', 'spec, screen, now.tokens', 'screen, now.tokens', login], ['tokens', 'now.tokens.sha256 ?? null, ', '', 'mocks/_tokens.html'],
      ['layout', ', now.layout.sha256 ?? null', '', 'mocks/_layout.html']].map(([name, from, to, path]) => ['the inputs leave out the ' + name, [['screens/inspect.mjs', from, to], project => {
      project.apply(['register', ...both])
      const { inputs } = project.check(S1).screens[0]
      project.put(path, project.load(path) + '変更\n')
      project.screens(['record', '--screen', S1, '--mock', '--inputs', inputs], /着手前/)
    }]])),
    'registering again takes the records away': [['screens.mjs', 'if (!other) next.push({ id, spec, mock: null, capture: null })', 'if (other) next.splice(next.indexOf(other), 1)\n      next.push({ id, spec, mock: null, capture: null })'], project => {
      project.apply(['register', ...both])
      recordMock(project, S1)
      assert.deepEqual(project.screens(['register', ...both]).files, [])
    }],
    'an image that was there already is not recorded': [['screens.mjs', "['written', 'unchanged'].includes(taken.result)", "taken.result === 'written'"], project => {
      project.apply(['register', ...both])
      project.put(image(S1), png('1'))
      recordCapture(project, S1, captured(project, S1, { result: 'unchanged' }))
    }],
    'a new file of another writer is lost': [['project-files.mjs', "if (old === null) return writeFileSync(path, text, { flag: 'wx' })", 'if (old === null) return writeFileSync(path, text)'], project => {
      const { plan } = project.screens(['register', ...both])
      project.screens(['register', ...both, '--apply', '--expect', plan], /競合/, 1, { preload, env: { OTHER_WRITER: project.at(files.index) } })
    }],
    'links are written as the names are': [['screens/links.mjs', "const linkTo = (from, to) => target(posix.relative(posix.dirname(from), to))", 'const linkTo = (from, to) => posix.relative(posix.dirname(from), to)'], project => {
      project.put(refs + 'specs/a b.md', spec('空白'))
      project.put(refs + 'specs/README.md', project.load(refs + 'specs/README.md') + '- [空白](<a b.md>)\n')
      project.apply(['register', '--screen', S1 + '=specs/a b.md'])
      assert.match(project.load(files.index), /\]\(\.\.\/specs\/a%20b\.md\)/)
    }],
    'a screen that nobody registered passes a check': [['screens.mjs', "for (const id of wanted) check(known.includes(id)", 'for (const id of wanted) check(true'], project => {
      project.apply(['register', ...both])
      project.screens(['check', '--screen', 'S009_none'], /登録されていない/)
    }],
    'the line ends of a checkout are lost': [['screens.mjs', "before.text?.includes('\\r\\n') ? registry.replaceAll('\\n', '\\r\\n') : registry", 'registry'], project => {
      project.apply(['register', ...both.slice(0, 2)])
      project.put(files.registry, project.load(files.registry).replaceAll('\n', '\r\n'))
      project.apply(['register', ...both.slice(2)])
      assert.ok(!/[^\r]\n/.test(project.load(files.registry)))
    }],
    'the layout of a formatter counts as a change': [['screens.mjs', 'same ? before.text : before', 'before'], project => {
      project.apply(['register', ...both])
      project.put(files.registry, JSON.stringify(JSON.parse(project.load(files.registry)), null, 2))
      assert.deepEqual(project.screens(['refresh']).files, [])
    }],
    'ignored files are recorded in silence': [['screens.mjs', 'if (hidden?.length) {', 'if (false) {'], project => {
      project.put('.gitignore', project.load('.gitignore') + '/mocks/\n')
      assert.equal(project.screens(['register', ...both]).notes?.[0].code, 'ignored')
    }],
    'a lock that stays undoes the answer': [['project-files.mjs', 'if (!takeAway(path)) stuck(file)', 'if (!takeAway(path)) unlinkSync(path)'], project => {
      const { plan } = project.screens(['register', ...both])
      assert.equal(project.node('screens.mjs', ['register', ...both, '--apply', '--expect', plan, '--root', project.root], { preload, env: { KEEP: 'screens.lock' } }).status, 0)
    }],
    'a line of the user in the section is lost': [['screens.mjs', 'check(!section(path, () => foreignLines(old)).length,', 'check(true,'], project => {
      project.apply(['register', ...both, '--link'])
      project.put(doc(S1), project.load(doc(S1)).replace('<!-- project-harness:links:end', '会員番号は 8 桁\n<!-- project-harness:links:end'))
      project.screens(['refresh', '--link', '--screen', S1], /プラグインが書いた行以外/)
    }],
    'the inputs are not compared': [['screens.mjs', 'check(args.inputs === inputsOf(entry.id, now),', 'check(true,'], project => {
      project.apply(['register', ...both])
      project.screens(['record', '--screen', S1, '--mock', '--inputs', 'a'.repeat(64)], /着手前/)
    }],
    'the record follows any change': [['screens.mjs', "if (mock && isWhole('mock', mock) && [mock[name + 'Sha256'] === sha256(old), mock[name + 'BodySha256'] === said].includes(true))", 'if (mock)'], project => {
      project.apply(['register', ...both])
      recordMock(project, S1)
      project.put(doc(S1), page(S1, '変更'))
      project.apply(['refresh', '--link', '--screen', S1])
      assert.ok(project.codes(S1).includes('screen-changed'))
    }],
    'the record does not follow the section': [['screens.mjs', "follow('screen', 'links', old, body, [entry])", ''], project => {
      project.apply(['register', ...both])
      recordMock(project, S1)
      project.apply(['refresh', '--link', '--screen', S1])
      assert.deepEqual([project.codes(S1).includes('screen-changed'), project.check().notes], [false, []])
    }],
    'two processes write at once': [['screens.mjs', 'return files.exclusive(lock, apply, stuck)', 'return apply()'], project => {
      const { plan } = project.screens(['register', ...both])
      project.put('.agent/.local/plugins/project-harness/screens.lock', '1\n')
      project.screens(['register', ...both, '--apply', '--expect', plan], /進行中/)
    }],
    'the lock follows a link': [['project-files.mjs', "const path = inside(file)\n    mkdirSync(dirname(path), { recursive: true })\n    try { writeFileSync(path, process.pid", "const path = join(root, file)\n    mkdirSync(dirname(path), { recursive: true })\n    try { writeFileSync(path, process.pid"], project => {
      const { plan } = project.screens(['register', ...both])
      const away = join(home, 'away ' + Math.random().toString(36).slice(2))
      mkdirSync(away)
      project.remove('.agent/.local')
      symlinkSync(away, project.at('.agent/.local'), folderLink)
      assert.equal(project.node('screens.mjs', ['register', ...both, '--apply', '--expect', plan, '--root', project.root]).status, 1)
      assert.deepEqual(readdirSync(away), [])
    }],
    'the baseline of the product stops the screens': [['screens.mjs', 'if (made.changes.has(stateFile)) checkBaseline', 'checkBaseline'], project => {
      project.apply(['register', ...both])
      project.put(files.state, project.load(files.state).replace(/"last_synced_commit": "[^"]+"/, '"last_synced_commit": "' + '0'.repeat(40) + '"'))
      recordMock(project, S1)
    }],
    'another writer loses the change': [['project-files.mjs', 'assert(read(file) === old,', 'assert(true,'], project => {
      const { plan } = project.screens(['register', ...both])
      project.screens(['register', ...both, '--apply', '--expect', plan], /競合/, 1, { preload, env: { OTHER_WRITER: project.at(login) } })
    }],
    'an image that changed is recorded': [['screens.mjs', 'check(taken.pngSha256 === now.png.sha256,', 'check(true,'], project => {
      project.apply(['register', ...both])
      project.put(image(S1), png('1'))
      const entry = captured(project, S1)
      project.put(image(S1), png('2'))
      project.screens(['record', '--screen', S1, '--capture', '--task', task, '--entry', entry], /画像が変わっている/)
    }],
    'the names of a capture are not checked': [['screens.mjs', "try { checkResources(taken.resources, entry.id, 'resources') } catch", 'try {} catch'], project => {
      project.apply(['register', ...both])
      project.put(image(S1), png('1'))
      project.screens(['record', '--screen', S1, '--capture', '--task', task, '--entry', captured(project, S1, { resources: [{ path: 'mocks/a\nb', sha256: 'a'.repeat(64) }] })], /台帳に書けない/)
    }],
    'clearing takes both records': [['screens.mjs', "entry[args.mock ? 'mock' : 'capture'] = null", 'entry.mock = entry.capture = null'], project => {
      project.apply(['register', ...both])
      recordMock(project, S1)
      project.put(image(S1), png('1'))
      recordCapture(project, S1, captured(project, S1))
      project.apply(['record', '--screen', S1, '--capture', '--clear'])
      assert.ok(JSON.parse(project.load(files.registry)).screens[0].mock)
    }],
    'the present mock stands for the rendered one': [['screens.mjs', "!['current', 'changed'].includes(taken.inputs) || !digest(taken.mockSha256) || !Array.isArray(taken.resources)", 'false'], project => {
      project.apply(['register', ...both])
      project.put(image(S1), png('1'))
      recordCapture(project, S1, captured(project, S1, { inputs: 'unrecorded', mockSha256: null, resources: null }))
      assert.ok(project.codes(S1).includes('capture-unverified'))
    }],
    'a list without its registry loses screens in silence': [['screens.mjs', 'if (lost.length) notes.push', 'if (false) notes.push'], project => {
      project.apply(['register', ...both])
      project.remove(files.registry)
      assert.equal(project.screens(['register', both[0], both[1]]).notes?.[0].code, 'registry-missing')
    }],
    'the version is not raised': [['sync-state.mjs', "export const specVersion = '2.1'", "export const specVersion = '2.0'"], project => {
      project.apply(['register', ...both])
      assert.equal(project.state().harness_spec_version, '2.1')
    }]
  }
  for (const [name, [edit, scenario]] of Object.entries(steps).filter(mine)) {
    count++
    const right = withScreens(create(home, '正 ' + name))
    scenario(right)
    const wrong = withScreens(create(home, '誤 ' + name, {}, { tools: changedPlugin(home, name.replaceAll(' ', '-'), [edit]) }))
    assert.throws(() => scenario(wrong), assert.AssertionError, 'went unnoticed: ' + name)
  }
  return count + ' of ' + (cases.length + Object.keys(steps).length)
}
const apart = (at, of) => new Promise((resolve, reject) => {
  const child = spawn(process.execPath, [process.argv[1], bash ?? '', at + '/' + of], { stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true })
  let output = ''
  for (const stream of [child.stdout, child.stderr]) stream.setEncoding('utf8').on('data', part => { output += part })
  child.on('error', reject).on('close', (status, signal) => status === 0 ? resolve(output.trim().split(' of ').map(Number)) : reject(Error(output + (signal ? 'ended by ' + signal : ''))))
})

const started = performance.now()
const timed = async (name, run) => {
  const at = performance.now()
  const result = await run()
  console.log('PASS', name, Math.round((performance.now() - at) / 1000) + 's')
  return result
}
try {
  if (share) console.log(await weakened(share.split('/').map(Number)))
  else {
    await timed('registry: IDs, specifications, forms and one spelling', () => registryRules(plugin))
    await timed('sections: marks, line endings, byte order marks and the entry in the index', () => sectionRules(plugin))
    await timed('inspection: each change alone, several reasons, lists, links, unregistered files', () => inspectionRules(plugin))
    await timed('limits: other names, sizes, encodings and long lines', () => limitRules(plugin))
    await timed('the codes of a check and those of screen-spec.md', documentedCodes)
    await timed('commands: plan and apply, 2.0 to 2.1, records of mocks and captures, nothing twice', commandRules)
    await timed('acceptance 04: shared files, documents, mocks and images change after a version was saved', sharedRules)
    await timed('repairs: renamed, archived and lost files, a registry taken away, candidates', repairRules)
    await timed('branches: the same screen recorded on both sides is a conflict', () => branchRules())
    await timed('branches: the same where a formatter gives every value a line', () => branchRules(plugin, true))
    await timed('conflicts: changed inputs, other writers, a stop at each file, links, broken registries', conflictRules)
    if (bash) await timed('validate_harness.sh and harness.mjs say the same, also before the first commit', validatorRules)
    else console.log('SKIP validate_harness.sh: pass the path of bash')
    const counts = await timed('weakened copies are noticed', () => Promise.all([1, 2, 3, 4].map(at => apart(at, 4))))
    const count = counts.reduce((sum, [some]) => sum + some, 0)
    assert.ok(count > 0 && counts.every(([, all]) => all === count), 'not every copy was looked at: ' + JSON.stringify(counts))
    console.log('PASS screens of the harness:', count, 'weakened copies rejected in', Math.round((performance.now() - started) / 1000) + 's')
  }
} finally {
  rmSync(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
assert.ok(!existsSync(home))
