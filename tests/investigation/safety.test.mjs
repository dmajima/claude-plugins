// What must not leave the task folder, and what a repository must not be able to do.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { computerIn } from '../../plugins/investigation/references/scripts/ledger/files.mjs'
import { base, commit, env, fee, git, ok, open, project, put, q, repo, result, run, runWith, sandbox, source } from './helper.mjs'

describe('safety', { concurrency: 8 }, () => {
  test('no output repeats a secret, wherever it was found', async () => {
    const secret = ['q7', 'Zx9', 'Lm2'].join('')
    const root = project({ 'conf/app.yml': `name: a\ndb_password: ${secret}\n`, 'src/Old.cs': `var password = "${secret}"; // FreeLimit\n`, 'server.pem': 'x' })
    put(root, '.env', `API_TOKEN=${secret}\nFreeLimit=9000\n`)
    const t = await open(root)
    let output = await t.add({ ...base, evidence: [fee, { id: 'E2', path: 'conf/app.yml', lines: '1-2', expect: 'db_password', fact: 'f' }, { id: 'E3', path: '.env', lines: 1, expect: 'API_TOKEN', fact: 'the key is set' }],
      claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1', 'E2', 'E3'] }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }, { id: 'S2', q: 'Q1', find: 'password' }] })
    output += await t.do('show', '--q', 'Q1') + await t.do('brief', '--for', 'claim-refuter') + await t.do('report') + await t.do('recheck')
    const everything = output + readdirSync(t.dir, { recursive: true, withFileTypes: true }).filter(e => e.isFile()).map(e => readFileSync(join(e.parentPath, e.name), 'utf8')).join('')
    assert.ok(!everything.includes(secret))
    assert.ok(everything.includes('db_password: ****') && everything.includes('API_TOKEN=****') && everything.includes('FreeLimit=****'))
    // The reviewer gets the hidden quotation, so there is no reason to open the file.
    assert.match(t.read('workspace/brief-B1.md'), /- E3: \.env:1（開かない。値を伏せた引用で判断する）\n\n```text\nAPI_TOKEN=\*{4}/)
    const error = await t.reject(/evidence\[0\]\.fact: looks like a secret value/, { evidence: [{ ...fee, id: 'E9', fact: 'the value is ' + secret }] })
    assert.ok(!error.includes(secret))
    await t.reject(/files that hold secrets/, { evidence: [{ id: 'E9', path: 'server.pem', lines: 1, expect: 'x', fact: 'f' }] })
  })

  // The heading that names the column stands far above the change.
  test('a change of a table hides the same column as the table itself', async () => {
    const rows = word => ['name,mail,password', ...Array.from({ length: 40 }, (_, i) => `guest${i},x,${i === 29 ? word : 'maplegate'}`)].join('\n') + '\n', page = word => ['| name | password |', '|---|---|', ...Array.from({ length: 40 }, (_, i) => `| guest${i} | ${i === 29 ? word : 'maplegate'} |`)].join('\n') + '\n'
    const root = project({ 'db/users.csv': rows('opensesame'), 'docs/users.md': page('opensesame') }); put(root, 'db/users.csv', rows('moresesame')); put(root, 'docs/users.md', page('moresesame')); const id = commit(root, 'other words')
    const t = await open(root), quote = (n, path) => ({ id: n, kind: 'commit', commit: id, path, expect: 'guest29', fact: 'f' })
    let output = await t.add({ ...base, evidence: [fee, quote('E2', 'db/users.csv'), quote('E3', 'docs/users.md')], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3'] }] })
    for (const path of ['db/users.csv', 'docs/users.md']) output += await t.do('history', '--commit', id, '--path', path)
    output += await t.do('report') + t.read('report.md') + t.read('investigation.json')
    assert.doesNotMatch(output, /opensesame|moresesame|maplegate/); assert.match(output, /\+guest29,x,\*{4}/); assert.match(output, /\+\| guest29 \| \*{4} \|/)
  })

  test('files that were handed over hide the same secrets as the repository', async () => {
    const t = await open(project()), secret = ['handed', 'over', 'value', 77].join('-')
    for (const name of ['.netrc', '.pgpass', 'credentials.json', 'server.pem']) {
      put(t.dir, 'inputs/' + name, `host ${secret}\n`)
      await t.reject(/files that hold secrets are not quoted/, { evidence: [{ id: 'E9', kind: 'data', path: 'inputs/' + name, lines: 1, expect: 'host', origin: 'operator', fact: 'f' }] })
    }
    put(t.dir, 'inputs/.env.production', `DB_PASS=${secret}\nLABEL=${secret}\n`)
    put(t.dir, 'inputs/mail.log', `connect SMTP_PASS=${secret} ok\n`)
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'data', path: 'inputs/.env.production', lines: '1-2', expect: 'DB_PASS', origin: 'operator', fact: 'f' }, { id: 'E3', kind: 'log', path: 'inputs/mail.log', lines: 1, expect: 'connect', origin: 'operator', fact: 'f' }], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1', 'E2', 'E3'] }] })
    assert.deepEqual(t.ledger().evidence.slice(1).map(e => e.excerpt), ['DB_PASS=****\nLABEL=****', 'connect SMTP_PASS=**** ok'])
    await t.do('report')
    assert.ok(!(t.read('investigation.json') + t.read('report.md')).includes(secret))
    assert.match(t.read('report.md'), /引用で伏せたのは、既知の形式の秘密値と、ログ・データ・証言の中の連絡先だけ/)
  })

  test('a commit is quoted one file at a time, without the values of its settings', async () => {
    const [plain, dotenv, header] = ['pl4in', 'd0tenv', 'h3ader'].map(name => name + 'Value77')
    const root = project({ 'conf/app.yml': `api_token: ${header}\n  - a\n  - b\n  - c\n  - d\n` })
    put(root, 'conf/app.yml', `api_token: ${header}\n  - a\n  - b\n  - c\n  - d\ndb_password: ${plain}\n`)
    put(root, 'conf/.env', `SERVICE_LABEL=${dotenv}\n`)
    put(root, 'conf/server.pem', 'x\n')
    const changed = commit(root, 'add settings')
    const t = await open(root)
    const at = path => ({ id: 'E1', kind: 'commit', commit: changed, path, fact: 'f' })
    await t.reject(/"path" must be one file\. Below it this commit changes conf\/\.env, conf\/app\.yml/, { evidence: [at('conf')] })
    await t.reject(/files that hold secrets/, { evidence: [at('conf/server.pem')] })
    await t.add({ ...base, evidence: [fee, { ...at('conf/.env'), id: 'E2' }, { ...at('conf/app.yml'), id: 'E3', expect: 'db_password' }] })
    const [, env, yml] = t.ledger().evidence.map(e => e.excerpt)
    assert.ok(env.includes('+SERVICE_LABEL=****') && yml.includes('+db_password: ****') && /^@@ .*@@ api_token: \*{4}$/m.test(yml), yml)
    for (const value of [plain, dotenv, header]) assert.ok(!t.read('investigation.json').includes(value), value)
    // A merge shows what it brought in.
    git(root, 'checkout', '-qb', 'side'); put(root, 'side.cs', 'side line\n'); commit(root, 'side')
    git(root, 'checkout', '-q', 'main'); git(root, 'merge', '-q', '--no-ff', '-m', 'merge side', 'side')
    await t.add({ evidence: [{ id: 'E4', kind: 'commit', commit: 'HEAD', path: 'side.cs', expect: 'side line', fact: 'f' }] })
    assert.match(t.ledger().evidence[3].excerpt, /^\+side line$/m)
  })

  test('a request that leaves for the web names nothing private', async () => {
    const root = project()
    git(root, 'remote', 'add', 'origin', 'https://git.corp-example.test/secret-team/warehouse-core.git')
    const t = await open(root)
    const web = { id: 'E1', kind: 'web', url: 'https://docs.example.com/a', title: 'Doc', quote: 'Supported since 2.0', accessed: '2026-12-01', fact: 'f' }
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'Which queue fits warehouse-core?', official: ['docs.example.com'], answer: 'C1' }], evidence: [web], claims: [{ id: 'C1', q: 'Q1', text: 'A supports it', supports: ['E1'] }] })
    await t.refuse(/contains private names: warehouse-core/, 'brief', '--for', 'source-researcher')
    await t.add({ questions: [{ id: 'Q1', text: 'Which queue fits a small service?' }] })
    assert.match(await t.do('brief', '--for', 'source-researcher'), /^B1 for source-researcher: C1$/m)
    assert.ok(!t.read('workspace/brief-B1.md').includes(root))
    await t.refuse(/nothing to review for claim-refuter/, 'brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [{ ...result('B1', 'C1', 'upheld'), opened: ['https://docs.example.com/a'] }] }), /answered confirmed/)
  })

  test('the web role gets pages and claims, and nothing from the repository', async () => {
    const root = project()
    git(root, 'remote', 'add', 'origin', 'https://github.com/example-org/react-fork.git')
    const t = await open(root)
    const web = { id: 'E2', kind: 'web', url: 'https://docs.example.com/a', title: 'Doc', quote: 'Supported since 2.0', accessed: '2026-12-01', fact: 'f' }
    await t.add({ title: 't', request: 'PROJ-12', questions: [{ ...q, text: 'Is it supported?', official: ['docs.example.com'], answer: 'C1' }], evidence: [fee, web, { id: 'E3', kind: 'commit', commit: 'HEAD', path: 'src/Shipping.cs', fact: 'f' }, { id: 'E4', kind: 'person', who: 'operator', when: 'today', quote: 'we use it', fact: 'f' }],
      scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }], claims: [{ id: 'C1', q: 'Q1', text: 'A supports it', supports: ['E1', 'E2', 'E3', 'E4', 'S1', 'C2'] }, { id: 'C2', q: 'Q1', text: 'The shop charges a fee', supports: ['E1'] }] })
    const out = await t.do('brief', '--for', 'source-researcher')
    assert.ok(out.includes('Supported since 2.0') && out.includes('A supports it') && out.includes('全部で 5 ページまで（挙げられた 1 ページと'))
    assert.doesNotMatch(out.split('--- pass on')[1], /Shipping|FreeLimit|operator|we use it|charges a fee|first|\.agent/)
    await t.refuse(/C2 rests on no web page/, 'brief', '--for', 'source-researcher', '--targets', 'C2')
    for (const text of ['Does PROJ-12 need it?', 'Is Fixture Author right?', 'Is src/Shipping.cs right?', 'Does react-fork need it?', 'Does db01.corp answer?', 'Is 10.1.2.3 right?', 'Can a@b.example read it?']) {
      await t.add({ questions: [{ id: 'Q1', text }] })
      await t.refuse(/contains private names/, 'brief', '--for', 'source-researcher', '--targets', 'C1')
    }
    // Identifiers may be names of a public library, so the author decides.
    await t.add({ questions: [{ id: 'Q1', text: 'Is FreeLimit a word of react-fork?', official: ['docs.example.com', 'github.com/example-org/react-fork'] }] })
    assert.match(await t.do('brief', '--for', 'source-researcher', '--targets', 'C1'), /may be internal names\. Pass the text on only if they are public: FreeLimit/)
  })

  test('names, versions and paths are recognised in every spelling', async () => {
    const root = project({ '資料/設計.md': '設計\n', 'src/Order/Fee.cs': 'x\n' })
    git(root, 'remote', 'add', 'origin', 'https://git.corp-example.test/wms/warehouse-core.git')
    git(root, '-c', 'user.name=田中 太郎', 'commit', '--allow-empty', '-qm', 'by another person')
    const head = git(root, 'rev-parse', 'HEAD'), t = await open(root)
    const web = { id: 'E1', kind: 'web', url: 'https://docs.example.com/a', title: 'Doc', quote: 'Supported since 2.0', accessed: '2026-12-01', fact: 'f' }
    const ask = text => t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text, official: ['docs.example.com', 'github.com/nodejs'], answer: 'C1' }], evidence: [web], claims: [{ id: 'C1', q: 'Q1', text: 'A supports it', supports: ['E1'] }] })
    for (const [text, name] of [['Since ' + head.slice(0, 10) + '?', head.slice(0, 10)], [head + ' と関係があるか', head], ['田中太郎さんの変更か', '田中太郎'], ['Does Order\\Fee.cs allow it?', 'Order\\Fee.cs'],
      ['Does Order/Fee.cs allow it?', 'Order/Fee.cs'], ['資料/設計.md は正しいか', '資料/設計.md'], ['See https://github.com/other-team/tool/src/Order/Fee.cs', 'src/Order/Fee.cs']]) {
      await ask(text)
      const error = await t.refuse(/contains private names/, 'brief', '--for', 'source-researcher', '--targets', 'C1')
      assert.ok(error.includes(name), error)
    }
    // A short name and an unknown ticket may be ordinary words, so a person decides. Standards are neither.
    await ask('Does WMS read UTF-8 as in OPS-12, 1234567 times, see https://github.com/nodejs/node/issues/1? 田中さんの変更か')
    assert.match(await t.do('brief', '--for', 'source-researcher', '--targets', 'C1'), /Pass the text on only if they are public: wms, 田中, OPS-12$/m)
  })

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

  test('the draft for outsiders stops at internal details', async () => {
    const root = project()
    const t = await open(root)
    await t.add(base)
    await t.refuse(/Q1\.plain is required/, 'report', '--for', 'external')
    await t.add({ questions: [{ id: 'Q1', plain: 'Members always ship free.' }] })
    await t.refuse(/Q1 is not confirmed\. Record a gap with "effect"/, 'report', '--for', 'external')
    for (const plain of ['See src/Shipping.cs', 'FreeLimit is 8000', 'Fixture Author changed it', 'since ' + git(root, 'rev-parse', '--short', 'HEAD')]) {
      await t.add({ questions: [{ id: 'Q1', plain }], gaps: [{ id: 'G1', q: 'Q1', text: 'g', needs: 'n', effect: 'The amount may change' }] })
      await t.refuse(/still contains internal details/, 'report', '--for', 'external')
    }
    const full = git(root, 'rev-parse', 'HEAD')
    for (const plain of [`版 ${full.slice(0, 10)} で変わりました`, `版 ${full.slice(0, 12)}で変わりました`, `${full}`]) { await t.add({ questions: [{ id: 'Q1', plain }] }); await t.refuse(/still contains internal details/, 'report', '--for', 'external') }
    // Only the declared owner on a shared host is public. File names, tickets and the other kind of path stop the draft as well.
    git(root, 'remote', 'add', 'origin', 'https://github.com/our-team/shop-core.git')
    for (const plain of ['See https://github.com/our-team/shop-core/issues/3', 'Fixed in OPS-12', 'Module1.vb was wrong', 'docs\\spec.md was wrong', 'Since 0a1b2c3d4 it is right']) {
      await t.add({ questions: [{ id: 'Q1', plain, official: ['github.com/nodejs'] }] })
      await t.refuse(/still contains internal details/, 'report', '--for', 'external')
    }
    await t.add({ questions: [{ id: 'Q1', plain: 'The GuestFee setting and UTF-8 files' }] })
    assert.match(await t.do('report', '--for', 'external'), /these words may be internal names\. Show them to the user: GuestFee$/m)
    // Products, amounts and declared public pages are not internal.
    await t.add({ questions: [{ id: 'Q1', plain: 'Node.js 10000000 https://docs.example.com/path/page.html', official: ['docs.example.com'] }] })
    await t.do('report', '--for', 'external')
    await t.add({ questions: [{ id: 'Q1', plain: 'Members always ship free.' }] })
    await t.do('report', '--for', 'external')
    const text = t.read('report-external.md')
    assert.match(text, /下書き[\s\S]*Members always ship free\.[\s\S]*確認が残っている点:\n\n- The amount may change/)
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
    const guide = readFileSync(join(repo, 'plugins/investigation/references/sources/history.md'), 'utf8')
    const typed = [...guide.matchAll(/^\| [^|]+ \| `git ([^`]+)` \|$/gm)].map(([, line]) => line.replace('正規表現', 'Free').replace('語', 'FreeLimit').replaceAll('<パス>', 'src/Shipping.cs').replace('<版>', 'HEAD').replace('120,145', '1,3').replaceAll("'", ''))
    assert.equal(typed.length, 7)
    for (const line of typed) { execFileSync('git', ['--no-pager', ...line.split(' ')], { cwd: root, env, stdio: 'ignore' }); assert.ok(!existsSync(marker), line) }
  })

  // On Windows a path to a share sends the name and a hash of the password of the user to that computer.
  test('settings that point to another computer are refused before Git reads them', { skip: process.platform !== 'win32' }, async () => {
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
    const root = project(), t = await open(root), outside = join(root, 'outside.txt'), file = join(t.dir, 'investigation.json'), { digest } = await import('../../plugins/investigation/references/scripts/ledger/files.mjs')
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
    const root = project(), inner = project({ 'a.txt': 'one\n', '.gitattributes': '*.txt diff=evil\n' }), slash = path => path.replaceAll('\\', '/'), marker = slash(join(root, '.git/started')), script = slash(join(root, '.git/evil.sh')), guide = readFileSync(join(repo, 'plugins/investigation/references/sources/history.md'), 'utf8')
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

  test('a column that holds secrets is known by its name, however far down a table is quoted', async () => {
    const t = await open(project()), word = n => ['maple', 'river', 'stone'][n % 3] + 'gate', row = n => `${n},guest${n},${word(n)}`
    put(t.dir, 'inputs/users.csv', 'id,name,password\n' + Array.from({ length: 600 }, (_, i) => row(i + 1)).join('\n') + '\n')
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'data', path: 'inputs/users.csv', lines: '501-502', expect: 'guest500', origin: 'operator', fact: 'f' }] })
    assert.equal(t.ledger().evidence[1].excerpt, '500,guest500,****\n501,guest501,****')
    // In a text without blank lines the table may begin far below the top. The names may be Japanese, in the encoding of an old system.
    const notes = Array.from({ length: 90 }, (_, i) => `note ${i + 1}`), rows = Array.from({ length: 600 }, (_, i) => row(i + 1).replaceAll(',', '\t')), sheet = names => [...notes, names, ...rows].join('\n') + '\n'
    put(t.dir, 'inputs/users.txt', sheet('id\tname\tpassword')); put(t.dir, 'inputs/old.txt', Buffer.concat([Buffer.from(notes.join('\n') + '\nid\tname\t'), Buffer.from([0x83, 0x70, 0x83, 0x58, 0x83, 0x8f, 0x81, 0x5b, 0x83, 0x68]), Buffer.from('\n' + rows.join('\n') + '\n')]))
    await t.add({ evidence: ['users', 'old'].map((name, i) => ({ id: `E${i + 3}`, kind: 'data', path: `inputs/${name}.txt`, lines: '591-592', expect: 'guest500', origin: 'operator', fact: 'f' })) })
    assert.deepEqual(t.ledger().evidence.slice(2).map(e => e.excerpt), Array(2).fill('500\tguest500\t****\n501\tguest501\t****'))
  })

  test('personal data in statements and saved files is hidden', async () => {
    const t = await open(project())
    put(t.dir, 'inputs/orders.csv', 'id,mail\n1,taro@example.com\n')
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'person', who: 'operator', when: 'today', quote: 'call 090-1234-5678', fact: 'f' }, { id: 'E3', kind: 'data', path: 'inputs/orders.csv', lines: 2, expect: '1,****', origin: 'operator', fact: 'f' }] })
    // The ledger keeps the expected words, so they must not be a piece of what is hidden.
    await t.reject(/"expect" is hidden in the quotation as a secret or a personal detail/, { evidence: [{ id: 'E4', kind: 'data', path: 'inputs/orders.csv', lines: 2, expect: 'taro', origin: 'operator', fact: 'f' }] })
    assert.deepEqual(t.ledger().evidence.slice(1).map(e => e.quote ?? e.excerpt), ['call ****', '1,****'])
  })

  test('neither the expected words nor a search word may be a secret', async () => {
    const value = ['zq9', 'Kx7', 'Lm2'].join(''), root = project({ 'conf/app.yml': `db_password: ${value}\nlimit: 550\n`, 'src/Key.cs': `var apiKey = "${value}shipping${value}";\nvar shipping = 550;\n` }), t = await open(root), sha = git(root, 'rev-parse', 'HEAD')
    const quote = expect => ({ ...base, evidence: [fee, { id: 'E2', path: 'conf/app.yml', lines: '1-2', expect, fact: 'f' }] })
    const error = await t.reject(/evidence\[1\]: "expect" is hidden in the quotation as a secret/, quote(value)) + await t.reject(/scans\[0\]: the search words hold a value that is hidden as a secret \(conf\/app\.yml:1\)/, { ...base, scans: [{ id: 'S1', q: 'Q1', find: value }] })
    assert.ok(!error.includes(value))
    for (const words of [{ regex: value }, { regex: value.slice(0, 6) + '.+' }, { find: value.toLowerCase(), ignoreCase: true }, { find: `password: ${value}` }, { find: ' ' + value }]) await t.reject(/scans\[0\](?:: the search words hold a value|\.find: looks like a secret)/, { ...base, scans: [{ id: 'S1', q: 'Q1', ...words }] })
    // Not even the message about a wrong line repeats it.
    assert.ok(!(await t.reject(/evidence\[0\]: "expect" is not in lines 2-2\. It is on line 1, and there it is hidden/, { ...base, evidence: [{ id: 'E2', path: 'conf/app.yml', lines: 2, expect: value, fact: 'f' }] })).includes(value))
    await t.reject(/evidence\[0\]: "expect" is hidden/, { ...base, evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf/app.yml', expect: value, fact: 'f' }] })
    // The same goes for a short value of an environment file.
    put(root, '.env.production', 'DB_PASSWORD=zq9Kx7\nLABEL=winter-sale\n')
    await t.reject(/scans\[0\]\.find: looks like a secret value/, { ...base, scans: [{ id: 'S1', q: 'Q1', find: 'zq9Kx7' }] })
    await t.add({ ...base, scans: [{ id: 'S2', q: 'Q1', find: 'winter-sale' }] })
    // An ordinary word may happen to be a small part of one.
    await t.add({ ...quote('db_password'), scans: [{ id: 'S1', q: 'Q1', find: 'shipping' }] })
    assert.ok(!(t.read('investigation.json') + t.read(t.ledger().hits)).includes(value))
  })

  test('what was hidden in a quotation does not come back in a sentence, now or later', async () => {
    // A word like this looks harmless, so only the quotation tells that it is one.
    const value = ['hunter', '2x'].join(''), root = project({ 'conf/app.yml': `db_password: ${value}\n` }), t = await open(root), quote = { id: 'E2', path: 'conf/app.yml', lines: 1, expect: 'db_password', fact: 'it is written here' }
    put(t.dir, 'inputs/a.log', `login password=${value} ok\n`)
    assert.ok(!(await t.reject(/evidence\[1\]\.fact: looks like a secret value/, { ...base, evidence: [fee, { ...quote, fact: `it says ${value}` }] })).includes(value))
    await t.add({ ...base, evidence: [fee, quote] })
    await t.reject(/gaps\[0\]\.text: looks like a secret value/, { gaps: [{ text: `why ${value}`, needs: 'ask' }] })
    const other = await open(project())
    put(other.dir, 'inputs/a.log', `login password=${value} ok\n`)
    await other.add({ ...base, evidence: [fee, { id: 'E2', kind: 'log', path: 'inputs/a.log', lines: 1, expect: 'login', origin: 'operator', fact: 'f' }] })
    await other.reject(/gaps\[0\]\.text: looks like a secret value/, { gaps: [{ text: `why ${value}`, needs: 'ask' }] })
  })

  test('requests and the subjects of commits are kept without the people and secrets in them', async () => {
    const value = ['zq9', 'Kx7', 'Lm2'].join(''), root = project(), mail = ['taro', 'example.com'].join('@')
    put(root, 'src/a.txt', 'x\n')
    const sha = commit(root, `set db_password=${value} for ${mail}`), t = await open(root)
    await t.add({ ...base, request: `${mail} (090-1234-5678) asks when shipping is free`, evidence: [fee, { id: 'E2', kind: 'commit', commit: sha, fact: 'f' }] })
    assert.equal(t.ledger().request, '**** (****) asks when shipping is free')
    assert.equal(t.ledger().evidence[1].subject, 'set db_password=**** for ****')
  })

  test('a command is recorded without the values that were typed into it', async () => {
    const value = ['zq9', 'Kx7', 'Lm2'].join(''), t = await open(project())
    put(t.dir, 'evidence/out.txt', 'ok\n')
    const ran = command => ({ ...base, evidence: [fee, { id: 'E2', kind: 'run', path: 'evidence/out.txt', lines: 1, expect: 'ok', command, where: 'local copy', approved: 'user', fact: 'f' }] })
    for (const command of [`tool --password ${value}`, `curl -u admin:${value} http://localhost/x`, `mysql -u root -p${value}`, `PGPASSWORD=${value} psql`]) assert.ok(!(await t.reject(/command: looks like a secret value/, ran(command))).includes(value))
    await t.add(ran('tool --password $DB_PASSWORD -p 8080'))
  })

  test('the values of every environment file are known, wherever it lies', async () => {
    const [nested, handed] = ['nested', 'handed'].map(name => name + 'Va1ue77'), root = project({ '.gitignore': '/.agent/.local/\n.env\n', 'usage.txt': `the token in use is ${nested} today\n` }), t = await open(root)
    put(root, 'backend/.env', `API_TOKEN=${nested}\n`); put(t.dir, 'inputs/.env.production', `API_TOKEN=${handed}\n`); put(t.dir, 'inputs/app.log', `1 key ${nested} ok\n2 key ${handed} ok\n`)
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'log', path: 'inputs/app.log', lines: '1-2', expect: 'key', origin: 'operator', fact: 'f' }, { id: 'E3', path: 'usage.txt', lines: 1, expect: 'token in use', fact: 'f' }] })
    assert.deepEqual(t.ledger().evidence.slice(1).map(e => e.excerpt), ['1 key **** ok\n2 key **** ok', 'the token in use is **** today'])
    for (const value of [nested, handed]) await t.reject(/fact: looks like a secret value/, { evidence: [{ ...fee, id: 'E9', fact: 'the token is ' + value }] })
  })

  test('versions and usual files are public, and the own ones are recognised however they are written', async () => {
    const root = project({ 'db/nightly-export.sql': 'x\n', '資料/出荷仕様.md': 'x\n', 'package.json': '{}\n' })
    git(root, 'remote', 'add', 'origin', 'https://git.corp-example.test:8443/acme-shop-core/' + encodeURIComponent('受注管理') + '.git'); git(root, 'remote', 'add', 'mirror', 'git@github.com:acme-team/shop-mirror.git')
    put(root, '.gitignore', '/.agent/.local/\n/config/\n'); put(root, 'config/shop-local.json', '{}\n')
    const t = await open(root), web = { id: 'E1', kind: 'web', url: 'https://docs.example.com/a', title: 'Doc', quote: 'Supported since 2.0', accessed: '2026-12-01', fact: 'f' }
    const ask = async (text, more = {}) => { await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text, official: ['docs.example.com'], public: ['none'], answer: 'C1', ...more }], evidence: [web], claims: [{ id: 'C1', q: 'Q1', text: 'A supports it', supports: ['E1'] }] }); return run(root, 'brief', '--task', t.task, '--for', 'source-researcher', '--targets', 'C1') }
    for (const text of ['Does react@18.2.0 work with next@15.1.0-canary.3?', 'When is .env.local read, and .env.production.local?', 'Is settings.local.json read?', 'Does Tomcat use port 8443?', 'What is C:\\Program Files\\nodejs\\node.exe?', 'Does /home/user/app work?', 'What goes into package.json?']) assert.doesNotMatch((await ask(text)).out, /may be internal names/, text)
    for (const [text, name] of [['Is C:\\work\\shop\\a.txt right?', 'C:\\work\\shop\\a.txt'], ['Is /home/taro/shop right?', '/home/taro/shop'], ['Is nightly-export.sql right?', 'nightly-export.sql'], ['出荷仕様.md は正しいか', '出荷仕様.md'], ['受注管理の仕様か', '受注管理'], ['Is config/shop-local.json right?', 'config/shop-local.json'], ['Does db01.shop.local answer?', 'db01.shop.local'], ['Ask taro@acme.example', 'taro@acme.example']]) {
      const { err } = await ask(text)
      assert.ok(err.includes('contains private names: ') && err.includes(name), text + err)
    }
    for (const [text, shown] of [['Is Acme Shop Core fast?', 'Acme Shop Core'], ['Is acmeShopCore fast?', 'acmeShopCore']]) assert.ok((await ask(text)).out.includes('only if they are public: ' + shown), text)
    // "github.com" as an official place opens every project there but the own one. Naming the owner is a decision.
    const page = 'See https://github.com/acme-team/shop-mirror/issues/3'
    assert.match((await ask(page, { official: ['docs.example.com', 'github.com'] })).err, /private names: acme-team, shop-mirror/)
    assert.equal((await ask('See https://github.com/nodejs/node/issues/3', { official: ['docs.example.com', 'github.com'] })).code, 0)
    assert.equal((await ask(page, { official: ['docs.example.com', 'github.com/acme-team/shop-mirror'] })).code, 0)
    // What the user allowed passes and is named. A long list says how much of it is missing.
    const told = await ask('Is nightly-export.sql right?', { public: ['nightly-export.sql', 'not used'] })
    assert.equal(told.code, 0); assert.match(told.out, /^declared public: nightly-export\.sql\. Tell the user$/m)
    assert.match((await ask(Array.from({ length: 23 }, (_, i) => 'OPS-' + (100 + i)).join(' '))).out, /OPS-119 and 3 more$/m)
    // The draft for outsiders goes by the same list.
    const draft = async (plain, more = {}) => { await t.add({ questions: [{ id: 'Q1', text: 'Is it supported?', plain, ...more }], gaps: [{ id: 'G1', q: 'Q1', text: 'g', needs: 'n', effect: 'e' }] }); return run(root, 'report', '--task', t.task, '--for', 'external') }
    for (const plain of ['Model KX-2000 ships free', 'Write to help@acme.example', 'See 出荷仕様.md']) assert.match((await draft(plain)).err, /still contains internal details: .*ask the user and write it under "public"/, plain)
    const allowed = await draft('Model KX-2000 ships free. Write to help@acme.example', { public: ['KX-2000', 'help@acme.example'] })
    assert.equal(allowed.code, 0, allowed.err); assert.match(allowed.out, /^declared public: KX-2000, help@acme\.example\. Show them to the user as well$/m)
    await t.add({ evidence: [{ ...fee, id: 'E7' }, { id: 'E8', kind: 'person', who: 'o', when: 't', quote: 'x', fact: 'f' }] })
    assert.equal((await draft('Pay with PayPal on an iPhone')).code, 0)
  })

  test('public names pass, and names of the project are at least shown', async () => {
    const root = project({ 'src/Order/AcmeLedgerPosting.cs': 'x\n', 'config/database.yml': 'pool: 5\n' })
    for (const name of ['Will', 'Jiro Kanzaki', '山田太郎']) git(root, '-c', 'user.name=' + name, 'commit', '--allow-empty', '-qm', 'by ' + name)
    put(root, 'internal/tools/sync.ps1', 'x\n')
    const t = await open(root), web = { id: 'E1', kind: 'web', url: 'https://docs.example.com/a', title: 'Doc', quote: 'Supported since 2.0', accessed: '2026-12-01', fact: 'f' }
    const ask = async text => { await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text, official: ['docs.example.com'], answer: 'C1' }], evidence: [web], claims: [{ id: 'C1', q: 'Q1', text: 'A supports it', supports: ['E1'] }] }); return run(root, 'brief', '--task', t.task, '--for', 'source-researcher', '--targets', 'C1') }
    for (const text of ['Does Redis bind to 127.0.0.1?', 'Is host.docker.internal available?', 'Does kubernetes.default.svc.cluster.local resolve?', 'Is Microsoft.Data.SqlClient 10.1.0.0 supported?', 'Does it follow SHA-256 and GPT-4?']) assert.doesNotMatch((await ask(text)).out, /may be internal names/, text)
    for (const [text, shown] of [['Did Kanzaki change it?', 'Kanzaki'], ['山田さんの変更か', '山田'], ['Will Node.js keep fetch?', 'Will'], ['Is AcmeLedgerPosting right?', 'AcmeLedgerPosting'], ['Does db01.acme.co.jp answer?', 'db01.acme.co.jp'], ['Is #4821 fixed?', '#4821'], ['What is the pool in config/database.yml?', 'config/database.yml']]) assert.ok((await ask(text)).out.includes('public: ' + shown), text)
    // A page that the ledger cites is public, whoever runs it.
    await t.add({ evidence: [{ ...web, id: 'E2', url: 'https://blog.example.net/a' }], claims: [{ id: 'C2', q: 'Q1', text: 'A blog says so too', supports: ['E2'] }] })
    assert.doesNotMatch(await ok(root, 'brief', '--task', t.task, '--for', 'source-researcher', '--targets', 'C2'), /blog\.example\.net, |public: blog/)
    for (const text of ['Did Jiro Kanzaki change it?', 'Is internal/tools/sync.ps1 right?', 'Does orders.shop.svc.cluster.local answer?']) assert.match((await ask(text)).err, /contains private names/, text)
    // Outside the team nobody needs the name of a class, and a product is no ticket.
    const draft = async plain => { await t.add({ questions: [{ id: 'Q1', text: 'Is it supported?', plain }], gaps: [{ id: 'G1', q: 'Q1', text: 'g', needs: 'n', effect: 'e' }] }); return run(root, 'report', '--task', t.task, '--for', 'external') }
    assert.match((await draft('AcmeLedgerPosting was wrong')).err, /internal details: AcmeLedgerPosting/)
    for (const plain of ['Written with GPT-4 after COVID-19, see FIPS-140.', 'Connect to 127.0.0.1 on your own PC.']) assert.equal((await draft(plain)).code, 0, plain)
  })
})
