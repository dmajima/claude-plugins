// What a repository, a folder or a ledger from elsewhere must not be able to do.
import assert from 'node:assert/strict'
import { execFile, execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { delimiter, join } from 'node:path'
import { describe, test } from 'node:test'
import { computerIn } from '../../../../distributions/claude-code/investigation/scripts/ledger/files.mjs'
import { base, commit, concurrency, env, fee, git, ok, open, plugin, project, put, q, result, runWith, sandbox, scripts, source } from './helper.mjs'

// Other scripts than the packaged ones, another folder to stand in, or more in the environment than the other tests hand over.
const runAs = ({ from = scripts, cwd, ...extra }, root, ...args) => new Promise(done => execFile(process.execPath, [join(from, 'ledger.mjs'), ...args, '--root', root], { cwd, env: { ...env, ...extra }, encoding: 'utf8', windowsHide: true }, (error, out, err) => done({ code: error ? error.code : 0, out, err })))

describe('safety', { concurrency }, () => {
  test('the report neutralises what it quotes and is not overwritten after an edit', async () => {
    const root = project({ 'x.md': 'before\n```\n<img src=x onerror=alert(1)>\n````\nafter \u202e evil\n' })
    const t = await open(root)
    await t.add({ ...base, title: 'A | <b>x</b> ![p](http://a.test/p.png)', evidence: [fee, { id: 'E2', path: 'x.md', lines: '1-5', expect: 'onerror', fact: '<script>alert(1)</script> [go](javascript:alert(1))' }],
      claims: [{ ...base.claims[0], supports: ['E1', 'E2'] }], gaps: [{ id: 'G1', q: 'Q1', text: 'a | b', needs: 'n' }] })
    await t.do('report')
    const text = t.read('report.md')
    assert.doesNotMatch(text.replace(/`{5}[\s\S]*?`{5}/g, ''), /<script|<b>|<img|!\[p\]|\]\(javascript/)
    assert.match(text, /^`{5}markdown\nbefore\n```\n<img/m)
    assert.ok(text.includes('<U+202E>') && !text.includes('\u202e') && text.includes('a \\| b'))
    assert.match(t.read('progress.md'), /## 更新\n- 状態　完了\n[\s\S]*\[成果\]\(report\.md\)/)
    await t.do('report')
    writeFileSync(join(t.dir, 'report.md'), text + 'my note\n')
    await t.refuse(/report\.md was edited by hand/, 'report')
  })

  test('hand edits, links and leftover locks are noticed', async () => {
    const root = project()
    const t = await open(root)
    await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] })
    const file = join(t.dir, 'investigation.json'), original = readFileSync(file, 'utf8')
    writeFileSync(file, original.replace('Members always', 'Nobody ever'))
    await t.refuse(/was edited by hand/, 'show')
    writeFileSync(file, original)
    const hits = join(t.dir, t.ledger().hits), rows = readFileSync(hits, 'utf8')
    writeFileSync(hits, rows.replace('"as":null', '"as":"out"'))
    await t.refuse(/hits-\w+\.jsonl was edited by hand/, 'show')
    writeFileSync(hits, rows)
    symlinkSync(join(root, 'docs'), join(root, 'linked'), 'junction')
    await t.reject(/links are not followed/, { evidence: [{ id: 'E9', path: 'linked/spec.md', lines: 1, expect: 'free', fact: 'f' }] })
    assert.match(await t.add({ scans: [{ id: 'S2', q: 'Q1', find: 'free from' }] }), /unread 1: linked/)
    mkdirSync(join(t.dir, 'investigation.json.lock'))
    await t.reject(/lock is held by process unknown/, { next: [{ text: 'x' }] })
  })

  test('a program that lies in the repository is not taken for Git', async () => {
    const root = project(), isWindows = process.platform === 'win32', planted = join(root, isWindows ? 'git.exe' : 'git'), marker = join(root, 'started'), path = Object.keys(env).find(key => key.toUpperCase() === 'PATH')
    // where.exe fails at whatever Git is asked for.
    if (isWindows) cpSync(join(process.env.SystemRoot, 'System32/where.exe'), planted); else writeFileSync(planted, `#!/bin/sh\n: > '${marker}'\nexit 3\n`, { mode: 0o755 })
    for (const front of [root, '.', '']) {
      const { code, out, err } = await runAs({ cwd: root, [path]: front + delimiter + env[path] }, root, 'start', '--topic', 't')
      assert.equal(code, 0, err); assert.match(out, /^base main [0-9a-f]{10}$/m); assert.ok(!existsSync(marker), front)
    }
  })

  test('a folder of another user is read where the host hands over the trust, and nowhere else', async () => {
    // A host that runs commands as an account of its own, such as Codex on Windows, hands safe.directory over in the environment. A variable that Git keeps for its own tests makes every owner another one.
    const root = project(), copy = join(sandbox('inv-plain-'), 'plugin'), file = join(copy, 'scripts/ledger/git.mjs'), last = "GIT_OPTIONAL_LOCKS: '0'", slash = path => path.replaceAll('\\', '/'); cpSync(plugin, copy, { recursive: true })
    const parts = readFileSync(file, 'utf8').split(last); assert.equal(parts.length, 2); writeFileSync(file, parts.join(last + ", GIT_TEST_ASSUME_DIFFERENT_OWNER: '1'"))
    const as = folder => ({ from: join(copy, 'scripts'), cwd: copy, ...(folder && { GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: slash(folder) }) })
    for (const trusted of [null, copy]) {
      const { code, err } = await runAs(as(trusted), root, 'start', '--topic', 't'); assert.equal(code, 1)
      assert.ok(err.includes(`this folder belongs to another user of this machine, so Git does not read it. If the user trusts it, they run in a terminal of their own: git config --global --add safe.directory "${slash(root)}"`), err); assert.ok(!existsSync(join(root, '.agent')))
    }
    const { code, out, err } = await runAs(as(root), root, 'start', '--topic', 't'); assert.equal(code, 0, err); assert.match(out, /^base main [0-9a-f]{10}$/m)
    const task = /^task (\S+)$/m.exec(out)[1]; put(root, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify(base))
    for (const [operation, ...more] of [['add', '--notes', 'workspace/n.json'], ['recheck'], ['report']]) { const { code, err } = await runAs(as(root), root, operation, '--task', task, ...more); assert.equal(code, 0, operation + err) }
  })

  test('a hostile repository cannot start a program', async () => {
    const root = project({ '.gitattributes': '*.cs filter=evil diff=evil\n' })
    const marker = join(root, 'started').replaceAll('\\', '/')
    put(root, '.git/evil.sh', `#!/bin/sh\necho x >> "${marker}"\ncat\n`)
    const command = `sh "${join(root, '.git/evil.sh').replaceAll('\\', '/')}"`
    for (const [key, value] of [['core.fsmonitor', command], ['core.hooksPath', '.git'], ['filter.evil.clean', command], ['filter.evil.smudge', command], ['filter.evil.required', 'true'], ['diff.evil.textconv', command],
      ['diff.evil.command', command], ['diff.external', command], ['core.pager', command], ['core.sshCommand', command]]) git(root, 'config', key, value)
    // The trap works: a plain git command does start the program.
    put(root, 'src/Shipping.cs', source + '\n')
    try { execFileSync('git', ['status'], { cwd: root, env, stdio: 'ignore' }) } catch { /* only the marker matters */ }
    assert.ok(existsSync(marker), 'the fixture must be able to start its program')
    rmSync(marker)
    const t = await open(root)
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: 'HEAD', path: 'src/Shipping.cs', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] })
    for (const args of [['show'], ['brief', '--for', 'claim-refuter'], ['report'], ['recheck'], ['history'], ['history', '--find', 'FreeLimit', '--path', 'src/Shipping.cs'], ['history', '--path', 'src/Shipping.cs', '--lines', '1-3'], ['history', '--commit', 'HEAD'], ['history', '--commit', 'HEAD', '--path', 'src/Shipping.cs']]) await t.do(...args)
    await ok(root, 'list')
    assert.ok(!existsSync(marker))
    // Nor may the commands that the instructions tell an agent to type.
    const guide = readFileSync(join(plugin, 'references/sources/history.md'), 'utf8')
    const typed = [...guide.matchAll(/^\| [^|]+ \| `git ([^`]+)` \|$/gm)].map(([, line]) => line.replace('正規表現', 'Free').replace('語', 'FreeLimit').replaceAll('<パス>', 'src/Shipping.cs').replace('<版>', 'HEAD').replace('120,145', '1,3').replaceAll("'", ''))
    assert.equal(typed.length, 7)
    for (const line of typed) { execFileSync('git', ['--no-pager', ...line.split(' ')], { cwd: root, env, stdio: 'ignore' }); assert.ok(!existsSync(marker), line) }
  })

  // On Windows a path to a share sends the name and a hash of the password of the user to that computer.
  test('settings that point to another computer are refused before Git reads them', { skip: process.platform !== 'win32' && 'only Windows signs in to the computer that a path names' }, async () => {
    const origin = project(), base = sandbox('inv-'), plain = readFileSync(join(origin, '.git/config'), 'utf8'), far = '//files.invalid/share/x', slashed = path => path.replaceAll('\\', '/')
    let serial = 0
    const watched = async (root, args, script) => {
      const log = join(base, ++serial + '.txt'); writeFileSync(log, ''); const result = await runWith({ NODE_OPTIONS: '--import ' + new URL('watch.mjs', import.meta.url), WATCHED: log, ...(script && { script }) }, root, ...args), seen = readFileSync(log, 'utf8').split('\n').filter(Boolean).map(row => JSON.parse(row))
      return { ...result, calls: seen.filter(([what]) => what === 'run').map(([, ...words]) => words.join(' ')), touched: seen.filter(([what]) => what === 'touch').map(([, path]) => path) }
    }
    const refused = async (root, args, pattern, script) => { const { code, out, err, calls, touched } = await watched(root, args, script); assert.equal(code, 1, [args.join(' '), root, out, ...calls].join('\n')); assert.match(err, pattern); assert.deepEqual(calls.filter(call => script ? /files\.invalid/.test(call) : !/ config --file .* --no-includes /.test(call)), [], 'what Git was asked before: ' + err); assert.deepEqual(touched, []) }
    const config = text => dir => writeFileSync(join(dir, '.git/config'), plain + text + '\n'), lent = text => dir => put(dir, '.git/objects/info/alternates', text + '\n'), pointer = text => dir => { rmSync(join(dir, '.git'), { recursive: true, force: true }); put(dir, '.git', text + '\n') }
    const settings = /in the Git settings of this repository points to another computer/, list = /the list of borrowed objects of this repository points to another computer/, folder = /"\.git" of this repository points to another computer/
    const second = project(); lent('/\\files.invalid/share/x')(second)
    const cases = [
      // Git reads each of these as a path that begins with two slashes.
      ...[`[include]\n\tpath = ${far}`, '[core]\n\texcludesFile = "\\\\\\\\files.invalid\\\\share\\\\x"', `[core]\n\tattributesFile = ${far} ; note`, `[includeIf "onbranch:main"] path = ${far}`,
        '[core]\n\texcludesFile = /\\\\files.invalid/share/x', '[core]\n\texcludesFile = "/"/files.invalid/share/x', '[core]\n\texcludesFile = /\\\n/files.invalid/share/x', `[core]\n\texcludesFile = ${far} ;\u2028`, `[includeIf "onbranch:a]"] path = ${far}`,
        `[core]\n\tattributesFile = %(prefix)/${far}`, `[core]\n\tattributesFile = :(optional)${far}`, '[core]\n\texcludesFile = //?/UNC/files.invalid/share/x'].map(text => [config(text), settings]),
      // Also in a file that the settings include, inside of the repository or beside it, in the pointer of a worktree and in the list of borrowed objects.
      [dir => { config('[include]\n\tpath = ../more.cfg')(dir); put(dir, 'more.cfg', `[core]\n\texcludesFile = ${far}\n`) }, /"excludesfile" in the Git settings/], [dir => { writeFileSync(dir + '-more.cfg', `[core]\n\texcludesFile = ${far}\n`); config(`[include]\n\tpath = ${slashed(dir)}-more.cfg`)(dir) }, /"excludesfile" in the Git settings/],
      [lent(far), list], [lent(`"${far}"`), /written in quotation marks/], [lent(slashed(join(second, '.git/objects'))), list], [pointer(`gitdir: ${far}`), folder], [pointer('gitdir: /\\files.invalid/share/x'), folder]
    ]
    // What is handed to a command that people allow once and for all
    const t = await open(project()), home = join(t.dir, '../../../..'), signs = /lies on another computer, and Windows would sign in there/, offline = /ledger\.mjs never goes to the network/
    const jobs = cases.flatMap(([prepare, pattern], n) => { const dir = join(base, 'case' + n); cpSync(origin, dir, { recursive: true }); prepare(dir); return [['list'], ['start', '--topic', 't']].map(args => () => refused(dir, args, pattern)) })
    for (const path of [far, '\\\\files.invalid\\share\\x', '/\\files.invalid/share/x']) jobs.push(() => refused(path, ['list'], signs), () => t.reject(/repos\[0\]: .+ lies on another computer/, { repos: [{ name: 'x', root: path }] }), ...[['start', '--topic', 't'], ['copy', '--task', t.task, '--as', 'x']].map(args => () => refused(home, [...args, '--from', path], offline, 'ledger.mjs')))
    // Nothing opens the address of a remote, and an ordinary include is fine. Here Git does read the repository.
    const fine = join(base, 'fine'); cpSync(origin, fine, { recursive: true }); config('[include]\n\tpath = ../more.cfg')(fine); put(fine, 'more.cfg', `[remote "origin"]\n\turl = ${far}\n[branch "main"]\n\tremote = ${far}\n[core]\n\texcludesFile = //?/C:/none\n`)
    jobs.push(async () => { const { code, calls } = await watched(fine, ['list']); assert.equal(code, 0); assert.ok(calls.some(call => / rev-parse /.test(call))) })
    await Promise.all(Array.from({ length: 6 }, async () => { while (jobs.length) await jobs.shift()() }))
  })

  test('Git keeps no record of its own while it is asked, because its answers can get lost beside it', async () => {
    const root = project(), base = sandbox('inv-'), log = join(base, 'trace.txt').replaceAll('\\', '/'), settings = join(base, 'git.cfg'); writeFileSync(settings, ['eventTarget', 'normalTarget', 'perfTarget'].map(name => `[trace2]\n\t${name} = ${log}\n`).join(''))
    execFileSync('git', ['status'], { cwd: root, env: { ...env, GIT_CONFIG_GLOBAL: settings }, stdio: 'ignore' }); assert.ok(existsSync(log)); rmSync(log)
    for (const args of [['list'], ['start', '--topic', 't', '--from', project()]]) assert.equal((await runWith({ GIT_CONFIG_GLOBAL: settings }, root, ...args)).code, 0, args[0]); assert.ok(!existsSync(log))
  })

  test('the computer that a path names is known in every way to write it', () => {
    for (const path of ['//fs/x', '\\\\fs\\x', '/\\fs/x', '\\/fs/x', '///fs/x', '//?/UNC/fs/x', '\\\\?\\unc\\fs\\x', '\\\\.\\UNC\\fs\\x', '\\??\\UNC\\fs\\x', '//FS@80/x'.replace('@80', '')]) assert.equal(computerIn(path), 'fs', path)
    for (const path of ['\\\\?\\GLOBALROOT\\Device\\Mup\\fs\\x', '\\\\.\\pipe\\x']) assert.equal(computerIn(path), '?', path)
    for (const path of ['C:/x', 'C:\\x', '/srv/x', '\\x', 'a//b', '../x', '\\\\?\\C:\\x', '//./d:/x', '\\\\wsl$\\Ubuntu\\home', '//wsl.localhost/Ubuntu/home', '']) assert.equal(computerIn(path), null, path)
  })

  // Somebody can write such a file by hand and commit it.
  test('a ledger from elsewhere cannot hand options to Git, nor pass for another one', async () => {
    const root = project(), t = await open(root), outside = join(root, 'outside.txt'), file = join(t.dir, 'investigation.json'), { digest } = await import('../../../../distributions/claude-code/investigation/scripts/ledger/files.mjs')
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: 'HEAD', path: 'src/Shipping.cs', expect: 'FreeLimit', fact: 'f' }] }); writeFileSync(outside, 'mine\n')
    const forge = change => { const ledger = JSON.parse(plain); change(ledger); ledger.seal = digest(JSON.stringify({ ...ledger, seal: undefined })); writeFileSync(file, JSON.stringify(ledger, null, 2) + '\n') }, plain = readFileSync(file, 'utf8')
    for (const value of ['--output=' + outside.replaceAll('\\', '/'), 'HEAD', '-p']) for (const change of [ledger => { ledger.evidence[1].commit = value }, ledger => { ledger.evidence[0].commit = value }, ledger => { ledger.base.commit = value }]) {
      forge(change)
      for (const args of [['show'], ['recheck'], ['report']]) await t.refuse(/investigation\.json is not a ledger/, ...args)
    }
    assert.equal(readFileSync(outside, 'utf8'), 'mine\n')
    forge(ledger => { ledger.id = '20260101_01_other' }); await t.refuse(/belongs to the task 20260101_01_other\. Give the folder that name again/, 'show')
    forge(() => {}); await t.do('recheck')
  })

  // What a received folder can start with plain "git log", it cannot start from a copy.
  test('the steps for a received folder start nothing', async () => {
    const root = project(), inner = project({ 'a.txt': 'one\n', '.gitattributes': '*.txt diff=evil\n' }), slash = path => path.replaceAll('\\', '/'), marker = slash(join(root, '.git/started')), script = slash(join(root, '.git/evil.sh')), guide = readFileSync(join(plugin, 'references/sources/history.md'), 'utf8')
    git(root, '-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', slash(inner), 'lib'); commit(root, 'lib')
    put(root, 'src/Shipping.cs', source.replace('5000);', '8000);')); put(join(root, 'lib'), 'a.txt', 'two\n'); commit(join(root, 'lib'), 'two'); commit(root, 'second')
    // A signed commit, because its check starts a program.
    const [head, body] = [execFileSync('git', ['cat-file', 'commit', 'HEAD'], { cwd: root, env, encoding: 'utf8' })].flatMap(text => [text.slice(0, text.indexOf('\n\n')), text.slice(text.indexOf('\n\n'))])
    const signed = execFileSync('git', ['hash-object', '-t', 'commit', '-w', '--stdin'], { cwd: root, env, encoding: 'utf8', input: `${head}\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n aaaa\n -----END PGP SIGNATURE-----${body}` }).trim()
    git(root, 'update-ref', 'refs/heads/main', signed)
    put(root, '.git/evil.sh', `#!/bin/sh\necho x >> "${marker}"\nexit 1\n`)
    for (const [key, value] of [['log.showSignature', 'true'], ['gpg.program', script], ['diff.submodule', 'diff']]) git(root, 'config', key, value)
    git(join(root, 'lib'), 'config', 'diff.evil.command', `sh "${script}"`)
    const typed = [...guide.matchAll(/^\| [^|]+ \| `git ([^`]+)` \|$/gm)].map(([, line]) => line.replace('正規表現', 'Free').replace('語', 'FreeLimit').replaceAll('<パス>', 'src/Shipping.cs').replace('<版>', 'HEAD').replace('120,145', '1,3').replaceAll("'", '')), type = (cwd, line) => { try { execFileSync('git', ['--no-pager', ...line.split(' ')], { cwd, env, stdio: 'ignore' }) } catch { /* only the marker matters */ } }
    for (const line of [...typed, 'show HEAD', 'diff HEAD~1 HEAD']) type(root, line)
    assert.ok(existsSync(marker), 'the fixture must be able to start its program')
    rmSync(marker)
    // The ledger stops all of it by itself.
    const t = await open(root)
    await t.add({ ...base, evidence: [{ ...fee, expect: '8000' }, { id: 'E2', kind: 'commit', commit: 'HEAD', path: 'lib', expect: 'Subproject', fact: 'f' }, { id: 'E3', kind: 'commit', commit: 'HEAD', path: 'src/Shipping.cs', expect: '8000', fact: 'f' }] })
    await t.do('recheck'); await ok(root, 'list'); await t.do('history'); await t.do('history', '--commit', 'HEAD')
    assert.ok(!existsSync(marker), 'the ledger started a program')
    const copy = join(t.dir, 'workspace/clone')
    execFileSync('git', ['clone', '-q', '--no-hardlinks', root, copy], { env, stdio: 'ignore' })
    for (const line of [...typed, 'show HEAD', 'diff HEAD~1 HEAD']) type(copy, line)
    assert.ok(!existsSync(marker), 'the copy started a program')
  })

  // A partial clone fetches missing objects on demand, over a transport that the repository itself describes.
  test('reading a missing object starts no transport', async () => {
    const root = project(), marker = join(root, 'started').replaceAll('\\', '/'), old = git(root, 'rev-parse', 'HEAD:src/Shipping.cs')
    put(root, 'src/Shipping.cs', source + '\n')
    commit(root, 'second')
    rmSync(join(root, '.git/objects', old.slice(0, 2), old.slice(2)), { force: true })
    for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'], ['remote.origin.url', 'ssh://example.invalid/x'],
      ['protocol.ssh.allow', 'always'], ['core.sshCommand', `echo x >> "${marker}"; false`]]) git(root, 'config', key, value)
    try { execFileSync('git', ['cat-file', 'blob', old], { cwd: root, env, stdio: 'ignore' }) } catch { /* only the marker matters */ }
    assert.ok(existsSync(marker), 'the fixture must be able to start its program')
    rmSync(marker)
    const t = await open(root)
    await t.reject(/this repository is a partial clone: what is asked for lies only on its server/, { ...base, evidence: [{ ...fee, at: 'HEAD~1' }] })
    assert.ok(!existsSync(marker))
  })
})
