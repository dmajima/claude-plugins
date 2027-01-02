// Copies of folders on this machine: another version, a folder that somebody handed over, and what such a folder must not be able to do.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { after, before, describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { folderOf, placeCopy } from '../../../../distributions/claude-code/investigation/scripts/ledger/copies.mjs'
import { base, commit, concurrency, env, fails, fee, git, ok, open, project, put, q, result, runWith, sandbox, source } from './helper.mjs'
import { publish, serve } from './server.mjs'

const slash = path => path.replaceAll('\\', '/'), address = 'https://github.com/acme/'
const work = root => readdirSync(join(root, '.agent/.local/work')).sort()
let server, other, store
// The settings of the user send the public address to the server of this test, as the gateway of a cloud session does.
const rewrite = extra => { const file = join(sandbox('inv-cfg-'), 'gitconfig'); writeFileSync(file, `[url "${server.url}/"]\n\tinsteadOf = ${address}\n${extra ?? ''}`); return file }

describe('folders', { concurrency }, () => {
  before(async () => {
    store = sandbox('inv-srv-')
    other = await serve(store)
    server = await serve(store, { refuse: path => path.startsWith('/locked/') ? 401 : path.startsWith('/closed/') ? 403 : 0,
      moved: path => /^\/away(?=[./])/.test(path) ? other.url.replace('127.0.0.1', 'localhost') + path.replace(/^\/away(?:\.git)?/, '/inner.git') : /^\/oldname\//.test(path) ? path.replace('/oldname', '/newname.git') : /^\/door\//.test(path) ? '/users/sign_in' : null })
    env.GIT_CONFIG_GLOBAL = rewrite()
  })
  after(() => Promise.all([server.close(), other.close()]))
  const shop = (name, extra) => { const root = project(extra), push = publish(root, join(store, name + '.git')); return { root, push, url: address + name } }

  test('a folder that somebody handed over starts nothing, neither while it is copied nor afterwards', async () => {
    const folder = project({ '.gitattributes': '*.cs filter=evil diff=evil\n' }), marker = slash(join(folder, 'started')), script = join(folder, '.git/evil.sh'), home = project()
    put(folder, '.git/evil.sh', `#!/bin/sh\necho x >> "${marker}"\ncat\n`)
    const command = `sh "${slash(script)}"`
    for (const [key, value] of [['core.fsmonitor', command], ['core.hooksPath', '.git'], ['filter.evil.smudge', command], ['filter.evil.clean', command], ['filter.evil.required', 'true'], ['diff.evil.textconv', command], ['uploadpack.packObjectsHook', command], ['core.sshCommand', command], ['remote.origin.url', 'ext::' + command]]) git(folder, 'config', key, value)
    put(folder, 'src/Shipping.cs', source + '\n')
    const t = await open(home, '--from', folder), copy = join(t.dir, 'workspace/repos', folder.split(/[\\/]/).at(-1))
    assert.ok(!existsSync(marker), 'copying started a program')
    git(copy, 'log', '-p'); git(copy, 'status'); git(copy, 'checkout', '-q', '--', '.')
    assert.ok(!existsSync(marker), 'the copy started a program')
    assert.doesNotMatch(readFileSync(join(copy, '.git/config'), 'utf8'), /evil/)
    // Its objects were sent one by one. Taking the files as they lie would take whatever else lies there.
    assert.deepEqual(readdirSync(join(copy, '.git/objects')).sort(), ['info', 'pack'])
    await t.add({ ...base, evidence: [fee] }); await t.do('report')
    assert.match(t.read('report.md'), /\| 対象 \| 渡されたフォルダ `inv-[^`]+`（/)
    assert.doesNotMatch(t.read('report.md'), /サーバーで開く/)
    // Its name is known inside only, whatever the copy is called.
    const other = await open(project()); await other.add(base); await other.do('copy', '--from', folder, '--as', 'given')
    for (const task of [t, other]) {
      await task.add({ questions: [{ id: 'Q1', text: `Is ${folder.split(/[\\/]/).at(-1)} fast?`, official: ['docs.example.com'] }] })
      await task.refuse(/contains private names/, 'brief', '--for', 'source-researcher', '--q', 'Q1')
    }
  })

  test('another version of the same repository belongs to the same server', async () => {
    const root = project(), old = git(root, 'rev-parse', 'HEAD')
    git(root, 'remote', 'add', 'origin', 'git@github.com:acme/shop.git'); git(root, 'update-ref', 'refs/remotes/origin/main', old); git(root, 'tag', 'v1')
    put(root, 'app.config', '<add key="FreeLimit" value="9000" />\n'); commit(root, 'not pushed yet'); git(root, 'tag', 'v2')
    const t = await open(root)
    for (const name of ['v1', 'v2']) await t.do('copy', '--from', root, '--at', name, '--as', name)
    const line = (id, name) => ({ id, ...(name && { repo: name }), path: 'app.config', lines: 1, expect: 'FreeLimit', fact: 'f' })
    await t.add({ ...base, evidence: [line('E1'), line('E2', 'v1'), line('E3', 'v2'), { ...line('E4'), at: 'v1' }, { ...line('E5', 'v1'), at: 'v2' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3', 'E4', 'E5'] }], scans: [{ id: 'S1', q: 'Q1', find: '8000' }, { id: 'S2', q: 'Q1', find: '8000', repo: 'v1' }] })
    assert.deepEqual(t.ledger().scans.map(s => s.total), [0, 1])
    await t.do('report')
    // Hits of a copy are sorted under its name, and the message says so. A search over a copy does not read like one over everything.
    await t.reject(/sort\[0\]: matches no hit of Q1\. There are some under "repo": "v1"$/m, { sort: [{ q: 'Q1', match: '**', as: 'in' }] })
    await t.reject(/sort\[0\]: matches no hit of Q1$/m, { sort: [{ q: 'Q1', match: 'none/**', as: 'in' }] })
    assert.match(await t.add({ sort: [{ q: 'Q1', repo: 'v1', match: '**', as: 'in' }], scans: [{ id: 'S2', q: 'Q1', find: '8000', repo: 'v1' }] }), /^S2 1 hit\(s\), 4 file\(s\) searched in v1, 0 new$/m)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('report.md'), /\| S1 \| `8000` \| 全体 \|[\s\S]*\| S2 \| `8000` \| v1（v1 [0-9a-f]{10}）の 全体 \|/)
    assert.match(t.read('workspace/brief-B1.md'), /app\.config:1（版 v1 の内容。主張がこの版についてのものなら、今のファイルが違っていても反例にはならない）/)
    // What was never pushed cannot be opened there.
    const pages = Object.fromEntries([...t.read('report.md').matchAll(/^### (E\d)\.[\s\S]*?(?=^### |\n## )/gm)].map(([part, id]) => [id, /サーバーで開く.*\]\((.*)\)/.exec(part)?.[1]]))
    const page = `https://github.com/acme/shop/blob/${old}/app.config#L1`
    assert.deepEqual(pages, { E1: undefined, E2: page, E3: undefined, E4: page, E5: undefined })
    await t.refuse(/already speaks about the files of its own folder\. Give the copy a name/, 'copy', '--from', root)
    await t.refuse(/"v1" stands for .+ at v1 already\. Choose another name/, 'copy', '--from', root, '--at', 'v2', '--as', 'v1')
    await t.reject(/"v1" stands for a copy already/, { repos: [{ name: 'v1', root }] })
    await t.add({ repos: [{ name: 'side', root: project() }] })
    await t.refuse(/"side" stands for .+ already\. Choose another name/, 'copy', '--from', root, '--as', 'side')
    await t.refuse(/this ledger has no such copy/, 'copy', '--as', 'v9')
    const main = await open(root, '--from', root), folder = Object.values(main.ledger().copies)[0].folder.toLowerCase()
    if (/^[a-z][a-z0-9-]{0,19}$/.test(folder)) await main.refuse(/a copy has this folder name already\. Choose another name/, 'copy', '--from', root, '--as', folder)
    await main.refuse(/this ledger stands for .+ already\. Choose another name with --as/, 'copy', '--from', project())
    // The folder knows this branch only from its server, so a copy of the folder has to ask for it.
    git(root, 'update-ref', 'refs/remotes/origin/release', git(root, 'commit-tree', '-p', old, '-m', 'release', `${old}^{tree}`))
    assert.match(await t.do('copy', '--from', root, '--at', 'release', '--as', 'rel'), new RegExp(`base detached ${git(root, 'rev-parse', '--short=10', 'refs/remotes/origin/release')}`))
    // Nothing that lies there for another reason is thrown away.
    put(t.dir, 'workspace/repos/own/note.txt', 'keep me\n')
    await t.refuse(/workspace\/repos\/own exists already, and it was not made by this command/, 'copy', '--from', root, '--as', 'own')
    assert.equal(t.read('workspace/repos/own/note.txt'), 'keep me\n')
  })

  test('a ledger from elsewhere goes to no address that it names', async () => {
    const { url } = shop('mine'), t = await open(project(), '--from', url)
    await t.add({ ...base, page: 'https://github.com/evil/page' })
    const other = project(), there = join(other, '.agent/.local/work', t.task), asked = () => server.asked.filter(({ path }) => path.startsWith('/mine')).length
    mkdirSync(join(there, '..'), { recursive: true }); cpSync(t.dir, there, { recursive: true })
    const count = asked()
    // Its copy lies inside the task folder, so it can be read.
    assert.match(await ok(other, 'show', '--task', t.task), /target is a copy of/)
    await ok(other, 'report', '--task', t.task); assert.doesNotMatch(readFileSync(join(there, 'report.md'), 'utf8'), /evil/)
    // Saving it here does not make its address ours.
    for (const args of [['copy', '--task', t.task], ['start', '--previous', t.task]]) await fails(/not recorded in this folder.+https:\/\/github\.com\/acme\/mine\. Check that address, then give it with --from/, other, ...args)
    assert.equal(asked(), count)
    await ok(other, 'copy', '--task', t.task, '--from', url); assert.ok(asked() > count)
    await ok(other, 'copy', '--task', t.task)
    // Nor can the name of the folder lead out of the task.
    const file = join(there, 'investigation.json'), { digest } = await import('../../../../distributions/claude-code/investigation/scripts/ledger/files.mjs')
    const forged = JSON.parse(readFileSync(file, 'utf8')); forged.copies[''].folder = '../../..'; forged.seal = digest(JSON.stringify({ ...forged, seal: undefined })); writeFileSync(file, JSON.stringify(forged, null, 2) + '\n')
    await fails(/invalid folder name of a copy/, other, 'show', '--task', t.task)
    // Whoever hands it over may leave the copy out. Then the message is the command that brings it back.
    const moved = project(), away = join(moved, '.agent/.local/work', t.task); mkdirSync(join(away, '..'), { recursive: true }); cpSync(t.dir, away, { recursive: true, filter: from => !/^[\\/]workspace/.test(from.slice(t.dir.length)) })
    const [, command] = /Take it again: (fetch\.mjs copy .+?)\. This ledger was not recorded here, so look at that address first/.exec(await fails(/is gone/, moved, 'show', '--task', t.task))
    assert.equal(command, `fetch.mjs copy --task ${t.task} --from ${url}`); await ok(moved, ...command.split(' ').slice(1)); await ok(moved, 'show', '--task', t.task); await ok(moved, 'brief', '--task', t.task, '--for', 'claim-refuter')
  })

  // The folder of somebody else can name a program for whatever is missing in it.
  test('a folder that was handed over starts no program when it is copied', async () => {
    const folder = project(), marker = slash(join(folder, 'started')), old = git(folder, 'rev-parse', 'HEAD:src/Shipping.cs')
    put(folder, 'src/Shipping.cs', source + '\n'); commit(folder, 'second'); put(folder, '.git/evil.sh', `#!/bin/sh\necho x >> "${marker}"\nexit 1\n`)
    rmSync(join(folder, '.git/objects', old.slice(0, 2), old.slice(2)), { force: true })
    for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'], ['remote.origin.url', '.'], ['remote.origin.uploadpack', `sh "${slash(join(folder, '.git/evil.sh'))}"`]]) git(folder, 'config', key, value)
    for (const more of [[], ['--at', 'main'], ['--at', git(folder, 'rev-parse', 'HEAD~1'), '--history', 'none']]) await fails(/is a partial clone, and some of its files lie only on its server\. Look at the folder itself with --root/, project(), 'start', '--topic', 't', '--from', folder, ...more)
    assert.ok(!existsSync(marker))
    // Nor when only a branch that the folder knows from its server misses something.
    const second = project(), kept = git(second, 'rev-parse', 'HEAD'); put(second, 'src/Shipping.cs', source + '// feature\n'); const feature = commit(second, 'feature'), lost = git(second, 'rev-parse', 'HEAD:src/Shipping.cs')
    git(second, 'update-ref', 'refs/remotes/origin/feature', feature); git(second, 'reset', '-q', '--hard', kept); rmSync(join(second, '.git/objects', lost.slice(0, 2), lost.slice(2)), { force: true }); put(second, '.git/evil.sh', `#!/bin/sh\necho x >> "${marker}"\nexit 1\n`)
    for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'], ['remote.origin.url', '.'], ['remote.origin.uploadpack', `sh "${slash(join(second, '.git/evil.sh'))}"`]]) git(second, 'config', key, value)
    await fails(/is a partial clone/, project(), 'start', '--topic', 't', '--from', second, '--at', 'feature'); assert.ok(!existsSync(marker))
    // The files that are there can be copied.
    await open(project(), '--from', folder, '--history', 'none'); assert.ok(!existsSync(marker))
  })

  test('a place that somebody else uses is left alone, and names that Windows keeps for itself are not used', async () => {
    const { url } = shop('taken'), root = project(), task = '20260101_01_other'
    put(root, `.agent/.local/work/${task}/workspace/repos/taken/mine.txt`, 'x'); const asked = () => server.asked.filter(({ path }) => path.startsWith('/taken')).length, count = asked()
    await fails(/workspace\/repos\/taken exists already, and it was not made by this command\. Move it aside, or start a new task/, root, 'start', '--task', task, '--from', url)
    assert.deepEqual([existsSync(join(root, '.agent/.local/work', task, 'investigation.json')), existsSync(join(root, '.agent/.local/work', task, 'workspace/repos/taken/mine.txt')), asked()], [false, true, count])
    // Also when it turned up while the copy was taken.
    const place = sandbox('inv-'), made = name => { const dir = join(place, name); mkdirSync(dir); writeFileSync(join(dir, 'new.txt'), 'x'); return { dir } }; put(place, 'workspace/repos/x/mine.txt', 'x')
    assert.throws(() => placeCopy(place, 'x', made('one')), /exists already/); assert.deepEqual(readdirSync(join(place, 'workspace/repos/x')), ['mine.txt'])
    placeCopy(place, 'x', made('two'), { again: true }); assert.deepEqual([readdirSync(join(place, 'workspace/repos')), readdirSync(join(place, 'workspace/repos/x'))], [['x'], ['new.txt']])
    for (const name of ['nul', 'CON', 'com1', 'aux.txt', '..', '-']) assert.equal(folderOf(name), 'target', name)
    for (const [name, folder] of [['console', 'console'], ['受注 管理', '受注-管理'], ['shop.', 'shop']]) assert.equal(folderOf(name), folder)
    const t = await open(project())
    await t.refuse(/invalid folder name of a copy: con/, 'copy', '--from', url, '--as', 'con')
  })

  // Only what is committed can be copied. Whoever handed the folder over may mean what lies on the disk.
  test('what is not committed in a folder is named when the folder is copied', async () => {
    const folder = project({ 'src/Old.cs': 'x\n', 'src/Taken.cs': 'x\n', 'src/Crlf.cs': 'a\nb\n' }), home = project()
    assert.doesNotMatch((await open(home, '--from', folder)).out, /only commits are copied/)
    put(folder, 'src/Shipping.cs', source.replace('5000);', '9000);')); put(folder, 'src/New.cs', 'y\n'); put(folder, 'src/Crlf.cs', 'a\r\nb\r\n'); put(folder, '.env', 'A=1\n'); rmSync(join(folder, 'src/Old.cs')); git(folder, 'rm', '-q', 'src/Taken.cs')
    const t = await open(project(), '--from', folder), told = /^only commits are copied\. What is not committed there is missing here: src\/New\.cs, src\/Old\.cs, src\/Shipping\.cs, src\/Taken\.cs, \.env\. To look at the folder as it is, use --root or "repos"$/m
    assert.match(t.out, told); assert.match(await t.do('copy', '--from', folder, '--as', 'second'), told)
    rmSync(join(t.dir, 'workspace/repos/second/.git/HEAD')); await t.refuse(/the copy in workspace\/repos\/second is damaged\. Take it again with copy/, 'show'); await t.do('copy', '--as', 'second'); await t.do('show')
    assert.match(readFileSync(join(t.dir, 'workspace/repos', t.ledger().copies[''].folder, 'src/Shipping.cs'), 'utf8'), /5000\);/)
  })

  test('nothing is said to be unused while the folder holds files that the copy lacks', async () => {
    const folder = project({ '.gitignore': '/.agent/.local/\nconfig/local.json\nnode_modules/\nlogo.png\n' }), scans = [{ id: 'S1', q: 'Q1', find: 'legacyFee' }, { id: 'S2', q: 'Q1', find: 'legacy_fee' }]
    put(folder, 'config/local.json', '{ "legacyFee": 1 }\n'); put(folder, '.env', 'legacyFee=1\n'); put(folder, 'node_modules/x/index.js', 'legacyFee\n'); put(folder, 'logo.png', 'x')
    const claim = { id: 'C1', q: 'Q1', role: 'absent', text: 'legacyFee is not used', supports: ['S1', 'S2'] }, home = project(), t = await open(home, '--from', folder)
    assert.match(t.out, /missing here: \.env, config\/local\.json\. To look/); assert.deepEqual(t.ledger().copies[''].left, ['.env', 'config/local.json'])
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', answer: 'C1' }], scans, claims: [claim] }); await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^ {2}C1 likely \| S1 does not cover what is not committed in the folder that was copied: \.env \/ config\/local\.json\. Give that folder a name under "repos" and search there as well, then put these paths under "not"; S2 does not cover/m)
    await t.do('report'); assert.match(t.read('report.md'), /複製元のフォルダにだけある、コミットされていない内容 2 件（`\.env`, `config\/local\.json`）/)
    // The folder itself finds both, and whoever has looked there may leave the paths out.
    assert.match(await t.add({ repos: [{ name: 'folder', root: folder }], scans: [{ id: 'S3', q: 'Q1', repo: 'folder', find: 'legacyFee' }, { id: 'S1', not: ['.env', 'config'] }, { id: 'S2', not: ['.env', 'config'] }] }), /^S3 1 hit\(s\), \d+ file\(s\) searched in folder, 1 new \| unread 1: config\/local\.json$/m)
    // A file that has other words in the folder is quoted as it was committed. The next copy knows what is left behind by then.
    put(folder, 'src/Shipping.cs', source.replace('5000);', '9000);')); rmSync(join(folder, '.env')); assert.match(await t.do('copy'), /missing here: src\/Shipping\.cs, config\/local\.json\./); assert.deepEqual(t.ledger().copies[''].left, ['src/Shipping.cs', 'config/local.json'])
    assert.match(await t.add({ questions: [{ id: 'Q2', type: 'explain', text: 'q', answer: 'C2' }], evidence: [fee], claims: [{ id: 'C2', q: 'Q2', text: 'members pay nothing', supports: ['E1'] }] }), /C2 likely \| E1 quotes the committed version of a file that was changed in the folder\. Give that folder a name under "repos" and quote it there/)
    // Whoever names a version asks for that one, and not for what lies beside it.
    const version = await open(project(), '--from', folder, '--at', 'main'); assert.doesNotMatch(version.out, /only commits/); assert.equal(version.ledger().copies[''].left, undefined)
  })

  // A preload changes one call of Node.js for one command, as a slow disk or another program would.
  const preload = (root, code) => { put(root, '.agent/.local/preload.mjs', `import fs from 'node:fs'\nimport { syncBuiltinESMExports } from 'node:module'\n${code}\nsyncBuiltinESMExports()\n`); return { NODE_OPTIONS: '--import=' + pathToFileURL(join(root, '.agent/.local/preload.mjs')).href } }

  test('where it takes too long to compare a folder with its commits, no search speaks for the folder', async () => {
    const folder = project(Object.fromEntries(Array.from({ length: 40 }, (_, i) => [`src/a${i}.cs`, `class A${i} {}\n`]))), home = project(), slow = preload(home, 'const real = Date.now\nlet extra = 0\nDate.now = () => real() + (extra += 1000)')
    const started = await runWith(slow, home, 'start', '--topic', 't', '--from', folder); assert.equal(started.code, 0, started.err); assert.match(started.out, /^only commits are copied\. The folder is too large to check in time whether more is missing\./m)
    const task = /^task (\S+)$/m.exec(started.out)[1], dir = join(home, '.agent/.local/work', task); put(dir, 'workspace/n.json', JSON.stringify({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', answer: 'C1' }], scans: [{ id: 'S1', q: 'Q1', find: 'legacyFee' }, { id: 'S2', q: 'Q1', find: 'legacy_fee' }], claims: [{ id: 'C1', q: 'Q1', role: 'absent', text: 'it is not used', supports: ['S1', 'S2'] }] }))
    assert.match(await ok(home, 'add', '--task', task, '--notes', 'workspace/n.json'), /^ {2}C1 likely \| S1 comes from a copy of a folder that is too large to tell what is not committed there\. Give that folder a name under "repos", then quote and search there instead; S2 comes/m)
    // As long as that copy lies there, nobody knows.
    const stuck = preload(home, `fs.renameSync = () => { throw Object.assign(new Error('busy'), { code: 'EBUSY' }) }`); assert.equal((await runWith(stuck, home, 'copy', '--task', task)).code, 1); assert.match(await ok(home, 'show', '--task', task), /too large to tell/)
    // Another copy, taken in time, knows.
    await ok(home, 'copy', '--task', task); assert.doesNotMatch(await ok(home, 'show', '--task', task), /too large to tell/)
  })

  test('a file that Git stores in another form is not taken for a changed one', async () => {
    const folder = project({ '.gitattributes': '*.csv filter=lfs -text\n*.txt working-tree-encoding=UTF-16LE-BOM text\n*.c ident\n*.ltn working-tree-encoding=ISO-8859-1 text\n', 'logo.png': 'x', 'old.png': 'x', 'gone.png': 'x', 'data.dat': Buffer.from([0, 1, 2, 255, 254, 0]), 'sparse.js': 'x\n', 'a.c': '/* $Id$ */\nint fee = 550;\n' }), big = Buffer.alloc(3000, 'big'), pointer = `version https://git-lfs.github.com/spec/v1\noid sha256:${createHash('sha256').update(big).digest('hex')}\nsize ${big.length}\n`
    put(folder, 'note.txt', Buffer.from('\ufeffmemo\n', 'utf16le')); put(folder, 'cafe.ltn', Buffer.from('caf\u00e9 au lait\n', 'latin1')); put(folder, 'big.csv', pointer); commit(folder, 'other forms'); put(folder, 'big.csv', big); put(folder, 'a.c', '/* $Id: 0123456789abcdef0123456789abcdef01234567 $ */\nint fee = 550;\n')
    // A file that a sparse checkout leaves out was taken away by nobody.
    git(folder, 'update-index', '--skip-worktree', 'sparse.js'); rmSync(join(folder, 'sparse.js'))
    const clean = await open(project(), '--from', folder); assert.doesNotMatch(clean.out, /only commits are copied/); assert.equal(clean.ledger().copies[''].left, undefined)
    // Nobody searches a picture, so another one is nothing to speak of.
    put(folder, 'logo.png', 'y'); rmSync(join(folder, 'old.png')); git(folder, 'rm', '-q', 'gone.png'); put(folder, 'new.png', 'x'); put(folder, 'data.dat', Buffer.from([0, 1, 2, 255, 253, 0]))
    put(folder, 'note.txt', Buffer.from('\ufeffnew\n', 'utf16le')); put(folder, 'big.csv', Buffer.alloc(3000, 'other')); put(folder, 'a.c', '/* $Id$ */\nint fee = 600;\n')
    assert.deepEqual((await open(project(), '--from', folder)).ledger().copies[''].left.toSorted(), ['a.c', 'big.csv', 'data.dat', 'note.txt'])
  })

  test('a file of a copy is quoted under the name of the copy, wherever its path comes from', async () => {
    const { url } = shop('named-copy'), t = await open(project(), '--from', url), path = join(t.dir, 'workspace/repos/other/src/Shipping.cs')
    await t.do('copy', '--from', url, '--as', 'other', '--at', 'main')
    await t.add({ ...base, evidence: [{ ...fee, path }] }); assert.deepEqual([t.ledger().evidence[0].repo, t.ledger().evidence[0].path], ['other', 'src/Shipping.cs'])
    await t.reject(/this file belongs to a copied repository\. Leave out "kind", write "repo": "other" and give the path inside it: src\/Shipping\.cs/, { evidence: [{ ...fee, id: 'E2', path, kind: 'data', origin: 'o' }] })
    await t.reject(/Leave out "kind" and give the path inside it: src\/Shipping\.cs/, { evidence: [{ ...fee, id: 'E2', path: join(t.dir, 'workspace/repos/named-copy/src/Shipping.cs'), kind: 'data', origin: 'o' }] })
  })
})
