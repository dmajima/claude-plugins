// The registry of the screens, the sections kept in the documents, and what a check says about changed files.
// Projects are thrown away afterwards. Copies of the scripts with one defense removed have to fail the same checks.
// Run: node tests/harness/screens.mjs [path of bash]
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, linkSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { join, posix } from 'node:path'
import { pathToFileURL } from 'node:url'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { both, captured, changedPlugin, create, files, folderLink, forward, html, open, page, plugin, png, recordCapture, recordMock, refs,
  sha256, spec, task, win, withScreens } from './lib.mjs'

const bash = process.argv[2]
const home = sandbox('screens-')
const load = (tools, file) => import(pathToFileURL(join(tools, 'references/scripts', file)).href)
const S1 = 'S001_login', S2 = 'S002_reset'
const login = refs + 'specs/login-screen.md'
const doc = id => 'specs/screens/' + id + '.md', mock = id => 'mocks/' + id + '.html', image = id => 'specs/assets/' + id + '.png'

// Another program that writes at the very moment, and a write that fails. The preload acts inside the command.
const preload = join(home, 'interfere.cjs')
writeFileSync(preload, `'use strict'
const fs = require('node:fs')
const { FAIL_AT, OTHER_WRITER } = process.env
const { renameSync, writeFileSync } = fs
let writes = 0
fs.renameSync = (from, to) => {
  if (String(FAIL_AT) === String(++writes)) throw Object.assign(Error('simulated'), { code: 'EACCES' })
  return renameSync(from, to)
}
fs.writeFileSync = (path, data, options) => {
  if (!/\\.(draft|lock)$/.test(path) && String(FAIL_AT) === String(++writes)) throw Object.assign(Error('simulated'), { code: 'EACCES' })
  if (OTHER_WRITER && String(path).startsWith(OTHER_WRITER + '.')) writeFileSync(OTHER_WRITER, fs.readFileSync(OTHER_WRITER, 'utf8') + 'ほかの人の変更\\n')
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
  const mocked = { specSha256: hash, specBodySha256: hash, screenSha256: hash, screenBodySha256: hash, tokensSha256: null, layoutSha256: hash, htmlSha256: hash }
  const shot = { htmlSha256: hash, pngSha256: hash, resources: [{ path: 'mocks/css/a.css', sha256: hash }] }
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
  const without = (value, key) => Object.fromEntries(Object.entries(value).filter(([name]) => name !== key))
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
    [registry(entry('A', { capture: { ...shot, pngSha256: null } })), /capture.pngSha256/], [registry(entry('A', { capture: without(shot, 'resources') })), /キー resources/],
    ...['css/a.css', 'mocks/../secret', 'mocks//a', 'mocks/a\\b', 'mocks/C:a', 'mocks/A.html', '/mocks/a', 'mocks/'].map(path =>
      [registry(entry('A', { capture: { ...shot, resources: [{ path, sha256: hash }] } })), /resources のパス/]),
    ...['mocks/a\nb', 'mocks/a\u0085b', 'mocks/a\u2028b', 'mocks/a\0b', 'mocks/' + 'x'.repeat(1000)].map(path =>
      [registry(entry('A', { capture: { ...shot, resources: [{ path, sha256: hash }] } })), /resources のパス/]),
    [registry(entry('A', { capture: { ...shot, resources: Array.from({ length: 501 }, (_, i) => ({ path: 'mocks/' + i, sha256: hash })) } })), /多すぎる（500 件まで）/],
    [registry(entry('A', { capture: { ...shot, resources: [...shot.resources, ...shot.resources] } })), /重複/],
    [registry(entry('A', { capture: { ...shot, resources: [{ path: 'mocks/a', sha256: 'x' }] } })), /SHA-256/]
  ]) assert.throws(() => parseRegistry(typeof bad === 'string' ? bad : JSON.stringify(bad)), error => reason.test(error.message), JSON.stringify(bad))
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
    assert.equal(added.slice(text.length), (last ? '' : eol) + eol + [begin, 'a', 'b', end].join(eol) + eol)
    assert.equal(withSection(added, 'screens', ['a', 'b']), added)
    const more = added + '後' + eol
    const changed = withSection(more, 'screens', ['c'])
    assert.equal(changed, more.replace('a' + eol + 'b', 'c'))
    assert.deepEqual(findSection(changed, 'screens').body, ['c'])
    assert.equal(outside(changed, 'screens'), text + (last ? '' : eol) + eol + '後' + eol)
    // Taking the section away leaves the text that was there before it was added.
    assert.equal(withSection(changed, 'screens', null), text + (last ? '' : eol) + '後' + eol)
    assert.equal(withSection(text, 'screens', null), text)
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

async function inspectionRules(tools) {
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
    project.put(files.registry, JSON.stringify({ version: 1, screens }))
  }
  const cells = (id, htmlCell = `[${id}.html](../../../${mock(id)})`, pngCell = '未撮影') =>
    `| ${id} | [specs/login-screen.md](../specs/login-screen.md) | [${id}.md](../../../${doc(id)}) | ${htmlCell} | ${pngCell} |`
  const table = rows => '# 画面一覧\n\n' + list(['| 画面 ID | 機能仕様 | 画面設計書 | モック | 画像 |', '|---|---|---|---|---|', ...rows])
  const specTable = ids => ['## 画面', '', '画面ごとの表示・操作・状態は、画面設計書を正本とする。', '', '| 画面 ID | 画面設計書 |', '|---|---|',
    ...ids.map(id => `| ${id} | [${doc(id)}](../../../${doc(id)}) |`)]
  // What a document says, worked out here on its own: no kept section, no header of a specification, plain line ends.
  const said = (path, name) => sha256(project.load(path).replaceAll('\r\n', '\n').replace(name === 'screens' ? /^---\n[^]*?\n---\n/ : /^(?!)/, '')
    .replace(RegExp('<!-- project-harness:' + name + ':begin -->[^]*<!-- project-harness:' + name + ':end -->'), '').trim())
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

  // Every recorded value on its own, for the one screen that it concerns.
  project.put(image(S1), png('1'))
  project.put(files.index, table([cells(S1, undefined, `[${S1}.png](../../../${image(S1)})`), cells(S2)]))
  project.put(doc(S1), page(S1) + list([`- [HTML](../../${mock(S1)})`, `![画面イメージ](../assets/${S1}.png)`], 'links'))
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
  during(doc(S1), '---\ntitle: x\n---\n' + project.load(doc(S1)), () => assert.deepEqual(read(S1), ['要確認', 'screen-changed']))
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
  during(css, null, () => assert.deepEqual([read(S1), look().ok], [['再撮影候補', 'capture-resource-changed'], true]))
  // The candidates for a repair: the same content under another name, or the files that are not registered.
  during(doc(S1), null, () => {
    project.put(doc('S009_other'), 'x')
    assert.match(look().errors.find(item => item.code === 'screen-missing').next, /未登録のファイル: specs\/screens\/S009_other\.md/)
    project.remove(doc('S009_other'))
  })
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
  registry(screens => { screens[S1].mock = recorded(S1) })
  assert.deepEqual(read(S1), ['未照合', 'capture-unverified'])

  // The list of the screens and the table in the specification.
  registry(screens => { screens[S1].capture = shot(S1) })
  const good = project.load(files.index)
  const errors = () => look().errors.map(item => item.code)
  assert.deepEqual(errors(), [])
  for (const [change, expected, note] of [
    [text => text.replace(`[${S1}.png](../../../${image(S1)})`, '未撮影'), [], 'index-stale'],
    [text => text.replace(`[${S2}.html](../../../${mock(S2)})`, '未作成'), [], 'index-stale'],
    [text => text.replace(mock(S2), 'mocks/none.html'), ['link-broken']],
    [text => text.replace(mock(S2), mock(S1)), ['index-mismatch']],
    [text => text.replace(cells(S2) + '\n', ''), ['index-mismatch']],
    [text => text.replace(cells(S2), cells(S2) + '\n' + cells('S009_other').replaceAll(/\[[^\]]*\]\([^)]*\)/g, '未作成')), ['index-mismatch']],
    [text => text.replaceAll('../../../', '../../../../'), ['link-broken']],
    [() => '# 画面一覧\n', ['index-missing']], [text => text.replace('screens:end', 'screens:x'), ['section-broken']],
    [text => text + '\n[古い画面](../../../specs/screens/gone.md) [外](https://example.invalid/x)\n', [], 'link-dangling'],
    [text => text + '\n[フォルダ](../specs/)\n', []]
  ]) {
    during(files.index, change(good), () => {
      assert.deepEqual([errors(), look().notes.map(item => item.code)], [expected, note ? [note] : []], change + '')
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
  during(doc(S1), project.load(doc(S1)) + '[なし](none.md) [ある](../assets/) [外](https://example.invalid/)\n\n```md\n[例](example.md)\n```\n\n`[例](example.md)`\n', () =>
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
  const header = (status, sources) => spec('ログイン', '\n' + list(specTable([S1, S2]))).replace('sources: []', sources).replace('status: agreed', 'status: ' + status)
  for (const [status, sources, bad] of [
    ['implemented', 'sources:\n  - mocks/S001_login.html', true], ['implemented', 'sources: [mocks/S001_login.html, "specs/screens/*.md"]', true],
    ['implemented', "sources:\n  # 注記\n  - './mocks/*.html'   # 注記\n  - specs/screens/", true], ['"implemented"', 'sources: [mocks/**/*.html]', true],
    ['implemented', 'sources:\n  - mocks/S001_login.html\n  - src/login/**', false], ['implemented', 'sources: [mocks/**]', false],
    ['implemented', 'sources: [src/mocks/S001_login.html]', false], ['agreed', 'sources: [mocks/S001_login.html]', false],
    ['implemented', 'sources: [mocks/none.html]', false], ['implemented', 'sources: []', false]
  ]) during(login, header(status, sources), () => assert.deepEqual(errors(), bad ? ['sources-design-only'] : [], sources))

  // A target that is written in code points is named as it is written, and lines for a person hold no controls.
  const { describe } = await load(tools, 'screens/inspect.mjs')
  during(doc(S1), page(S1) + '[x](%1b%5b31m%20%E6%8C%87%E7%A4%BA.md)\n', () => {
    const { paths } = look().screens[0].findings.find(item => item.code === 'link-dangling')
    assert.deepEqual(paths, [doc(S1), 'specs/screens/%1b%5b31m%20%E6%8C%87%E7%A4%BA.md'])
  })
  assert.equal(describe({ screen: 'A', message: 'm', paths: ['a\u001b[31m\nb\u202ec'], next: 'n' }), 'A: m（a?[31m?b?c） → n')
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

  // Recording a mock takes the inputs that were read before the work.
  const { inputs } = project.check(S1).screens[0]
  const before = project.load(doc(S1))
  project.put(doc(S1), before + '変更\r\n')
  project.screens(['record', '--screen', S1, '--mock', '--inputs', inputs], /着手前に控えた入力/)
  project.put(doc(S1), before)
  for (const [args, reason] of [[['--mock'], /--inputs/], [['--mock', '--capture'], /どちらか/], [[], /どちらか/], [['--mock', '--inputs', inputs, '--reviewed'], /--capture で使う/],
    [['--capture'], /--task/], [['--capture', '--reviewed', '--task', task], /一緒に使えない/], [['--capture', '--inputs', inputs], /--mock で使う/]]) {
    project.screens(['record', '--screen', S1, ...args], reason, 2)
  }
  project.screens(['record', '--screen', S1, '--capture', '--reviewed'], /画像がない/)
  recordMock(project, S1)
  recordMock(project, S2)
  assert.deepEqual([project.codes(S1), project.codes(S2)], [[S1, S2].map(() => ['記録時から変更なし', 'capture-missing'])].flat())
  assert.deepEqual(recordMock(project, S1).files, [])

  // Adding the image and its link: the same document stays the recorded one, for this screen alone.
  project.put(doc(S2), project.load(doc(S2)).replace('項目', '変更した項目'))
  for (const id of [S1, S2]) {
    project.put(image(id), png(id))
    recordCapture(project, id, captured(project, id), '--link')
  }
  assert.ok(project.load(doc(S1)).includes('\r\n\r\n![画面イメージ](../assets/' + S1 + '.png)\r\n'))
  assert.deepEqual(project.codes(S1), ['記録時から変更なし'])
  assert.deepEqual(project.codes(S2), ['要確認', 'screen-changed'], 'the change that was not reflected stays visible')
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
  const { screens } = project.harness(['check', '--host', 'both'])
  assert.deepEqual(screens, project.check())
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
  // The saved version belongs to the other plugin until its skills move here.
  const local = ['project-harness', 'design-bridge'].map(name => join(repo, 'plugins', name, 'references/scripts/local-design.mjs')).find(existsSync)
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
    for (const { screens } of [project.check(), project.check(undefined, '--full'), project.harness(['check', '--host', 'both']).screens]) {
      assert.deepEqual(screens.map(item => [item.state, ...item.findings.map(found => found.code)]), expected)
    }
    const { drift, stale } = project.harness(['check', '--host', 'both'])
    assert.deepEqual([drift, stale], [0, false])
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
  const interrupted = (extra, reason) => project.screens([...args, '--apply', '--expect', plan], reason, 1, { preload, env: extra })
  const message = interrupted({ OTHER_WRITER: project.at(login) }, /ほかの更新と競合/)
  assert.match(message, /書いたファイル: specs\/screens\/S001_login\.md、specs\/screens\/S010_order\.md\n書いていないファイル: \.agent\/references\/specs\/login-screen\.md/)
  assert.ok(project.load(login).endsWith('ほかの人の変更\n') && !project.load(login).includes('project-harness:'))
  assert.ok(!Object.keys(project.tree()).some(path => path.endsWith('.draft')))
  assert.ok(!project.exists(files.registry))
  assert.equal(project.check().managed, false, 'documents alone do not make a screen registered')
  project.git('checkout', '--', '.agent')
  for (const path of [doc(S1), doc('S010_order')]) project.put(path, page(path.slice(14, -3)))
  project.put(login, spec('ログイン'))
  project.put(refs + 'specs/web/order.md', spec('注文'))
  project.put(refs + 'specs/README.md', '- [ログイン](login-screen.md)\n- [web](web/README.md)\n')
  assert.deepEqual(project.tree(), before)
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
    if (at === total) break
    project.git('checkout', '--', '.agent')
    project.git('clean', '-qfd', '--', '.agent')
    for (const [path, body] of [[doc(S1), page(S1)], [doc('S010_order'), page('S010_order')], [login, spec('ログイン')], [refs + 'specs/web/order.md', spec('注文')],
      [refs + 'specs/web/README.md', '- [注文](order.md)\n'], [refs + 'specs/README.md', '- [ログイン](login-screen.md)\n- [web](web/README.md)\n']]) project.put(path, body)
    assert.deepEqual(project.tree(), before)
  }
  // A specification of a package lies one level deeper.
  assert.ok(project.load(refs + 'specs/web/order.md').includes('](../../../../specs/screens/S010_order.md)'))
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
  // Another process at work: nothing is written, and the lock of someone else stays.
  project.put(files.registry + '.lock', '1\n')
  const locked = project.tree()
  const waiting = ['unregister', '--screen', S1]
  project.screens([...waiting, '--apply', '--expect', project.screens(waiting).plan], /ほかの更新が進行中（.*screens\.json\.lock）。何も変えていない/)
  assert.deepEqual(project.tree(), locked)
  project.remove(files.registry + '.lock')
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
  const list = project.load(files.index)
  for (const [path, reason] of [[files.registry, /NG {2}画面一覧はあるが台帳がない.* → 台帳を Git の履歴から/], [files.index, /NG {2}台帳はあるが画面一覧がない.* → refresh/], [doc(S1), /NG {2}S001_login: 画面設計書がない/]]) {
    const before = project.load(path)
    project.remove(path)
    said(1, reason)
    project.harness(['check', '--host', 'both'], /台帳|画面設計書がない/)
    project.put(path, before)
  }
  assert.equal(project.load(files.index), list)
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
async function weakened() {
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
    [sectionRules, [links, 'begin.length !== 1 || end.length !== 1 || begin[0] > end[0]', 'begin.length !== end.length']],
    [sectionRules, [links, "const eol = text.includes('\\r\\n') ? '\\r\\n' : '\\n'\n  const section", "const eol = '\\n'\n  const section"]],
    [sectionRules, [links, 'if (text.includes(parentLink)) return text', '']],
    [inspectionRules, [inspection, "document('spec-changed', 'spec')", 'undefined']],
    [inspectionRules, [inspection, "document('screen-changed', 'screen')", 'undefined']],
    [inspectionRules, [inspection, "bodySha256(now[kind], kind) === mock[kind + 'BodySha256']", 'true']],
    [inspectionRules, [inspection, "bodySha256(now[kind], kind) === mock[kind + 'BodySha256']", 'false']],
    [inspectionRules, [inspection, 'only = () => sameButEndings(file.data, recorded)', 'only = () => false']],
    [inspectionRules, [inspection, "if (form.size) place(finding('form-only', [...form].sort()))", '']],
    [inspectionRules, [inspection, "error instanceof Newer ? 'registry-newer' : 'registry-invalid'", "'registry-invalid'"]],
    [inspectionRules, [links, "(kind === 'screens' ? body.replace(/^---\\n[\\s\\S]*?\\n---(?:\\n|$)/, '') : body)", 'body']],
    [inspectionRules, [links, "(kind === 'screens' ? body.replace(", '(true ? body.replace(']],
    [inspectionRules, [inspection, "changed(kind + '-changed', kind, recorded,", '(() => {})(kind, recorded,']],
    [inspectionRules, [inspection, "changed('html-edited', 'html', mock.htmlSha256)", 'undefined']],
    [inspectionRules, [inspection, "changed('capture-html-changed', 'html', capture.htmlSha256)", 'undefined']],
    [inspectionRules, [inspection, "if (moved.length) add('capture-resource-changed', moved)", '']],
    [inspectionRules, [inspection, 'now.png.sha256 !== capture.pngSha256', 'false']],
    [inspectionRules, [inspection, "if (now.png.missing) lost('capture-lost'", "if (false) lost('capture-lost'"]],
    [inspectionRules, [inspection, "if (now.html.missing) lost('mock-lost'", "if (false) lost('mock-lost'"]],
    [inspectionRules, [inspection, "add('mock-unverified', [paths.html])", 'undefined']],
    [inspectionRules, [inspection, "add('capture-unverified', [paths.png])", 'undefined']],
    [inspectionRules, [inspection, "if (!capture.resources) add('capture-inputs-unknown', [paths.png])", '']],
    [inspectionRules, [inspection, 'if (!section && !broken) return result(false)', 'if (!section) return result(false)\n    if (section) return result(false)']],
    [inspectionRules, [inspection, "if (path.startsWith('../') || !there(path.replace(/\\/$/, ''))) paths.add(", 'if (false) paths.add(']],
    [inspectionRules, [inspection, "status === 'implemented' && designOnly(files, sources, design)", 'false']],
    [inspectionRules, [inspection, "if (stateVersion(files) === '2.0')", 'if (false)']],
    [inspectionRules, [inspection, "if (!parent?.includes(parentLink))", 'if (false)']],
    [inspectionRules, ['project-files.mjs', "info.isFile() && info.nlink === 1, 'Expected", "info.isFile(), 'Expected"]],
    [inspectionRules, ['project-files.mjs', '!info.isSymbolicLink() && realpathSync.native(path) === path', 'true']]
  ]
  for (const [i, [rules, ...edits]] of cases.entries()) {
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
    'the inputs are not compared': [['screens.mjs', 'check(args.inputs === inputsOf(entry.id, now),', 'check(true,'], project => {
      project.apply(['register', ...both])
      project.screens(['record', '--screen', S1, '--mock', '--inputs', 'a'.repeat(64)], /着手前/)
    }],
    'the record follows any change': [['screens.mjs', "if (mock && [mock[name + 'Sha256'] === sha256(old), mock[name + 'BodySha256'] === said].includes(true))", 'if (mock)'], project => {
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
    'two processes write at once': [['screens.mjs', 'return files.exclusive(lock, apply)', 'return apply()'], project => {
      const { plan } = project.screens(['register', ...both])
      project.put(files.registry + '.lock', '1\n')
      project.screens(['register', ...both, '--apply', '--expect', plan], /進行中/)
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
  for (const [name, [edit, scenario]] of Object.entries(steps)) {
    const right = withScreens(create(home, '正 ' + name))
    scenario(right)
    const wrong = withScreens(create(home, '誤 ' + name, {}, { tools: changedPlugin(home, name.replaceAll(' ', '-'), [edit]) }))
    assert.throws(() => scenario(wrong), assert.AssertionError, 'went unnoticed: ' + name)
  }
  return cases.length + Object.keys(steps).length
}

const started = performance.now()
const timed = async (name, run) => {
  const at = performance.now()
  const result = await run()
  console.log('PASS', name, Math.round((performance.now() - at) / 1000) + 's')
  return result
}
try {
  await timed('registry: IDs, specifications, forms and one spelling', () => registryRules(plugin))
  await timed('sections: marks, line endings, byte order marks and the entry in the index', () => sectionRules(plugin))
  await timed('inspection: each change alone, several reasons, lists, links, unregistered files', () => inspectionRules(plugin))
  await timed('the codes of a check and those of screen-spec.md', documentedCodes)
  await timed('commands: plan and apply, 2.0 to 2.1, records of mocks and captures, nothing twice', commandRules)
  await timed('acceptance 04: shared files, documents, mocks and images change after a version was saved', sharedRules)
  await timed('repairs: renamed, archived and lost files, a registry taken away, candidates', repairRules)
  await timed('conflicts: changed inputs, other writers, a stop at each file, links, broken registries', conflictRules)
  if (bash) await timed('validate_harness.sh and harness.mjs say the same, also before the first commit', validatorRules)
  else console.log('SKIP validate_harness.sh: pass the path of bash')
  const count = await timed('weakened copies are noticed', weakened)
  console.log('PASS screens of the harness:', count, 'weakened copies rejected in', Math.round((performance.now() - started) / 1000) + 's')
} finally {
  rmSync(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
assert.ok(!existsSync(home))
