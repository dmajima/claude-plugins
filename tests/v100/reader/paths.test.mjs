import assert from 'node:assert/strict'
import childProcess, { execFileSync } from 'node:child_process'
import fs, { chmodSync, mkdirSync, readdirSync, realpathSync, renameSync, rmSync, statSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { syncBuiltinESMExports } from 'node:module'
import { basename, dirname, isAbsolute, join, relative, sep } from 'node:path'
import test from 'node:test'
import { inside } from './paths.mjs'
import { connectStdio, loadPlugin } from './reader.mjs'
import { bundled, bundleServer, defer, link, links, manifest, mcp, place, skill, snapshot, temporary, temporaryPackage, windows } from './support.mjs'

const marker = '範囲外の標識-5d1c'
const codes = plugin => plugin.reports.map(item => [item.level, item.code, item.where])

// 範囲外に置く、読めば有効な内容。読まれれば結果に現れるので、気付ける。
function outside(t) {
  const root = temporary(t, 'v100-outside-')
  place(root, {
    'plugin.json': manifest({ name: 'outside', description: marker }),
    'mcp.json': mcp({ [marker]: { type: 'stdio', command: 'node' } }),
    'skills/linked/SKILL.md': skill('linked', { description: marker }),
    'work/note.txt': marker
  })
  const before = snapshot(root)
  return { root, at: path => join(root, path), untouched: () => assert.deepEqual(snapshot(root), before, '範囲外が変わった') }
}

const directoryLinks = ['dir', 'junction']
const usable = directoryLinks.find(type => !links[type])

// 動いている間に fs へ渡されたパスを記録し、実体が root の外にあるものを返す。
const watched = ['accessSync', 'appendFileSync', 'copyFileSync', 'createReadStream', 'createWriteStream', 'existsSync', 'lstatSync', 'mkdirSync', 'openSync', 'opendirSync', 'readFileSync', 'readdirSync', 'statSync', 'writeFileSync']
function escaping(root, action) {
  const originals = Object.fromEntries(watched.map(name => [name, fs[name]]))
  const used = []
  for (const name of watched) fs[name] = (path, ...rest) => { used.push([name, path]); return originals[name](path, ...rest) }
  syncBuiltinESMExports()
  let value
  try { value = action() } finally {
    Object.assign(fs, originals)
    syncBuiltinESMExports()
  }
  assert.ok(used.length, 'fs の呼出しを記録できていない')
  const escaped = used.filter(([name, path]) => {
    // lstat はリンク自身を見るだけなので、リンクの置き場で判断する
    const real = name === 'lstatSync' ? join(realpathSync.native(dirname(path)), basename(path)) : realpathSync.native(path)
    const inner = relative(root, real)
    return inner.startsWith('..') || isAbsolute(inner)
  })
  return { value, escaped }
}

// リンクを 1 つ置いたパッケージを読み、範囲外を読まず、書かないことを確かめる。
function loadLinked(t, files, path, target, type) {
  const beyond = outside(t)
  const root = temporaryPackage(t, files)
  if (path === 'plugin.json') unlinkSync(join(root, path))
  link(root, path, beyond.at(target), type)
  const { value, escaped } = escaping(root, () => loadPlugin(root))
  assert.deepEqual(escaped, [], '範囲外のパスを読んだ')
  assert.ok(!JSON.stringify(value).includes(marker), '範囲外の内容が結果に入った')
  beyond.untouched()
  return value
}
const both = { 'skills/inspect/SKILL.md': skill('inspect'), 'mcp.json': mcp({ server: bundled('normal') }) }
const { 'mcp.json': _, ...skillOnly } = both

for (const type of directoryLinks) {
  test(`V100-02(b) skills/ が範囲外への ${type} なら、Skill だけを無効にする`, { skip: links[type] }, t => {
    const plugin = loadLinked(t, { 'mcp.json': both['mcp.json'] }, 'skills', 'skills', type)
    assert.deepEqual([plugin.ok, plugin.skills, plugin.mcp.servers.length, codes(plugin)], [true, [], 1, [['error', 'skills-outside-root', 'skills']]])
  })

  test(`V100-02(b) Skill のディレクトリが範囲外への ${type} なら、その Skill だけを除く`, { skip: links[type] }, t => {
    const plugin = loadLinked(t, both, 'skills/linked', 'skills/linked', type)
    assert.deepEqual([plugin.skills.map(item => item.name), plugin.mcp.servers.length, codes(plugin)], [['inspect'], 1, [['error', 'skill-outside-root', 'skills/linked']]])
  })

  test(`V100-02(b) mcp.json が範囲外のディレクトリへの ${type} なら、MCP だけを無効にする`, { skip: links[type] }, t => {
    const plugin = loadLinked(t, skillOnly, 'mcp.json', 'work', type)
    assert.deepEqual([plugin.skills.length, plugin.mcp, codes(plugin)], [1, { enabled: false, servers: [] }, [['error', 'mcp-outside-root', 'mcp.json']]])
  })

  test(`V100-02(b) cwd と command の途中に範囲外への ${type} があれば、そのサーバーだけを除く`, { skip: links[type] }, t => {
    const servers = {
      good: bundled('normal'),
      cwd: { ...bundled('normal'), cwd: './escape' },
      'cwd-root': { ...bundled('normal'), cwd: '${PLUGIN_ROOT}/escape/new' },
      command: { type: 'stdio', command: './escape/note.txt' }
    }
    const plugin = loadLinked(t, { ...skillOnly, 'mcp.json': mcp(servers) }, 'escape', 'work', type)
    assert.deepEqual(plugin.mcp.servers.map(item => [item.name, item.code]), [['good', null], ['cwd', 'server-cwd-outside'], ['cwd-root', 'server-cwd-outside'], ['command', 'server-command-outside-root']])
    assert.equal(plugin.skills.length, 1)
  })

  test(`V100-02(b) 先の無い ${type} は、範囲外かもしれないので使わない`, { skip: links[type] }, t => {
    const root = temporaryPackage(t, { ...skillOnly, 'mcp.json': mcp({ server: { ...bundled('normal'), cwd: './missing' } }) })
    link(root, 'skills/dangling', join(root, 'nothing'), type)
    link(root, 'missing', join(root, 'nothing'), type)
    const plugin = loadPlugin(root)
    assert.deepEqual([plugin.skills.map(item => item.name), plugin.mcp.servers.map(item => item.code)], [['inspect'], ['server-cwd-outside']])
    assert.deepEqual(codes(plugin)[0], ['warning', 'skill-unresolved', 'skills/dangling'])
  })

  test(`V100-02(b) パッケージの中を指す ${type} はたどる`, { skip: links[type] }, async t => {
    const root = temporaryPackage(t, { 'shared/linked/SKILL.md': skill('linked'), 'shared/work/note.txt': '', 'mcp.json': mcp({ server: { ...bundled('normal'), cwd: './place' } }) })
    bundleServer(root)
    link(root, 'skills/linked', join(root, 'shared/linked'), type)
    link(root, 'place', join(root, 'shared/work'), type)
    const plugin = loadPlugin(root)
    assert.deepEqual([plugin.skills.map(item => [item.name, item.directory]), plugin.reports], [[['linked', join(root, 'shared', 'linked')]], []])
    const client = await connectStdio(plugin, 'server', { dataDirectory: join(temporary(t), 'data') })
    defer(t, () => client.close())
    const { result } = await client.callTool('received')
    assert.equal(result.structuredContent.directory, join(root, 'shared', 'work'))
  })

  test(`V100-02(b) ${type} を通して指定しても、ルートは実体のパスになる`, { skip: links[type] }, async t => {
    const root = temporaryPackage(t, { 'mcp.json': mcp({ server: bundled('normal') }) })
    bundleServer(root)
    const alias = join(temporary(t), 'alias')
    symlinkSync(root, alias, type)
    const plugin = loadPlugin(alias)
    assert.equal(plugin.root, root)
    const client = await connectStdio(plugin, 'server', { dataDirectory: join(temporary(t), 'data') })
    defer(t, () => client.close())
    const { directory, environment } = (await client.callTool('received')).result.structuredContent
    assert.deepEqual([directory, environment.PLUGIN_ROOT], [root, root])
  })
}

for (const [path, target, check] of [
  ['plugin.json', 'plugin.json', plugin => assert.deepEqual([plugin.ok, plugin.skills, codes(plugin)], [false, [], [['error', 'manifest-outside-root', 'plugin.json']]])],
  ['mcp.json', 'mcp.json', plugin => assert.deepEqual([plugin.skills.length, plugin.mcp.enabled, codes(plugin)], [1, false, [['error', 'mcp-outside-root', 'mcp.json']]])],
  ['skills/linked/SKILL.md', 'skills/linked/SKILL.md', plugin => assert.deepEqual([plugin.skills.map(item => item.name), codes(plugin)], [['inspect'], [['error', 'skill-outside-root', 'skills/linked/SKILL.md']]])],
  ['skills', 'plugin.json', plugin => assert.deepEqual([plugin.ok, plugin.skills, codes(plugin)], [true, [], [['error', 'skills-outside-root', 'skills']]])]
]) {
  test(`V100-02(b) ${path} が範囲外のファイルへのシンボリックリンク`, { skip: links.file }, t => {
    check(loadLinked(t, path === 'skills' ? {} : skillOnly, path, target, 'file'))
  })
}

test('V100-02(b) ファイルへのシンボリックリンクも、パッケージの中を指すならたどる', { skip: links.file }, t => {
  const root = temporaryPackage(t, { 'shared/SKILL.md': skill('linked') })
  link(root, 'skills/linked/SKILL.md', join(root, 'shared/SKILL.md'), 'file')
  assert.deepEqual(loadPlugin(root).skills.map(item => item.name), ['linked'])
})

test('V100-02(b) 範囲の判定は、区切りまで見る。ルートと同じ名前で始まる隣は範囲外', async t => {
  assert.deepEqual([inside(sep, sep + 'a'), inside(join(sep, 'a'), join(sep, 'a')), inside(join(sep, 'a'), join(sep, 'a', 'b')), inside(join(sep, 'a'), join(sep, 'ab')), inside(join(sep, 'a', 'b'), join(sep, 'a'))], [true, true, true, false, false])
  const base = temporary(t)
  const root = place(join(base, 'package'), { 'plugin.json': manifest(), 'mcp.json': mcp({ lexical: { ...bundled('normal'), cwd: './../package-other' }, ...(usable && { linked: { ...bundled('normal'), cwd: './neighbour' } }) }) })
  const neighbour = place(join(base, 'package-other'), { 'linked/SKILL.md': skill('linked', { description: marker }) })
  if (usable) {
    link(root, 'neighbour', neighbour, usable)
    link(root, 'skills/linked', join(neighbour, 'linked'), usable)
  }
  const { value, escaped } = escaping(root, () => loadPlugin(root))
  assert.deepEqual(escaped, [])
  assert.deepEqual([value.skills, value.mcp.servers.map(item => item.code)], [[], value.mcp.servers.map(() => 'server-cwd-outside')])
})

test('V100-02(b) 字面で外へ出る指定では、範囲外に触れずに断る', t => {
  const root = temporaryPackage(t, { 'mcp.json': mcp({ cwd: { ...bundled('normal'), cwd: './../..' }, root: { ...bundled('normal'), cwd: '${PLUGIN_ROOT}/a/../../x' }, command: { type: 'stdio', command: './../x' } }) })
  const { value, escaped } = escaping(root, () => loadPlugin(root))
  assert.deepEqual([escaped, value.mcp.servers.map(item => item.code)], [[], ['server-cwd-outside', 'server-cwd-outside', 'server-command-outside-root']])
})

test('V100-02(b) ファイルの下を指す cwd は、範囲外ではなく起動の失敗になる', async t => {
  const root = temporaryPackage(t, { 'mcp.json': mcp({ server: { ...bundled('normal'), cwd: './plugin.json/work' } }) })
  bundleServer(root)
  const plugin = loadPlugin(root)
  assert.deepEqual(plugin.reports, [])
  const client = await connectStdio(plugin, 'server', { dataDirectory: temporary(t) })
  assert.equal((await client.discover()).code, 'start-failed')
})

// Windows には、名前のあるファイルとしての FIFO と、chmod で読めなくする手段が無い。
const posix = { skip: windows ? 'POSIX だけにある種類と権限' : process.getuid() === 0 && 'root では、権限で読めなくできない' }

test('V100-02(b) 通常のファイルでないもの（FIFO）を開かない', posix, t => {
  const make = (files, path) => { const root = temporaryPackage(t, files); rmSync(join(root, path), { force: true }); execFileSync('mkfifo', [join(root, path)]); return loadPlugin(root) }
  assert.deepEqual(codes(make({}, 'plugin.json')), [['error', 'manifest-not-file', 'plugin.json']])
  assert.deepEqual(codes(make({ 'skills/pipe/note.txt': '' }, 'skills/pipe/SKILL.md')), [['warning', 'skill-not-file', 'skills/pipe/SKILL.md']])
  assert.deepEqual(codes(make({}, 'mcp.json')), [['error', 'mcp-invalid-location', 'mcp.json']])
  assert.deepEqual(codes(make({ 'skills/README.md': '' }, 'skills/pipe')), [], 'Skill のディレクトリでないものは、通常のファイルと同じに見過ごす')
})

test('V100-02(b) 権限が無くて確かめられないものは、使わずに報告する', posix, t => {
  const deny = (root, path) => { chmodSync(join(root, path), 0); defer(t, () => chmodSync(join(root, path), 0o755)) }
  const servers = { cwd: { ...bundled('normal'), cwd: './locked/work' }, command: { type: 'stdio', command: './locked/server' } }
  const root = temporaryPackage(t, { ...skillOnly, 'skills/secret/SKILL.md': skill('secret'), 'locked/work/note.txt': '', 'mcp.json': mcp(servers) })
  deny(root, 'locked')
  deny(root, 'skills/secret/SKILL.md')
  const plugin = loadPlugin(root)
  assert.deepEqual([plugin.skills.map(item => item.name), plugin.mcp.servers.map(item => item.code)], [['inspect'], ['server-cwd-outside', 'server-command-outside-root']])
  assert.deepEqual(codes(plugin)[0], ['error', 'skill-frontmatter-invalid', 'skills/secret/SKILL.md'])
  const closed = temporaryPackage(t, both)
  deny(closed, 'skills')
  const { skills, mcp: servers2, ...rest } = loadPlugin(closed)
  assert.deepEqual([skills, servers2.servers.length, codes(rest)], [[], 1, [['error', 'skills-invalid-location', 'skills']]])
})

// 子プロセスを起こした回数を数える。断った接続で、サーバーが起きていないことを見る。
async function launches(action) {
  const { spawn } = childProcess
  let count = 0
  childProcess.spawn = (...values) => { count++; return spawn(...values) }
  syncBuiltinESMExports()
  try { await action() } finally {
    childProcess.spawn = spawn
    syncBuiltinESMExports()
  }
  return count
}

test('V100-02(b) データ領域からの脱出を、読込か接続の前に断る', async t => {
  await t.test('字面で外へ出る ${PLUGIN_DATA}/../x は、読込のときに除く', t => {
    const plugin = loadPlugin(temporaryPackage(t, { 'mcp.json': mcp({ up: { ...bundled('normal'), cwd: '${PLUGIN_DATA}/../x' }, deep: { ...bundled('normal'), cwd: '${PLUGIN_DATA}/a/../../x' }, inside: { ...bundled('normal'), cwd: '${PLUGIN_DATA}/a/../x' } }) }))
    assert.deepEqual(plugin.mcp.servers.map(item => item.code), ['server-cwd-outside', 'server-cwd-outside', null])
  })
  await t.test('データ領域の中のリンクで外へ出る cwd は、起動せずに断る', { skip: usable ? false : links.dir }, async t => {
    const beyond = outside(t)
    const root = temporaryPackage(t, { 'mcp.json': mcp({ server: { ...bundled('normal'), cwd: '${PLUGIN_DATA}/escape' } }) })
    bundleServer(root)
    const plugin = loadPlugin(root)
    assert.equal(plugin.mcp.servers[0].ok, true)
    const dataDirectory = join(temporary(t), 'data')
    link(dataDirectory, 'escape', beyond.at('work'), usable)
    const count = await launches(() => assert.rejects(connectStdio(plugin, 'server', { dataDirectory }), { name: 'ConnectionRefused', code: 'server-cwd-outside' }))
    assert.equal(count, 0)
    beyond.untouched()
  })
  await t.test('読み込んだ後でリンクが差し替わっても、起動せずに断る', { skip: usable ? false : links.dir }, async t => {
    const beyond = outside(t)
    const root = temporaryPackage(t, { 'work/note.txt': '', 'mcp.json': mcp({ cwd: { ...bundled('normal'), cwd: './work' }, command: { type: 'stdio', command: './work/server' } }) })
    bundleServer(root)
    const plugin = loadPlugin(root)
    assert.deepEqual(plugin.mcp.servers.map(item => item.ok), [true, true])
    renameSync(join(root, 'work'), join(root, 'before'))
    link(root, 'work', beyond.at('work'), usable)
    const dataDirectory = join(temporary(t), 'data')
    const count = await launches(async () => {
      await assert.rejects(connectStdio(plugin, 'cwd', { dataDirectory }), { code: 'server-cwd-outside' })
      await assert.rejects(connectStdio(plugin, 'command', { dataDirectory }), { code: 'server-command-outside-root' })
    })
    assert.equal(count, 0)
    beyond.untouched()
  })
  await t.test('パッケージの中・相対・ファイルを指すデータ領域を断る', async t => {
    const root = temporaryPackage(t, { 'mcp.json': mcp({ server: bundled('normal') }) })
    const plugin = loadPlugin(root)
    const before = snapshot(root)
    const directories = [join(root, 'data'), root, 'data', undefined, join(place(temporary(t), { 'note.txt': '' }), 'note.txt')]
    if (usable) {
      const place = temporary(t)
      symlinkSync(root, join(place, 'alias'), usable)
      symlinkSync(join(place, 'nothing'), join(place, 'dangling'), usable)
      directories.push(join(place, 'alias', 'data'), join(place, 'dangling', 'data'))
    }
    if (windows) directories.push(Array.from('ZYXWVUTSRQPONM', letter => letter + ':\\').find(drive => !fs.existsSync(drive)) + 'data')
    for (const dataDirectory of directories) await assert.rejects(connectStdio(plugin, 'server', { dataDirectory }), { code: 'data-directory-invalid' })
    assert.deepEqual(snapshot(root), before)
  })
})

// 変数の形・引用符・記号を含む名前。シェルを通さず、置き換えた後の文字列も読み直さないので、そのまま届く。
const awkward = `配布 物 & 100% ^caret 'one' \${PLUGIN_DATA} $HOME;`

test('V100-02(b) 空白・日本語・記号を含むパスでも、読み込んで動かせる', async t => {
  const base = temporary(t)
  const root = join(base, awkward)
  mkdirSync(root)
  place(root, {
    'plugin.json': manifest(), ...both,
    'mcp.json': mcp({ server: { ...bundled('normal', '${PLUGIN_ROOT}/設定 1.json', '${PLUGIN_DATA}'), cwd: '${PLUGIN_DATA}/作業 場', env: { SETTINGS: '${PLUGIN_ROOT}/設定 1.json' } } })
  })
  bundleServer(root)
  const data = join(base, 'データ 領域 & 1')
  mkdirSync(join(data, '作業 場'), { recursive: true })
  const plugin = loadPlugin(root)
  assert.deepEqual([plugin.ok, plugin.root, plugin.skills.map(item => item.name), plugin.reports], [true, root, ['inspect'], []])
  const client = await connectStdio(plugin, 'server', { dataDirectory: data })
  defer(t, () => client.close())
  const { args, directory, environment } = (await client.callTool('received')).result.structuredContent
  assert.deepEqual(args, [`${root}/設定 1.json`, data])
  assert.equal(directory, join(data, '作業 場'))
  assert.deepEqual([environment.PLUGIN_ROOT, environment.PLUGIN_DATA, environment.SETTINGS], [root, data, `${root}/設定 1.json`])
})

// 書込みを禁じる。Windows では、ディレクトリの読取専用の属性に効き目が無いので、アクセス権で禁じる。
function lock(t, root) {
  if (windows) {
    const icacls = join(process.env.SystemRoot, 'System32', 'icacls.exe')
    const everyone = '*S-1-1-0'
    execFileSync(icacls, [root, '/deny', `${everyone}:(OI)(CI)(WD,AD,WEA,WA,DE,DC)`], { windowsHide: true, stdio: 'ignore' })
    defer(t, () => execFileSync(icacls, [root, '/remove:d', everyone], { windowsHide: true, stdio: 'ignore' }))
    return
  }
  const visit = (path, writable) => {
    const directory = statSync(path).isDirectory()
    if (directory && writable) chmodSync(path, 0o755)
    if (directory) for (const name of readdirSync(path)) visit(join(path, name), writable)
    chmodSync(path, directory ? (writable ? 0o755 : 0o555) : (writable ? 0o644 : 0o444))
  }
  visit(root, false)
  defer(t, () => visit(root, true))
}

const canWrite = path => { try { writeFileSync(path, ''); return true } catch { return false } }

test('V100-02(b) 読み取り専用にしたパッケージでも、読み込んで動かせる', { skip: !windows && process.getuid() === 0 && 'root では、読み取り専用にしても書ける' }, async t => {
  const root = temporaryPackage(t, { ...both, 'mcp.json': mcp({ server: { ...bundled('normal'), cwd: '${PLUGIN_ROOT}' } }) })
  bundleServer(root)
  lock(t, root)
  // 管理者の Git Bash から起こすと、アクセス権の禁止を越えて書く権限が、子のプロセスにも渡る（CI の Windows）。root と同じで、確かめられない。
  // 管理者でないのに書けたのなら、禁止をかけ損ねている。
  if (windows && canWrite(join(root, 'probe.txt'))) {
    const ask = (name, ...args) => execFileSync(join(process.env.SystemRoot, 'System32', name), args, { windowsHide: true, encoding: 'latin1' })
    assert.match(ask('whoami.exe', '/groups'), /S-1-16-(?:12288|16384)\b/, '管理者でないのに書けた')
    assert.match(ask('icacls.exe', root), /\(DENY\)/, '禁止をかけ損ねた')
    return t.skip('管理者の権限で、禁止を越えて書ける環境')
  }
  for (const path of ['new.txt', 'skills/new.txt', 'plugin.json']) assert.throws(() => writeFileSync(join(root, path), ''), { code: /^(?:EACCES|EPERM)$/ }, `書込みを禁じられていない: ${path}`)
  const before = snapshot(root)
  const plugin = loadPlugin(root)
  assert.deepEqual([plugin.ok, plugin.skills.length, plugin.reports], [true, 1, []])
  const client = await connectStdio(plugin, 'server', { dataDirectory: join(temporary(t), 'data') })
  const reply = await client.callTool('echo', { text: '応答' })
  const closed = await client.close()
  assert.deepEqual([reply.kind, reply.result.content[0].text, closed.forced, closed.violations], ['success', '応答', false, []])
  assert.deepEqual(snapshot(root), before)
})
