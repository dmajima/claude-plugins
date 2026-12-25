// The course of an investigation, from the first command to the report.
import assert from 'node:assert/strict'
import { execFile, execFileSync } from 'node:child_process'
import { chmodSync, cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, join } from 'node:path'
import { describe, test } from 'node:test'
import { base, commit, fails, fee, git, ok, open, project, put, q, repo, result, run, source } from './helper.mjs'

describe('ledger', { concurrency: 8 }, () => {
  test('a lock that a stopped command has left behind holds nobody up', async () => {
    const root = project(), t = await open(root), lock = join(t.dir, 'investigation.json.lock'), { hostname } = await import('node:os')
    const gone = await new Promise(resolve => { const child = execFile(process.execPath, ['-e', '0'], () => resolve(child.pid)) })
    mkdirSync(lock); writeFileSync(join(lock, 'pid'), `${gone} ${hostname()}`); await t.add(base); assert.ok(!existsSync(lock)); assert.deepEqual(readdirSync(t.dir).filter(name => name.includes('.lock')), [])
    // Nobody here can tell whether a process of another machine is still at work.
    mkdirSync(lock); writeFileSync(join(lock, 'pid'), `${gone} another-machine`); await t.reject(new RegExp(`investigation\\.json\\.lock is held by process ${gone} for \\d+ s\\. Remove the folder only if that process is gone`), { title: 'x' })
  })

  // Search tools of the hosts obey this file. With "*" they would find nothing in a log that was put under inputs/.
  test('the rule that hides the work folder speaks about its first level only', async () => {
    const root = project({}, { ignore: false }), t = await open(root); put(t.dir, 'inputs/app.log', 'FreeLimit\n')
    assert.match(readFileSync(join(root, '.agent/.local/.gitignore'), 'utf8'), /^\/\*$/m); assert.equal(git(root, 'status', '--porcelain', '--untracked-files=all'), '')
  })

  test('the work folder keeps itself out of every commit, without a change to the settings', async () => {
    const root = project({}, { ignore: false }), settings = () => ['.gitignore', '.git/info/exclude', '.git/config'].map(path => existsSync(join(root, path)) && readFileSync(join(root, path), 'utf8')), before = settings(), t = await open(root)
    await t.add(base)
    assert.equal(git(root, 'status', '--porcelain', '--untracked-files=all'), '')
    git(root, 'add', '-A'); assert.equal(git(root, 'diff', '--cached', '--name-only'), '')
    assert.deepEqual(settings(), before)
    // A project that excludes the folder already gets no file for it.
    const ready = project(); await open(ready); assert.deepEqual(readdirSync(join(ready, '.agent/.local')), ['work'])
    // Somebody else's rule in that place is left alone, and so are files that Git tracks.
    const other = project({}, { ignore: false }); put(other, '.agent/.local/.gitignore', '*.tmp\n')
    await fails(/a rule of this repository brings \.agent\/\.local\/ back into Git\. Ask the user/, other, 'start', '--topic', 't')
    assert.equal(readFileSync(join(other, '.agent/.local/.gitignore'), 'utf8'), '*.tmp\n')
    if (process.platform !== 'win32' && process.getuid()) { const closed = project(); chmodSync(closed, 0o555); try { await fails(/cannot make the folder .+\.agent \(EACCES\)\. Without it there is no ledger/, closed, 'start', '--topic', 't') } finally { chmodSync(closed, 0o755) } }
    const tracked = project()
    put(tracked, '.agent/.local/x', 'x')
    git(tracked, 'add', '-f', '.agent/.local/x')
    await fails(/already tracks/, tracked, 'start', '--topic', 't')
  })

  test('numbers tasks, writes the shared progress heading and joins an existing task', async () => {
    const root = project({ 'CLAUDE.md': 'x' })
    const first = await open(root), second = await open(root, '--depth', 'deep', '--previous', first.task)
    assert.deepEqual([first.task.slice(8), second.task.slice(8)], ['_01_t', '_02_t'])
    assert.match(first.out, /instruction files in the target: CLAUDE\.md/)
    assert.ok(first.read('progress.md').includes(`- 対象ブランチ／基準コミット　main / ${git(root, 'rev-parse', 'HEAD')}\n`))
    assert.deepEqual([second.ledger().depth, second.ledger().previous], ['deep', first.task])
    put(root, '.agent/.local/work/20260101_01_other/progress.md', 'mine\n')
    await ok(root, 'start', '--task', '20260101_01_other')
    assert.equal(readFileSync(join(root, '.agent/.local/work/20260101_01_other/progress.md'), 'utf8'), 'mine\n')
    await fails(/already has a ledger/, root, 'start', '--task', '20260101_01_other')
    await fails(/topic may contain/, root, 'start', '--topic', '../x')
    await fails(/no such task/, root, 'show', '--task', '20260101_02_none')
    await fails(/invalid task ID/, root, 'show', '--task', '../../x')
    const t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'a' }, { id: 'Q2', type: 'explain', text: 'b' }], claims: [{ id: 'C1', q: 'Q1', text: 'It is free', supports: [] }] }); await t.refuse(/^there is no question Q9\. This ledger has: Q1, Q2$/m, 'show', '--q', 'Q9')
    // What was forgotten is named, also where the rest of the entry would be used.
    await t.reject(/^claims\[0\]\.text: is required$/m, { claims: [{ id: 'C2', q: 'Q1', supports: [] }] }); await t.reject(/^scans\[0\]\.q: is required$/m, { scans: [{ id: 'S1', find: 'limit' }] })
    await fails(/--notes does not belong to list\. list takes --root$/m, root, 'list', '--notes', 'x'); await fails(/^Unknown option '--external'\. report takes --task, --for, --root$/m, root, 'report', '--external'); await fails(/^Option '--task' argument is ambiguous\. show takes --task, --q, --state, --limit, --root$/m, root, 'show', '--task'); await fails(/^Unknown option '--bar'\. Use one of: start, copy, add, /m, root, 'foo', '--bar', '1')
  })

  test('copies the quotation, records the version and leaves the source alone', async () => {
    const root = project()
    const t = await open(root)
    const out = await t.add(base)
    assert.match(out, /^E1 src\/Shipping\.cs:4-6 \| var limit/m)
    assert.match(out, /^Q1 \[explain\] answered likely$/m)
    const e = t.ledger().evidence[0]
    assert.equal(e.excerpt, source.split('\n').slice(3, 6).join('\n'))
    assert.deepEqual([e.commit, e.nature, e.encoding, e.copies], [git(root, 'rev-parse', 'HEAD'), 'code', 'utf-8', 1])
    assert.equal(git(root, 'status', '--porcelain'), '')
  })

  test('reports every mistake at once and changes nothing', async () => {
    const t = await open(project())
    const before = t.read('investigation.json')
    const error = await t.reject(/evidence\[0\]: "Nowhere" is not in lines 4-6 or anywhere nearby/, { evidence: [{ ...fee, expect: 'Nowhere' }, { ...fee, id: 'E2', lines: '1' }, { ...fee, id: 'E3', path: 'none.cs' }, { ...fee, id: 'E4', lines: '8-9' }, { id: 'E5', fact: 'x' }],
      claims: [{ id: 'C1', q: 'Q9', text: 't', supports: ['E1', 'E8'] }], sort: [{ q: 'Q1', match: '**', as: 'in' }] })
    for (const pattern of [/evidence\[1\]: "FreeLimit" is not in lines 1-1\. It is on line 4/, /evidence\[2\]: file not found: none\.cs/, /evidence\[3\]: lines 8-9 are past the end \(the last line is 8\)/,
      /evidence\[4\]: path is required/, /C1\.q: Q9 does not exist/, /C1\.supports: E8 does not exist/, /sort\[0\]: matches no hit/]) assert.match(error, pattern)
    assert.doesNotMatch(error, /E1 does not exist/)
    await t.reject(/evidence\[0\]\.line: unknown field\. Allowed: .*lines/, { evidence: [{ ...fee, line: 3 }] })
    // An object in the place of a word, even one that looks like it could be read as a word
    for (const [notes, place] of [[{ repos: { name: { toString: 'x' } } }, 'repos\\[0\\]\\.name: must be a short lower-case name'], [{ evidence: [{ ...fee, accessed: { toString: 'x' } }] }, 'evidence\\[0\\]\\.accessed: must be a date'], [{ evidence: [{ ...fee, accessed: '2026/01/31' }] }, 'evidence\\[0\\]\\.accessed: must be a date']]) await t.reject(new RegExp(place), notes)
    await t.reject(/notes are not valid JSON/, '{ "a": ')
    await t.reject(/control character/, '{ "evidence": [{ "id": "E1", "path": "src\\bin.cs", "lines": 1, "expect": "abc", "fact": "f" }] }')
    await t.reject(/must be one of: explain/, { questions: [{ ...q, type: 'why' }] })
    await t.refuse(/invalid path/, 'add', '--notes', '../x.json')
    assert.equal(t.read('investigation.json'), before)
  })

  test('accepts slips that cannot be misread', async () => {
    const root = project()
    const t = await open(root)
    assert.match(t.out, /copy the shape of .*\/templates\/\{evidence,cause,impact\}\.json/)
    put(t.dir, 'inputs/a.log', 'fee was 550\n')
    const log = { kind: 'log', lines: 1, expect: 'fee was', origin: 'operator', fact: 'f' }
    const out = await t.add({ title: ['Shipping'], request: 'r', questions: { ...q, answer: ['C1'] }, claims: { id: 'C1', text: 't', supports: 'E1' }, gaps: [{ text: 'a', needs: 'n' }, { text: 'b', needs: 'n' }],
      evidence: [{ ...fee, path: join(root, 'src/Shipping.cs'), lines: [4, 6] }, { ...log, id: 'E2', path: `.agent/.local/work/${t.task}/inputs/a.log` }, { ...log, id: 'E3', path: join(t.dir, 'inputs/a.log') }] })
    assert.match(out, /^E1 src\/Shipping\.cs:4-6 [\s\S]*^E2 inputs\/a\.log:1 [\s\S]*^E3 inputs\/a\.log:1 [\s\S]*answered likely/m)
    assert.deepEqual([t.ledger().claims[0].q, t.ledger().gaps.map(g => g.id)], ['Q1', ['G1', 'G2']])
    put(t.dir, 'workspace/abs.json', '{ "next": [{ "text": "x" }] }')
    await t.do('add', '--notes', join(t.dir, 'workspace/abs.json'))
    await t.add({ questions: [{ id: 'Q2', type: 'explain', text: 'other' }] })
    await t.reject(/claims\[0\]\.q: is required/, { claims: [{ id: 'C2', text: 't', supports: ['E1'] }] })
    await t.reject(/path must be relative/, { evidence: [{ ...fee, id: 'E9', path: join(repo, 'README.md') }] })
  })

  test('reads Windows line ends, Shift_JIS, old versions and uncommitted text', async () => {
    const text = 'a\r\nvar 送料 = 0;\r\nb\r\n'
    const bytes = Buffer.from([...text].flatMap(c => ({ 送: [0x91, 0x97], 料: [0x97, 0xbf] })[c] ?? [c.charCodeAt(0)]))
    const root = project({ 'sjis.cs': bytes })
    const old = git(root, 'rev-parse', 'HEAD')
    put(root, 'src/Shipping.cs', source.replace('550', '660'))
    put(root, 'new.cs', 'untracked line\n')
    const t = await open(root)
    const out = await t.add({ ...base, evidence: [{ id: 'E1', path: 'sjis.cs', lines: 2, expect: '送料', fact: 'f' }, { id: 'E2', path: 'src/Shipping.cs', lines: 6, expect: '660', fact: 'f' },
      { id: 'E3', path: 'src/Shipping.cs', lines: 6, expect: '550', at: 'main', fact: 'f' }, { id: 'E4', path: 'new.cs', lines: 1, expect: 'untracked', fact: 'f' }] })
    const [a, b, c, d] = t.ledger().evidence
    assert.deepEqual([a.excerpt, a.encoding, a.commit], ['var 送料 = 0;', 'shift_jis', old])
    assert.deepEqual([b.commit, c.commit, c.pinned, d.commit], [null, old, true, null])
    assert.match(out, /^E2 .*\(uncommitted\)/m)
    await t.reject(/not a file in main/, { evidence: [{ id: 'E5', path: 'new.cs', lines: 1, expect: 'untracked', at: 'main', fact: 'f' }] })
    await t.reject(/unknown revision/, { evidence: [{ id: 'E5', path: 'new.cs', lines: 1, expect: 'untracked', at: 'nope', fact: 'f' }] })
    await t.reject(/invalid revision name/, { evidence: [{ id: 'E5', path: 'new.cs', lines: 1, expect: 'untracked', at: '--all', fact: 'f' }] })
  })

  test('history, run, log and data evidence carry their own conditions', async () => {
    const root = project()
    put(root, 'src/Shipping.cs', source.replace('5000)', '6000)'))
    const changed = commit(root, 'raise the limit')
    const t = await open(root)
    put(t.dir, 'evidence/run.txt', 'start\nexpected 0 but was 550\nend\n')
    put(t.dir, 'inputs/app.log', Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from('ok\r\nERROR for taro@example.com\r\n', 'utf16le')]))
    const good = { commit: { id: 'E1', kind: 'commit', commit: changed.slice(0, 10), path: 'src/Shipping.cs', expect: '6000', fact: 'f' },
      run: { id: 'E2', kind: 'run', path: 'evidence/run.txt', lines: 2, expect: 'but was 550', command: 'dotnet test', where: 'local copy, in-memory DB', approved: 'user, today', fact: 'f' },
      log: { id: 'E3', kind: 'log', path: 'inputs/app.log', lines: 2, expect: 'ERROR', origin: 'operator, 2026-12-01', fact: 'f' } }
    await t.add({ ...base, evidence: Object.values(good) })
    const [c, r, l] = t.ledger().evidence
    assert.equal(c.subject, 'raise the limit')
    assert.match(c.excerpt, /^-.*5000[\s\S]*^\+.*6000/m)
    assert.equal(r.excerpt, 'expected 0 but was 550')
    assert.equal(l.excerpt, 'ERROR for ****')
    for (const field of ['command', 'where', 'approved']) await t.reject(new RegExp(field + ' is required for kind run'), { evidence: [{ ...good.run, id: 'E9', [field]: undefined }] })
    // Nothing that was written is dropped in silence: a revision on a plain file used to quote the present file.
    await t.reject(/kind file does not use "commit"\. To quote a file as it was, write the version in "at"/, { evidence: [{ ...fee, id: 'E9', commit: 'HEAD' }] })
    await t.reject(/kind log does not use "at"/, { evidence: [{ ...good.log, id: 'E9', at: 'HEAD' }] })
    await t.reject(/"6000" is not in the subject of the commit\. Add "path"/, { evidence: [{ ...good.commit, id: 'E9', path: undefined }] })
    await t.reject(/put the file under inputs\/ or evidence\//, { evidence: [{ ...good.log, id: 'E9', path: 'progress.md' }] })
    await t.reject(/does not change docs\/spec\.md/, { evidence: [{ ...good.commit, id: 'E9', path: 'docs/spec.md' }] })
    put(t.dir, 'inputs/app.log', 'other\n')
    assert.match(await t.do('recheck'), /^E3 changed: inputs\/app\.log:2$/m)
  })

  test('keeps every hit, and an unsorted hit keeps the question open', async () => {
    const root = project({ 'web/a.js': 'use("FreeLimit")\n', 'tests/a.cs': 'FreeLimit\nFreeLimit\n' })
    const t = await open(root)
    const out = await t.add({ ...base, questions: [{ ...q, type: 'impact', answer: 'C1' }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }, { id: 'S2', q: 'Q1', find: 'Shipping' }],
      claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'These are all places', supports: ['S1', 'S2'] }] })
    assert.match(out, /^S1 5 hit\(s\), \d+ file\(s\) searched, 5 new$/m)
    assert.match(out, /partial likely \| todo: 6 hit\(s\) unsorted/)
    assert.match(await t.do('show', '--q', 'Q1'), /^Q1 unsorted: 6 hit\(s\) in 4 file\(s\)\napp\.config \(1\)\n {2}1: /)
    await t.reject(/reason is required/, { sort: [{ q: 'Q1', match: 'tests/**', as: 'out' }] })
    await t.add({ sort: [{ q: 'Q1', match: 'tests/**', as: 'out', reason: 'test code' }, { q: 'Q1', match: '**', as: 'in', label: 'use', unsorted: true }] })
    assert.equal((await t.do('show', '--q', 'Q1', '--state', 'out')).split('\n')[0], 'Q1 out: 2 hit(s) in 1 file(s)')
    // New code appears: the same search finds it, and it must be sorted before the list is complete again.
    put(root, 'web/b.js', 'FreeLimit\n')
    assert.match(await t.do('recheck'), /^S1 5 -> 6 hit\(s\)\n {2}\+ web\/b\.js:1 FreeLimit$/m)
    assert.match(await t.add({ scans: [{ find: 'FreeLimit', id: 'S1', q: 'Q1' }] }), /^S1 6 hit\(s\), \d+ file\(s\) searched, 1 new[\s\S]*1 hit\(s\) unsorted/m)
    // Leaving out more is the same search. Anything else needs its own name.
    assert.match(await t.add({ scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit', not: ['tests'] }] }), /^S1 4 hit\(s\)/m)
    for (const other of [{ find: 'Other', not: ['tests'] }, { find: 'FreeLimit', not: [] }, { find: 'FreeLimit', not: ['tests'], in: ['web'] }]) await t.reject(/used for a different search/, { scans: [{ id: 'S1', q: 'Q1', ...other }] })
    // Searching again without a word about it leaves out the same paths.
    assert.match(await t.add({ scans: [{ id: 'S1', find: 'FreeLimit' }] }), /^S1 4 hit\(s\)/m)
  })

  test('a review counts only for the claim that was asked about', async () => {
    const t = await open(project())
    await t.add(base)
    await t.reject(/no brief B1 was issued/, { reviews: [result('B1', 'C1', 'upheld')] })
    const out = await t.do('brief', '--for', 'claim-refuter')
    assert.match(out, /^B1 for claim-refuter: C1$/m)
    const request = t.read('workspace/brief-B1.md')
    assert.ok(request.includes('Members always ship free') && request.includes('src/Shipping.cs:4-6'))
    assert.doesNotMatch(request, /members pay nothing|likely|confirmed|有力|確定/)
    await t.reject(/did not ask about C2/, { claims: [{ id: 'C2', q: 'Q1', text: 't', supports: ['E1'] }], reviews: [result('B1', 'C2', 'upheld')] })
    await t.reject(/tried and opened are required/, { reviews: [{ brief: 'B1', target: 'C1', verdict: 'upheld' }] })
    await t.reject(/cannot have a counterexample/, { reviews: [result('B1', 'C1', 'upheld', { counter: [{ path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'f' }] })] })
    await t.reject(/claims\[0\]\.text: cannot be withdrawn after a review/, { claims: [{ id: 'C1', text: 'Everyone ships free' }], reviews: [result('B1', 'C1', 'upheld')] })
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /answered confirmed/)
    await t.reject(/already has a result/, { reviews: [result('B1', 'C1', 'upheld')] })
    await t.refuse(/nothing to review/, 'brief', '--for', 'claim-refuter')
  })

  test('a reviewed claim cannot be reworded, and a counterexample cannot be dropped', async () => {
    const t = await open(project())
    await t.add(base)
    await t.do('brief', '--for', 'claim-refuter')
    const out = await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'non-members pay' }] })] })
    assert.match(out, /^C1 counterexample recorded as E2$/m)
    assert.match(out, /Q1 \[explain\] open refuted/)
    for (const change of [{ text: 'Members ship free in most cases' }, { supports: [] }, { role: 'documented' }]) await t.reject(/cannot be withdrawn after a review\. Write a new claim with "replaces": "C1"/, { claims: [{ id: 'C1', ...change }] })
    await t.reject(/a reviewed claim or an objection already uses this ID/, { evidence: [{ ...fee, lines: 4 }] })
    // The counterexample itself is not to be replaced by something weaker.
    await t.reject(/evidence\[0\]: a reviewed claim or an objection already uses this ID/, { evidence: [{ id: 'E2', path: 'docs/spec.md', lines: 1, expect: 'free', fact: 'f' }] })
    await t.reject(/a counterexample cannot settle itself/, { claims: [{ id: 'C1', settled: [{ against: 'E2', by: ['E2'], why: 'w' }] }] })
    await t.add({ questions: [{ id: 'Q1', answer: 'C2' }], claims: [{ id: 'C2', q: 'Q1', text: 'Only members always ship free', supports: ['E1', 'E2'], replaces: 'C1' }] })
    await t.reject(/already replaced by C2/, { claims: [{ id: 'C3', q: 'Q1', text: 't', supports: ['E1'], replaces: 'C1' }] })
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B2 for claim-refuter: C2$/m)
    assert.match(await t.add({ reviews: [result('B2', 'C2', 'upheld')] }), /answered confirmed/)
    await t.do('report')
    assert.match(t.read('report.md'), /書き直した主張（右が今の文）: C1 → C2。/)
    assert.doesNotMatch(t.read('report.md'), /検討して退けた見方|Members always ship free/)
  })

  test('against, depends and lower can be added but not taken back', async () => {
    const t = await open(project())
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'person', who: 'operator', when: '2026-12', quote: 'it was charged', fact: 'f' }],
      claims: [{ ...base.claims[0], against: ['E2'], depends: ['rank in the DB'], lower: { to: 'likely', why: 'w' }, check: 'ask' }] })
    for (const change of [{ against: [] }, { depends: [] }, { lower: { to: 'likely', why: 'other' }, depends: ['else'] }]) await t.reject(/cannot be withdrawn/, { claims: [{ id: 'C1', ...change }] })
    await t.add({ claims: [{ id: 'C1', lower: { to: 'guess', why: 'less sure' } }] })
    await t.reject(/lower: cannot be withdrawn/, { claims: [{ id: 'C1', lower: { to: 'likely', why: 'surer' } }] })
  })

  test('a deep investigation needs two different views', async () => {
    const t = await open(project(), '--depth', 'deep')
    await t.add(base)
    await t.refuse(/needs two views/, 'brief', '--for', 'claim-refuter')
    await t.do('brief', '--for', 'claim-refuter', '--lens', 'support')
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /needs review by claim-refuter \(1\/2\)/)
    await t.refuse(/nothing to review/, 'brief', '--for', 'claim-refuter', '--lens', 'support')
    await t.do('brief', '--for', 'claim-refuter', '--lens', 'counter')
    assert.match(await t.add({ reviews: [result('B2', 'C1', 'upheld')] }), /answered confirmed/)
    await t.reject(/depth: cannot be lowered/, { depth: 'standard' })
  })

  test('the ledger accepts exactly what each request asks for', async context => {
    const root = mkdtempSync(join(tmpdir(), 'inv-'))
    context.after(() => rmSync(root, { recursive: true, force: true }))
    put(root, 'a.txt', 'x\n')
    const t = await open(root)
    await t.add({ title: 'Compare', request: 'r', questions: [{ id: 'Q1', type: 'compare', text: 'Which one?', matrix: { criteria: [{ id: 'X1', text: 'c', must: true }], options: [{ id: 'O1', text: 'A', official: ['example.com'] }, { id: 'O2', text: 'B' }] } }] })
    const shapes = text => [...text.matchAll(/```json\n([\s\S]*?)\n```/g)].map(m => JSON.parse(m[1].replace(/"verdict": "[^"]+"/, '"verdict": "undecided"')))
    const [found] = shapes(await t.do('brief', '--for', 'source-researcher', '--q', 'Q1'))
    assert.match(await t.add(found), /^E1 https:\/\/example\.com\/page$/m)
    assert.deepEqual([t.ledger().evidence.map(e => e.id), t.ledger().gaps.map(g => g.q)], [['E1'], ['Q1']])
    await t.add({ ...found, claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 'A', supports: ['E1'] }], questions: [{ id: 'Q1', answer: 'C1' }] })
    assert.deepEqual(t.ledger().evidence.map(e => e.id), ['E1', 'E2'])
    const [checked] = shapes(await t.do('brief', '--for', 'source-researcher', '--targets', 'C1'))
    assert.match(await t.add(checked), /^C1 counterexample recorded as E3$/m)
    await t.reject(/every criterion and option needs an id and a text/, { questions: [{ id: 'Q1', matrix: { options: [{ id: 'O3' }] } }] })
    // Outside Git, the name of the folder is private too.
    await t.add({ questions: [{ id: 'Q1', text: 'Does ' + basename(root) + ' need A?' }] })
    await t.refuse(/contains private names: inv-/, 'brief', '--for', 'source-researcher', '--targets', 'C1')
    await t.do('report')
    // What the table does not know is open, and the chapter below it says so.
    const blanks = async (pick, cells) => { await t.add({ questions: [{ id: 'Q1', matrix: { criteria: [{ id: 'X1', text: 'runs here', must: true }, { id: 'X2', text: 'is fast' }], options: [{ id: 'O1', text: 'A' }, { id: 'O2', text: 'B' }], cells, pick } }] }); await t.do('report'); return /^## 分かっていないこと\n\n([^]*?)\n\n## /m.exec(t.read('report.md'))[1].split('\n').filter(row => /比較で不明/.test(row)) }, known = (c, o) => ({ c, o, text: 'yes', by: ['E1'] }), blank = (c, o, unknown) => ({ c, o, unknown })
    assert.deepEqual(await blanks('O1', [known('X1', 'O1'), blank('X1', 'O2', 'not said'), blank('X2', 'O1', 'no numbers'), blank('X2', 'O2', 'no page')]), ['| 比較で不明: runs here（B: not said） | 動かして確かめるか、提供元に聞く | Q1 の推奨が変わる可能性がある |', '| 比較で不明: is fast（A: no numbers、B: no page） | 動かして確かめるか、提供元に聞く | Q1 の推奨が変わる可能性がある |'])
    assert.deepEqual(await blanks('O2', [known('X1', 'O1'), blank('X1', 'O2', 'not said'), known('X2', 'O1'), known('X2', 'O2')]), ['| 比較で不明: runs here（B: not said） | 動かして確かめるか、提供元に聞く | 必須の基準なので、Q1 の推奨を確定できない |'])
    assert.deepEqual(await blanks('O1', [known('X1', 'O1'), known('X1', 'O2'), known('X2', 'O1'), known('X2', 'O2')]), [])
    assert.match(t.read('report.md'), /（書き写し。機械では照合していない）[\s\S]*Webの引用は書き写しで、原本との照合はしていない/)
    const code = await open(project())
    await code.add(base)
    await code.do('brief', '--for', 'claim-refuter')
    const [review] = shapes(code.read('workspace/brief-B1.md'))
    put(code.dir, '../../../../src/other.cs', 'a\n'.repeat(12) + '範囲内にある短い語\n' + 'a\n'.repeat(12))
    assert.match(await code.add(review), /^C1 counterexample recorded as E2$/m)
  })

  test('the rival analyst sees the symptom and not the suspected cause', async () => {
    const t = await open(project())
    await t.add({ ...base, claims: [{ id: 'C1', q: 'Q1', role: 'cause', text: 'The limit is wrong', supports: ['E1'] }] })
    await t.refuse(/record the symptom first/, 'brief', '--for', 'rival-analyst', '--q', 'Q1')
    put(t.dir, 'inputs/a.log', 'fee was 550\n')
    await t.add({ evidence: [{ id: 'E2', kind: 'log', path: 'inputs/a.log', lines: 1, expect: 'fee was', origin: 'operator', fact: 'SUSPICION' }] })
    await t.do('brief', '--for', 'rival-analyst', '--q', 'Q1')
    const text = t.read('workspace/brief-B1.md')
    assert.ok(text.includes('fee was 550'))
    assert.doesNotMatch(text, /The limit is wrong|SUSPICION|Shipping\.cs/)
  })

  test('the report puts the answer first and explains its words', async () => {
    const t = await open(project())
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', plain: 'In plain words', assumed: ['Members are signed in'], checks: [{ id: 'K1', text: 'k', by: ['G1'] }, { id: 'K2', text: 'k2', by: ['C1'] }] }, { id: 'Q2', type: 'explain', text: 'Second?', answer: 'C3' }],
      claims: [...base.claims, { id: 'C2', q: 'Q1', text: 'Overnight orders differ', supports: ['E1'], check: 'ask the operator' }, { id: 'C3', q: 'Q2', text: 'Perhaps yes', supports: [], check: 'look at the DB' }],
      gaps: [{ q: 'Q1', text: 'Phone orders?', needs: 'other repository' }], next: [{ text: 'Decide', to: 'owner' }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] })
    await t.do('report')
    const text = t.read('report.md')
    const order = ['## 結論', 'In plain words', '条件まで含めた結論: Members always ship free（C1）', '- 確度: **有力**（根拠はあるが、確認が残っている）', '- 確定でない理由:\n  - ', '- 置いた前提:\n  - Members are signed in', '- 洗い出し: 未仕分け 2 ファイル（2 か所）', '現時点の推測: Perhaps yes（確かめ方: look at the DB）', '- 確度: なし（答えが出ていない）', '確度の読み方', '## 調査中に気づいたこと\n\n問いの答えではないが、知っておいてほしいこと。\n\n- Overnight orders differ', '## 分かっていないこと', '| Phone orders? |', '| まだ有力: Overnight orders differ | ask the operator | 答えには影響しない（C2） |', '## 次の作業', '## 洗い出しの結果（Q1）', '## 主張と確度', '## 根拠', '## 調べた範囲と方法', '独立した AI による反証は行っていない。'].map(part => [part, text.indexOf(part)])
    for (const [i, [part, at]] of order.entries()) assert.ok(at >= 0 && (!i || at > order[i - 1][1]), part)
    // A gap that was filled leaves the list, and its claim answers the check.
    await t.add({ gaps: [{ id: 'G1', by: ['C2'] }] })
    await t.do('report')
    assert.doesNotMatch(t.read('report.md'), /Phone orders/)
    assert.match(t.read('report.md'), /\| k \| Overnight orders differ（C2・有力） \|\n\| k2 \| 結論のとおり（C1・有力） \|/)
  })

  test('a reviewer sees no notes of the author, and may point at logs and listed evidence', async () => {
    const t = await open(project())
    put(t.dir, 'inputs/a.log', 'fee was 550\n')
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'log', path: 'inputs/a.log', lines: 1, expect: 'fee was', origin: 'operator', fact: 'AUTHOR NOTE' }, { id: 'E3', path: 'docs/spec.md', lines: 1, expect: 'free', fact: 'AUTHOR NOTE' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3'] }] })
    await t.do('brief', '--for', 'claim-refuter'); await t.do('brief', '--for', 'claim-refuter')
    const request = t.read('workspace/brief-B1.md')
    assert.ok(request.includes(`- E2: ${t.dir.replaceAll('\\', '/')}/inputs/a.log:1`) && request.includes('- E1: src/Shipping.cs:4-6'))
    assert.doesNotMatch(request, /AUTHOR NOTE|investigation\.json|作業フォルダ/)
    const out = await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ evidence: 'E3', fact: 'f' }, { path: join(t.dir, 'inputs/a.log'), lines: 1, expect: '550', fact: 'f' }] })] })
    assert.match(out, /^C1 counterexample recorded as E3, E4$/m)
    assert.deepEqual([t.ledger().evidence[3].kind, t.ledger().evidence[3].origin], ['log', 'operator'])
    await t.reject(/E9 does not exist/, { reviews: [result('B2', 'C1', 'refuted', { counter: [{ evidence: 'E9', fact: 'f' }] })] })
  })

  test('an answered counterexample stays visible to the next reviewer and to the reader', async () => {
    const t = await open(project())
    await t.add(base)
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'non-members pay' }] })] })
    assert.match(await t.add({ evidence: [{ id: 'E3', path: 'src/Shipping.cs', lines: 5, expect: 'member', fact: 'f' }], claims: [{ id: 'C1', settled: [{ against: 'E2', by: ['E3'], why: 'members return earlier' }] }] }), /C1 likely \| needs review by claim-refuter/)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('workspace/brief-B2.md'), /退けた反例と、その理由[\s\S]*src\/Shipping\.cs:6[\s\S]*退けた理由: members return earlier[\s\S]*src\/Shipping\.cs:5/)
    assert.match(await t.add({ reviews: [result('B2', 'C1', 'upheld')] }), /answered confirmed/)
    await t.do('report')
    assert.match(t.read('report.md'), /## 反例と、退けた理由[\s\S]*\| C1 \| E2 \| members return earlier \| E3 \|[\s\S]*### E2\./)
  })

  test('an investigation inside another task leaves its files alone', async () => {
    const root = project(), id = '20260101_01_other', dir = join(root, '.agent/.local/work', id)
    put(root, `.agent/.local/work/${id}/progress.md`, 'mine\n')
    put(root, `.agent/.local/work/${id}/report.md`, 'their report\n')
    await ok(root, 'start', '--task', id)
    put(dir, 'workspace/n.json', JSON.stringify({ ...base, questions: [{ ...base.questions[0], plain: 'Members ship free.' }], gaps: [{ q: 'Q1', text: 'g', needs: 'n', effect: 'e' }] }))
    await ok(root, 'add', '--task', id, '--notes', 'workspace/n.json')
    assert.match(await ok(root, 'report', '--task', id), /investigation-report\.md\nprogress\.md belongs to another task/)
    await ok(root, 'report', '--task', id, '--for', 'external')
    assert.deepEqual([readFileSync(join(dir, 'progress.md'), 'utf8'), readFileSync(join(dir, 'report.md'), 'utf8')], ['mine\n', 'their report\n'])
    assert.ok(existsSync(join(dir, 'investigation-report-external.md')))
  })

  test('two updates at the same time lose nothing', async () => {
    const root = project()
    const t = await open(root)
    await t.add(base)
    put(t.dir, 'workspace/a.json', JSON.stringify({ gaps: [{ id: 'G1', q: 'Q1', text: 'a', needs: 'n' }] }))
    put(t.dir, 'workspace/b.json', JSON.stringify({ gaps: [{ id: 'G2', q: 'Q1', text: 'b', needs: 'n' }] }))
    const pair = await Promise.all(['a', 'b'].map(name => run(root, 'add', '--task', t.task, '--notes', `workspace/${name}.json`)))
    assert.deepEqual([pair.map(r => r.code), t.ledger().gaps.map(g => g.id).sort()], [[0, 0], ['G1', 'G2']])
    // Two requests at once get two numbers, and both files exist.
    const briefs = await Promise.all([1, 2].map(() => run(root, 'brief', '--task', t.task, '--for', 'claim-refuter')))
    assert.deepEqual(briefs.map(r => /^B\d/.exec(r.out)?.[0]).sort(), ['B1', 'B2'])
    assert.ok(existsSync(join(t.dir, 'workspace/brief-B1.md')) && existsSync(join(t.dir, 'workspace/brief-B2.md')))
    assert.ok(!existsSync(join(t.dir, 'investigation.json.lock')))
    assert.ok(!readdirSync(t.dir).some(name => name.endsWith('.tmp')))
  })

  test('works with a second repository', async () => {
    const outside = project()
    const t = await open(outside)
    await t.add({ ...base, repos: [{ name: 'api', root: project({ 'api/b.cs': 'FreeLimit in api\n' }) }], evidence: [fee, { id: 'E2', repo: 'api', path: 'api/b.cs', lines: 1, expect: 'in api', fact: 'f' }],
      claims: [{ ...base.claims[0], supports: ['E1', 'E2'] }], scans: [{ id: 'S1', q: 'Q1', repo: 'api', find: 'in api' }] })
    assert.equal(t.ledger().evidence[1].repo, 'api')
    assert.match(await t.do('show', '--q', 'Q1'), /\[api\] api\/b\.cs/)
    await t.reject(/unknown repo name: web/, { evidence: [{ ...fee, id: 'E9', repo: 'web' }] })
    await fails(/root must be the top of the Git worktree/, join(outside, 'src'), 'list')
    assert.match(await ok(outside, 'list'), /_01_t \| Shipping \| \d{4}-\d\d-\d\d \| Q1 partial likely/)
  })

  // Places that cannot install a plugin get its folders inside the project.
  test('skills that are bundled with the project do not answer its questions', async () => {
    const root = project({ '.claude/references/notes.md': 'FreeLimit of the team\n', '.claude/references/CLAUDE.md': 'FreeLimit, see notes\n', '.claude/skills/other/SKILL.md': 'FreeLimit\n', '.claude/references/scripts/deploy.sh': 'FreeLimit\n', '.agents/references/types/kinds.md': 'FreeLimit\n', 'sevenxx/skills/recheck-findings/note.md': 'FreeLimit\n' }), plugin = join(repo, 'plugins/investigation'), run = (...args) => execFileSync(process.execPath, [join(root, '.claude/references/scripts/ledger.mjs'), ...args, '--root', root], { encoding: 'utf8' })
    // Once for each host. A folder that only has the same name is no copy.
    for (const home of ['.claude', '.agents']) for (const part of ['skills', 'agents', 'references']) cpSync(join(plugin, part), join(root, home, part), { recursive: true, filter: from => !/references[\\/](?:CLAUDE|README)\.md$/.test(from) })
    commit(root, 'bundle the skills')
    const task = /^task (\S+)$/m.exec(run('start', '--topic', 't'))[1], note = item => { put(root, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify(item)); return run('add', '--task', task, '--notes', 'workspace/n.json') }
    note({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }, { id: 'S2', q: 'Q1', find: 'claim-refuter' }] })
    assert.match(run('show', '--task', task, '--q', 'Q1'), /^Q1 unsorted: 8 hit\(s\) in 8 file\(s\)\n\.agents\/references\/types\/kinds\.md \(1\)\n.+\n\.claude\/references\/CLAUDE\.md \(1\)\n.+\n\.claude\/references\/notes\.md \(1\)\n.+\n\.claude\/references\/scripts\/deploy\.sh \(1\)\n.+\n\.claude\/skills\/other\/SKILL\.md \(1\)\n.+\napp\.config \(1\)\n.+\nsevenxx\/skills\/recheck-findings\/note\.md \(1\)\n.+\nsrc\/Shipping\.cs \(1\)/)
    run('report', '--task', task)
    assert.match(readFileSync(join(root, '.agent/.local/work', task, 'report.md'), 'utf8'), /\| S2 \| `claim-refuter` \| 全体 \| \d+ \| 0 \| この調査の道具自身のファイル \d+ 件（/)
    // The plugin that is installed on this machine knows the copies as well.
    const t = await open(root); await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] }); assert.match(await t.do('show', '--q', 'Q1'), /^Q1 unsorted: 8 hit\(s\) in 8 file\(s\)\n/)
    const other = project({ '.agents/references/report.md': 'FreeLimit\n' }), alone = await open(other); await alone.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] }); assert.match(await alone.do('show', '--q', 'Q1'), /^\.agents\/references\/report\.md \(1\)$/m)
    // Where the whole plugin lies in the project, its indexes belong to it as well.
    const whole = project({ 'tools/inv/notes.md': 'investigation references/\n' }), home = join(whole, 'tools/inv'); for (const part of ['.claude-plugin', 'agents', 'references', 'skills']) cpSync(join(plugin, part), join(home, part), { recursive: true }); commit(whole, 'the whole plugin')
    const inside = (...args) => execFileSync(process.execPath, [join(home, 'references/scripts/ledger.mjs'), ...args, '--root', whole], { encoding: 'utf8' }), id = /^task (\S+)$/m.exec(inside('start', '--topic', 't'))[1]
    put(whole, `.agent/.local/work/${id}/workspace/n.json`, JSON.stringify({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'investigation references/' }] })); inside('add', '--task', id, '--notes', 'workspace/n.json')
    assert.match(readFileSync(join(home, 'references/CLAUDE.md'), 'utf8'), /investigation references\//); assert.match(inside('show', '--task', id, '--q', 'Q1'), /^Q1 unsorted: 1 hit\(s\) in 1 file\(s\)\ntools\/inv\/notes\.md \(1\)\n/)
  })

  test('says what a search did not read', async () => {
    const root = project({ 'billing/a.cs': 'OldRank\n', 'src/b.cs': 'x\n', 'img.png': 'x', 'spec.xlsx': 'x' })
    git(root, 'checkout', '-qb', 'side'); put(root, 'both.cs', 'OldRank.Use()\n'); commit(root, 'side')
    git(root, 'checkout', '-q', 'main'); put(root, 'both.cs', 'other\n'); commit(root, 'main')
    try { git(root, 'merge', '-q', 'side') } catch { /* both sides added the same file */ }
    const t = await open(root)
    assert.match(await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'OldRank' }] }), /^S1 2 hit\(s\), \d+ file\(s\) searched, 2 new \| not searched: 1 Office or PDF, 1 image or binary$/m)
    git(root, 'merge', '--abort')
    git(root, 'update-index', '--add', '--cacheinfo', '160000,' + git(root, 'rev-parse', 'HEAD') + ',vendor/lib')
    git(root, 'sparse-checkout', 'set', 'src')
    assert.match(await t.add({ scans: [{ id: 'S2', q: 'Q1', find: 'Rank' }] }), /^S2 0 hit\(s\).* \| unread \d: [^|]*billing\/a\.cs/m)
    await t.add({ claims: [{ id: 'C1', supports: ['E1', 'S2'] }] })
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('workspace/brief-B1.md'), /調べていないもの \d 件: .*vendor\/lib/)
    await t.do('report')
    assert.match(t.read('report.md'), /取り出していないファイル（sparse checkout） \d 件（.*billing\/a\.cs/)
    assert.match(t.read('report.md'), /サブモジュール 1 件（`vendor\/lib`）/)
    const deep = project(), folder = Array(9).fill('abcdefghijklmnopqrstuvwxyz0123').join('/')
    put(deep, folder + '/long.cs', 'OldRank\n')
    assert.match(await (await open(deep)).add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'OldRank' }] }), /^S1 1 hit\(s\)/m)
  })

  test('the examples work as they are in a repository like the one they describe', async () => {
    const lines = (count, at) => Array.from({ length: count }, (_, i) => at[i + 1] ?? '// ' + (i + 1)).join('\n') + '\n'
    const root = project({ 'src/Order/Shipping.cs': lines(12, { 9: 'var limit = config.Get("Shipping.FreeLimit", 5000);', 10: 'if (isMember) return 0;', 11: 'return total >= limit ? 0 : 550;' }), 'web.config': '<a>\n<b>\n<add key="Shipping.FreeLimit" value="8000" />\n',
      'docs/spec.md': '# 送料\n\n5,000 円以上で無料\n', 'tests/web.config': '<add key="Shipping.FreeLimit" value="1" />\n', 'src/Order/Confirm.cs': lines(30, { 22: 'var rank = member.Rank;' }), 'src/Order/Stock.cs': lines(50, { 42: 'return false;' }),
      'src/Report/Monthly.cs': 'var x = SearchRank;\n', 'batch/rank.sql': lines(30, { 14: 'update customer_rank' }), 'tests/RankTest.cs': 'customer_rank\n', 'src/Web/Page.cshtml': '<th>会員ランク</th>\n' })
    const seen = {}
    for (const name of ['evidence', 'cause', 'impact']) {
      const t = await open(root), notes = JSON.parse(readFileSync(join(repo, `plugins/investigation/references/templates/${name}.json`), 'utf8'))
      put(t.dir, 'inputs/app-20261201.log', lines(1210, { 1205: 'NullReferenceException at Confirm:23' }))
      for (const item of notes.evidence ?? []) if (item.commit) item.commit = 'HEAD'
      seen[name] = /^Q1 .*?(?= \||$)/m.exec(await t.add(notes))[0]
    }
    assert.deepEqual(seen, { evidence: 'Q1 [explain] partial likely', cause: 'Q1 [cause] answered likely', impact: 'Q1 [impact] answered likely' })
  })

  test('a damaged file is searched and named, and a moved quotation is linked to its new place', async () => {
    const broken = Buffer.from('// 会員ランクの割引\nLegacy\n'); broken[8] = 0xff
    const root = project({ 'old.cs': broken }), t = await open(root)
    assert.match(await t.add({ ...base, questions: [{ ...q, answer: 'C1', assumed: ['the web shop is meant'] }], scans: [{ id: 'S1', q: 'Q1', find: 'Legacy' }] }), /^S1 1 hit\(s\).*unread 1: old\.cs$/m)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('workspace/brief-B1.md'), /置いた前提（問いをこう読んだ）:\n- the web shop is meant/)
    put(root, 'src/Shipping.cs', '// one more line\n' + source)
    await t.do('report')
    assert.match(t.read('report.md'), /### E1\. \[`src\/Shipping\.cs:5-7`\]\(.*src\/Shipping\.cs#L5\)[\s\S]*記録したときは `src\/Shipping\.cs:4-6` にあった。/)
  })

  test('names what Git ignores, unless it is build output', async () => {
    const root = project({ '.gitignore': '/.agent/.local/\nconfig/local.json\nbin/\ndata/\n*.log\ntest-results/\n' }), t = await open(root)
    put(root, 'config/local.json', '{ "exporter": "Legacy" }\n'); put(root, 'bin/a.txt', 'Legacy\n'); put(root, 'data/a.txt', 'Legacy\n'); put(root, 'run.log', 'Legacy\n'); put(root, 'test-results/a.xml', 'Legacy\n')
    const claim = { questions: [{ id: 'Q1', type: 'impact', text: 'used?', answer: 'C1' }], claims: [{ id: 'C1', q: 'Q1', role: 'absent', text: 'not used', supports: ['S1', 'S2'] }] }
    assert.match(await t.add({ ...base, ...claim, scans: [{ id: 'S1', q: 'Q1', find: 'Legacy' }, { id: 'S2', q: 'Q1', find: 'OldName' }] }), /^S1 0 hit\(s\).*unread 2: config\/local\.json, data$/m)
    assert.match(await t.do('show'), /S1 did not search 2: config\/local\.json \/ data\. Look into them, then search again with them under "not"/)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('workspace/brief-B1.md'), /調べていないもの 2 件: config\/local\.json, data/)
    // Naming them under "not" says that somebody looked. The report keeps showing it.
    const not = ['config/local.json', 'data/**']
    assert.doesNotMatch(await t.add({ scans: [{ id: 'S1', q: 'Q1', find: 'Legacy', not }, { id: 'S2', q: 'Q1', find: 'OldName', not }] }), /did not search/)
    await t.do('report')
    assert.match(t.read('report.md'), /\| S1 \| `Legacy` \| 全体 除外 `config\/local\.json` 除外 `data\/\*\*` \| \d+ \| 0 \| 生成物や道具のフォルダ 3 件（`bin`, `run\.log`, `test-results`） \|/)
  })

  test('a rewritten part asks for a new combined claim, and the draft for outsiders searches again', async () => {
    const root = project(), t = await open(root)
    await t.add({ ...base, questions: [{ ...q, answer: 'C3', plain: 'Members ship free.' }], claims: [{ id: 'C1', q: 'Q1', text: 'free from 5000', supports: ['E1'] }, { id: 'C3', q: 'Q1', text: 'all in all', supports: ['C1'] }, { id: 'C6', q: 'Q1', text: 'something else on top', supports: ['C1', 'E1'] }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'l' }] })
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'weakened'), result('B1', 'C3', 'upheld')] })
    assert.match(await t.add({ claims: [{ id: 'C2', q: 'Q1', text: 'free from 8000 in app.config', supports: ['E1'], replaces: 'C1' }] }), /C3 guess \| C1 was rewritten as C2\. Write a new claim on C2 with "replaces"/)
    // The new part itself still waits for a review. After that only the combined claim is left, and it cannot be reviewed as it is.
    await t.add({ questions: [{ id: 'Q1', checks: [{ id: 'K1', text: 'k', by: ['C2', 'C6'] }] }] })
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B2 for claim-refuter: C2$/m)
    await t.add({ reviews: [result('B2', 'C2', 'upheld')] })
    assert.doesNotMatch(await t.do('show'), /C3 .*needs review/)
    await t.refuse(/nothing to review for claim-refuter\. C3, C6 still rest on a claim that was rewritten/, 'brief', '--for', 'claim-refuter')
    await t.add({ questions: [{ id: 'Q1', answer: 'C4' }], claims: [{ id: 'C4', q: 'Q1', text: 'all in all, again', supports: ['C2'], replaces: 'C3' }], gaps: [{ q: 'Q1', text: 'g', needs: 'n', effect: 'e' }] })
    await t.do('report', '--for', 'external')
    put(root, 'src/New.cs', 'FreeLimit\n')
    await t.refuse(/the files changed after the searches S1\. Add the same searches again[\s\S]*\+ src\/New\.cs:1/, 'report', '--for', 'external')
  })

  test('explains input that it cannot use', async () => {
    const root = project({ 'long.js': 'x'.repeat(6000) + 'FreeLimit' + 'y'.repeat(6000) + '\n' })
    await fails(/root is not a folder/, join(root, 'none'), 'list')
    const t = await open(root)
    await t.reject(/questions\[0\]\.id: is required/, { questions: [{ type: 'explain', text: 'q' }] })
    await t.reject(/checks : id and text are required/, { questions: [{ ...q, checks: [{ text: 'a' }] }] })
    await t.reject(/notes must be one JSON object, such as \{ "evidence": \[\] \}/, 'null'); await t.reject(/questions\[0\]\.public/, { questions: [{ ...q, public: [2000] }] })
    await t.add({ ...base, evidence: [fee, { id: 'E2', path: 'long.js', lines: 1, expect: 'FreeLimit', fact: 'f' }], scans: [{ id: 'S1', find: 'FreeLimit' }] })
    const cut = t.ledger().evidence[1]
    assert.ok(cut.cut && cut.excerpt.includes('FreeLimit') && cut.excerpt.length < 2100)
    assert.match(await t.do('recheck'), /nothing changed/)
    await t.reject(/evidence\[1\]\.id: E8 appears twice in these notes/, { evidence: [{ ...fee, id: 'E8' }, { ...fee, id: 'E8', lines: 4 }] })
    await t.reject(/expect must be at least 3 characters \(2 in Japanese\), or the whole line/, { evidence: [{ ...fee, id: 'E8', lines: 5, expect: '0' }] })
    // Sending the same search again without its question is the same search.
    await t.add({ questions: [{ id: 'Q2', type: 'explain', text: 'other' }] })
    assert.match(await t.add({ scans: [{ id: 'S1', find: 'FreeLimit' }] }), /^S1 \d+ hit\(s\), \d+ file\(s\) searched, 0 new/m)
    put(t.dir, 'inputs/a.log', Buffer.concat([Buffer.from('ok\nfail '), Buffer.from([0xff]), Buffer.from(' here\n')]))
    const log = { id: 'E3', kind: 'log', path: 'inputs/a.log', lines: 2, expect: 'fail', origin: 'operator', fact: 'f' }
    await t.reject(/cannot decode this file\. Give "encoding"/, { evidence: [log] })
    assert.match(await t.add({ evidence: [{ ...log, encoding: 'utf-8' }] }), /^E3 .*\(some characters could not be read\)$/m)
    await t.reject(/belongs to a task folder\. Quote it with kind doc \(a specification or a memo\), log, data or run/, { evidence: [{ ...fee, id: 'E4', path: `.agent/.local/work/${t.task}/inputs/a.log`, lines: 1, expect: 'ok' }] })
    await t.reject(/Q1\.matrix X1\/O1: give "text" and "by"/, { questions: [{ id: 'Q1', matrix: { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a' }], cells: [{ c: 'X1', o: 'O1', text: 'yes' }] } }] })
    rmSync(join(t.dir, t.ledger().hits))
    await t.refuse(/hits-\w+\.jsonl is missing/, 'show')
    assert.match(await ok(root, 'list'), /hits-\w+\.jsonl is missing/)
  })

  test('an objection survives a rewrite, and nobody can exchange it', async () => {
    const t = await open(project())
    await t.add({ ...base, evidence: [fee, { id: 'E2', path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'non-members pay' }], claims: [{ ...base.claims[0], against: ['E2'] }] })
    await t.reject(/an objection already uses this ID/, { evidence: [{ id: 'E2', kind: 'person', who: 'x', when: 'y', quote: 'fine', fact: 'f' }] })
    const again = { id: 'C2', q: 'Q1', text: 'Members always ship free', supports: ['E1'], replaces: 'C1' }
    await t.reject(/C2: E2 spoke against C1\. Cite it under supports, against or settled/, { claims: [again] })
    await t.add({ claims: [{ ...again, supports: ['C3'] }, { id: 'C3', q: 'Q1', text: 'Others pay 550', supports: ['E2'] }] })
  })

  test('a refuted answer takes its explanation with it, and odd addresses still work', async () => {
    const t = await open(project())
    const web = (id, url) => ({ id, kind: 'web', url, title: 'Doc', quote: 'x', accessed: '2026-12-01', fact: 'f' })
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', plain: 'Everyone ships free', official: ['docs.example.com'], matrix: { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a <img src=x>' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: '![x](http://a.test/x.png)', by: ['E1'] }] } }],
      evidence: [fee, web('E2', 'https://a.example/?q=%91%97%97%BF'), web('E3', 'https://a.example/x%2Fy_(z)')], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3'] }] })
    await t.do('report')
    const text = t.read('report.md')
    assert.ok(text.includes('Everyone ships free') && text.includes('?q=%91%97%97%BF)') && text.includes('/x%2Fy_%28z%29)') && text.includes('公式とみなした場所: `docs.example.com`'))
    assert.doesNotMatch(text, /<img|!\[x\]/)
    await t.add({ evidence: [{ id: 'E4', path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'f' }], claims: [{ id: 'C1', against: ['E4'] }] })
    await t.do('report')
    assert.doesNotMatch(t.read('report.md'), /Everyone ships free/)
  })

  test('quotations have a size, and a claim keeps its place', async () => {
    const root = project({ 'long.cs': Array.from({ length: 100 }, (_, i) => `line ${i + 1}`).join('\n') + '\n', 'wide.cs': Array.from({ length: 10 }, (_, i) => `row ${i + 1} ` + 'x'.repeat(500)).join('\n') + '\n' })
    const t = await open(root)
    const lines = (id, path, range, expect) => ({ id, path, lines: range, expect, fact: 'f' })
    await t.reject(/evidence\[0\]: quote at most 60 lines[\s\S]*evidence\[1\]: quote at most 4000 characters/, { evidence: [lines('E1', 'long.cs', '1-61', 'line 1'), lines('E2', 'wide.cs', '1-10', 'row 1')] })
    put(t.dir, 'inputs/a.log', 'entry\n'.repeat(80)); put(t.dir, 'evidence/run.txt', 'entry\n'.repeat(80))
    const log = { kind: 'log', path: 'inputs/a.log', expect: 'entry', origin: 'operator', fact: 'f' }, ran = { kind: 'run', path: 'evidence/run.txt', expect: 'entry', command: 'c', where: 'w', approved: 'user', fact: 'f' }
    await t.reject(/evidence\[0\]: quote at most 20 lines/, { evidence: [{ ...log, id: 'E1', lines: '1-21' }] })
    await t.add({ ...base, questions: [{ ...q, answer: 'C1' }, { id: 'Q2', type: 'explain', text: 'other' }], evidence: [fee, { ...ran, id: 'E2', lines: '1-60' }, { ...log, id: 'E3', lines: '1-20' }],
      claims: [{ ...base.claims[0], rivals: ['C2'] }, { id: 'C2', q: 'Q1', text: 'rival', supports: ['E1'] }, { id: 'C3', q: 'Q1', text: 'new', supports: ['E1'], replaces: 'C2' }] })
    await t.reject(/Q2\.answer: C1 belongs to another question/, { questions: [{ id: 'Q2', answer: 'C1' }] })
    await t.reject(/replaces: cannot be withdrawn/, { claims: [{ id: 'C3', replaces: 'C1' }] })
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'upheld')] })
    await t.reject(/rivals: cannot be withdrawn after a review/, { claims: [{ id: 'C1', rivals: [] }] })
  })

  test('a name that stands only in the settings is found, and its value stays hidden', async () => {
    const root = project({ '.gitignore': '/.agent/.local/\n.env\n', '.env.production': 'PAYMENT_PROVIDER=stripe-legacy\nOTHER=1\n' }), t = await open(root)
    put(root, '.env', 'PAYMENT_PROVIDER=stripe-legacy\n')
    const out = await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'used?', answer: 'C1' }], claims: [{ id: 'C1', q: 'Q1', role: 'absent', text: 'not used', supports: ['S1', 'S2'] }], scans: [{ id: 'S1', q: 'Q1', find: 'stripe-legacy' }, { id: 'S2', q: 'Q1', regex: 'stripe[_-]?legacy' }] })
    // Nobody may open such a file, so it is neither passed over nor left for somebody to look into.
    assert.match(out, /^S1 2 hit\(s\), \d+ file\(s\) searched, 2 new$/m)
    assert.match(await t.do('show', '--q', 'Q1'), /\.env \(1\)\n {2}1: PAYMENT_PROVIDER=\*{4}\n\.env\.production \(1\)\n {2}1: PAYMENT_PROVIDER=\*{4}$/m)
    assert.match(await t.add({ sort: [{ q: 'Q1', match: '**', as: 'in', label: 'setting' }] }), /^Q1 \[impact\] open guess[\s\S]*C1 guess \| 2 hit\(s\) are in scope, so there is a use\. Write a claim about it instead$/m)
  })

  test('the reviewer is shown what cannot be opened and what was left out', async () => {
    const root = project({ 'jobs.cs': 'class Jobs { void Night() { new LegacyPay(); } }\n' })
    git(root, 'tag', 'v1.0'); put(root, 'src/Shipping.cs', source.replace('550', '800')); commit(root, 'raise')
    const t = await open(root)
    put(t.dir, 'inputs/app.log', 'boom at 10:00\n')
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'cause', text: 'Why does it fail?', answer: 'C1', plain: 'The old version charged 550.' }], evidence: [{ ...fee, at: 'v1.0' }, { id: 'E2', kind: 'log', path: 'inputs/app.log', lines: 1, expect: 'boom', origin: 'operator', fact: 'f' }, { id: 'E3', kind: 'person', who: 'operator', when: 'today', quote: 'it was fine before', fact: 'f' }],
      scans: [{ id: 'S1', q: 'Q1', find: 'NoSuchName' }, { id: 'S2', q: 'Q1', find: 'no_such_name' }, { id: 'S3', q: 'Q1', find: 'LegacyPay' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'call' }],
      claims: [{ id: 'C1', q: 'Q1', role: 'cause', text: 'v1.0 charges 550', supports: ['E1', 'E2'], rivals: ['C2'] }, { id: 'C2', q: 'Q1', role: 'cause', text: 'the network', supports: ['E2'], against: ['E1', 'E3'] }, { id: 'C3', q: 'Q1', role: 'absent', text: 'no old code runs', supports: ['S1', 'S2'] }] })
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1,C3')
    const text = t.read('workspace/brief-B1.md')
    // The file on disk says 800 now, so the old version travels with the request.
    assert.match(text, /- E1: src\/Shipping\.cs:4-6（版 v1\.0 の内容。.*）\n\n```text\n.*FreeLimit[\s\S]*?: 550;\n```/)
    assert.match(text, /別の見方と、それを退けた根拠:[\s\S]*主張 C2: the network\n {2}- E1: [\s\S]*? {2}```text[\s\S]*?it was fine before/)
    for (const part of ['求められていること: 原因を特定する', '### 主張 C1（原因）', '### 主張 C3（不在）', '読む人に最初に見せる説明', 'The old version charged 550.', 'この問いで行い、上の根拠に挙げていない検索:\n\n- 検索 「LegacyPay」（全体、']) assert.ok(text.includes(part), part)
    assert.match(text, /「LegacyPay」（全体、\d+ ファイル）: 1 件（該当 1）/)
    assert.match(t.read('workspace/brief-B1-hits.tsv'), /^in\tjobs\.cs:1\tcall\t/m)
  })

  test('a verdict against the wording asks for a new claim, not for another opinion', async () => {
    const t = await open(project())
    await t.add(base)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [{ ...result('B1', 'C1', 'weakened'), note: 'only on weekdays' }] }), /C1 likely \| overstated according to B1\. Write a narrower claim with "replaces"$/m)
    await t.refuse(/nothing to review for claim-refuter\. C1 did not stand up to the last review/, 'brief', '--for', 'claim-refuter')
    await t.refuse(/C1 was called overstated by B1\. Asking again cannot take that back\. Write a new claim with "replaces": "C1"/, 'brief', '--for', 'claim-refuter', '--targets', 'C1')
    await t.do('report')
    assert.match(t.read('report.md'), /反証の担当が「言い過ぎ」と判定した（B1）/)
    assert.doesNotMatch(t.read('report.md'), /まだ受けていない/)
    assert.match(t.read('report.md'), /- C1（B1、言い過ぎ） — only on weekdays\n {2}- looked for another path/)
    // The old wording is done with. Nothing about it is left to do.
    assert.match(await t.add({ questions: [{ id: 'Q1', answer: 'C2' }], claims: [{ id: 'C2', q: 'Q1', text: 'Members ship free on weekdays', supports: ['E1'], replaces: 'C1' }] }), /^ {2}C1 replaced by C2\n {2}C2 likely \| needs review by claim-refuter \(0\/1\)$/m)
    // "Could not decide" leaves the claim as it is, and somebody may be asked again.
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [{ brief: 'B2', target: 'C2', verdict: 'undecided', note: 'needs the calendar' }] }), /claim-refuter could not decide \(B2\)\. Add what was missing, then ask again/)
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B3 for claim-refuter: C2$/m)
  })

  test('everything that was not searched can be listed', async () => {
    const root = project({ '.gitignore': '/.agent/.local/\nconfig/*.json\n' }), t = await open(root)
    for (let i = 10; i < 25; i++) put(root, `config/local${i}.json`, '{}\n')
    put(root, 'big.sql', 'x'.repeat(5 * 1024 * 1024 + 1))
    assert.match(await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'Legacy' }, { id: 'S2', q: 'Q1', find: 'OldName', not: ['big.sql'] }] }), /unread 16: /)
    const out = await t.do('show', '--q', 'Q1', '--state', 'unread')
    assert.match(out, /^Q1 unread: 16\n/)
    assert.ok(out.includes('  config/local24.json (ignored, S1 S2)\n') && out.includes('  big.sql (too-large, S1)\n'))
    assert.match(await t.do('show', '--q', 'Q1', '--state', 'unread', '--limit', '3'), /\.\.\. 13 more\. Raise --limit$/m)
  })

  test('all places of another version are listed from a copy of it', async () => {
    const root = project({ 'old.cs': 'customer_rank here\n' })
    git(root, 'tag', 'v2.3'); put(root, 'new.cs', 'customer_rank there\n'); rmSync(join(root, 'old.cs')); commit(root, 'next')
    const t = await open(root), copy = join(t.dir, 'workspace/v2.3')
    git(root, 'clone', '--quiet', '--no-hardlinks', '--branch', 'v2.3', root, copy)
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'where in v2.3?', answer: 'C1' }], repos: [{ name: 'v23', root: copy }], evidence: [], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'only old.cs', supports: ['S1', 'S2'] }],
      scans: [{ id: 'S1', q: 'Q1', repo: 'v23', find: 'customer_rank' }, { id: 'S2', q: 'Q1', repo: 'v23', find: 'CustomerRank' }] })
    assert.match(await t.do('show', '--q', 'Q1'), /^Q1 unsorted: 1 hit\(s\) in 1 file\(s\)\n\[v23\] old\.cs \(1\)$/m)
    assert.equal(git(root, 'status', '--porcelain'), '')
  })

  test('the pages of a comparison are opened once, together with its table', async () => {
    const t = await open(project()), page = (id, path) => ({ id, kind: 'web', url: 'https://docs.example.com/' + path, title: 'Doc ' + path, quote: 'Supported since ' + path, accessed: '2026-12-01', fact: 'f' })
    const matrix = { criteria: [{ id: 'X1', text: 'streams' }], options: [{ id: 'O1', text: 'alpha', official: ['docs.example.com'] }, { id: 'O2', text: 'beta', official: ['docs.example.com'] }], cells: [{ c: 'X1', o: 'O1', text: 'reads in pieces', by: ['E2'] }, { c: 'X1', o: 'O2', text: 'reads at once', by: ['E3'] }], pick: 'O1' }
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'compare', text: 'Which reader?', matrix, answer: 'C1' }], evidence: [page('E2', '2.0'), page('E3', '3.0')], claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 'alpha is the better reader', supports: ['C2'] }, { id: 'C2', q: 'Q1', text: 'alpha reads in pieces', supports: ['E2'] }] })
    const out = await t.do('brief', '--for', 'source-researcher'), choice = out.split('## 主張 C1')[1].split('## 主張 C2')[0]
    assert.match(out, /^B1 for source-researcher: C1, C2$/m)
    assert.match(choice, /公式とみなしている場所（.*）: docs\.example\.com$/m)
    assert.match(choice, /比較表[\s\S]*\| streams \| reads in pieces（E2） \| reads at once（E3） \|[\s\S]*表のマスのページ[\s\S]*- E2: [\s\S]*- E3: /)
    assert.match(out, /全部で 6 ページまで（挙げられた 2 ページと/)
    // What was opened for one claim need not be opened again for the table.
    await t.add({ reviews: [result('B1', 'C2', 'upheld'), { brief: 'B1', target: 'C1', verdict: 'undecided', note: 'could not open' }] })
    const again = await t.do('brief', '--for', 'source-researcher')
    assert.match(again, /^B2 for source-researcher: C1$/m)
    assert.ok(again.includes('- E3: ') && !again.includes('- E2: '))
    assert.match(await t.add({ reviews: [result('B2', 'C1', 'upheld')] }), /C1 likely \| needs review by claim-refuter \(0\/1\)$/m)
  })

  test('a few half-width letters are found and quoted in either reading', async () => {
    const t = await open(project({ 'kind.vb': Buffer.concat([Buffer.from('Dim kind = "'), Buffer.from([0xcc, 0xd8, 0xba, 0xd0]), Buffer.from('"\r\n')]) }))
    assert.match(await t.add({ ...base, evidence: [fee, { id: 'E2', path: 'kind.vb', lines: 1, expect: 'ﾌﾘｺﾐ', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'ﾌﾘｺﾐ' }] }), /^S1 1 hit\(s\)/m)
    assert.deepEqual([t.ledger().evidence[1].encoding, t.ledger().evidence[1].excerpt], ['shift_jis', 'Dim kind = "ﾌﾘｺﾐ"'])
    assert.doesNotMatch(await t.add({ evidence: [{ id: 'E3', path: 'kind.vb', lines: 1, expect: 'Dim kind', fact: 'f' }] }), /kind\.vb:1 .*uncommitted/)
    assert.match(await t.do('recheck'), /nothing changed/)
  })

  test('what holds an answer down is said on the screen and in the report', async () => {
    const root = project({ 'old.cs': '// FreeLimit was here\n' }), t = await open(root)
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', checks: [{ id: 'K1', text: 'Any override?', by: ['C2'] }] }], claims: [base.claims[0], { id: 'C2', q: 'Q1', text: 'nothing overrides it', supports: ['E1'], depends: ['the DB'] }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld'), result('B1', 'C2', 'upheld')] }), /^Q1 \[explain\] answered likely \| held down: K1 rests on C2, which is likely$/m)
    await t.do('report')
    assert.match(t.read('report.md'), /確認した項目 K1 の答え C2 が有力/)
    assert.match(t.read('report.md'), /\| `old\.cs:1` \| `\/\/ FreeLimit was here`（コメント） \|/)
    // An answer without support has nothing that a reviewer could judge.
    const other = await open(root)
    await other.add({ ...base, evidence: [{ id: 'E1', path: 'docs/spec.md', lines: 1, expect: 'free', fact: 'f' }] })
    await other.refuse(/nothing to review for claim-refuter\. C1 is guess\. Look at show for what it lacks/, 'brief', '--for', 'claim-refuter')
  })

  test('the report says who has seen the explanation, and speaks of the version that was looked at', async () => {
    const root = project(), t = await open(root), told = async () => { await t.do('report'); return /^条件まで含めた結論: .+（C1(.*)）$/m.exec(t.read('report.md'))[1] }
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', plain: 'Members ship free.' }] }); assert.equal(await told(), '')
    await t.do('brief', '--for', 'claim-refuter'); await t.add({ reviews: [result('B1', 'C1', 'upheld')] }); assert.equal(await told(), '。反証の担当は、上の説明とこの文の両方を見た')
    await t.do('report', '--for', 'external'); assert.match(t.read('report-external.md'), /^確認の状況: \d{4}-\d\d-\d\d に調べた版についての結果です。お使いの版が違えば、変わることがあります。$/m)
    await t.add({ questions: [{ id: 'Q1', plain: 'Everybody ships free, always.' }] }); assert.equal(await told(), '。反証のあとで、説明か根拠が変わった')
    // Nobody outside has what is not committed yet.
    put(root, 'src/Shipping.cs', source.replace('0 : 550', '0 : 0')); const next = await open(root)
    await next.add({ ...base, questions: [{ ...q, answer: 'C1', plain: 'Free.' }], gaps: [{ q: 'Q1', text: 'g', needs: 'n', effect: 'e' }] }); await next.refuse(/Q1 rests on lines that are not committed: E1\. The reader has another version\. Quote the one they have \(at\), or commit first/, 'report', '--for', 'external')
    // A ledger that speaks only about another repository does not name the version of the folder where it began.
    const other = project({ 'src/Api.cs': source }), far = await open(project()); await far.add({ ...base, repos: [{ name: 'api', root: other }], evidence: [{ ...fee, repo: 'api', path: 'src/Api.cs' }] }); await far.do('report'); assert.doesNotMatch(far.read('report.md'), /対象の版/)
  })

  test('a link leads to the server that holds the commit', async () => {
    const root = project(), t = await open(root), head = git(root, 'rev-parse', 'HEAD'), link = async () => { await t.do('report'); return /\[サーバーで開く（版 [0-9a-f]{10}）\]\((\S+?)\/blob\//.exec(t.read('report.md'))?.[1] }
    git(root, 'remote', 'add', 'origin', 'https://github.com/acme/shop.git'); git(root, 'remote', 'add', 'team/fork', 'https://github.com/someone/shop.git'); await t.add(base); assert.equal(await link(), undefined)
    git(root, 'update-ref', 'refs/remotes/team/fork/main', head); assert.equal(await link(), 'https://github.com/someone/shop'); git(root, 'update-ref', 'refs/remotes/origin/main', head); assert.equal(await link(), 'https://github.com/acme/shop')
  })

  test('a result and the rewriting that it causes may come in one file', async () => {
    const t = await open(project())
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', plain: 'Members ship free.' }] })
    await t.do('brief', '--for', 'claim-refuter')
    // The question already names the next claim, and the author takes the number that the counterexample would have had.
    const out = await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ path: 'app.config', lines: 1, expect: 'FreeLimit', fact: 'the limit is 8000' }] })], evidence: [{ id: 'E2', path: 'docs/spec.md', lines: 1, expect: 'free', fact: 'f' }],
      questions: [{ id: 'Q1', answer: 'C2', plain: 'Members ship free, others from 8000.' }], claims: [{ id: 'C2', q: 'Q1', text: 'Members ship free, others from 8000', supports: ['E1', 'E3'], replaces: 'C1' }] })
    assert.match(out, /^C1 counterexample recorded as E3$/m)
    assert.match(out, /^ {2}C1 replaced by C2\n {2}C2 likely \| needs review by claim-refuter \(0\/1\)$/m)
    assert.deepEqual([t.ledger().reviews.map(r => r.verdict), t.ledger().evidence.map(e => e.path)], [['refuted'], ['src/Shipping.cs', 'app.config', 'docs/spec.md']])
    // What was changed before the result came is still refused.
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ questions: [{ id: 'Q1', plain: 'Something else.' }] })
    await t.reject(/C2 or what it rests on changed after B2 was issued/, { reviews: [result('B2', 'C2', 'upheld')] })
    // After a result the same file may not touch the words that were judged.
    await t.do('brief', '--for', 'claim-refuter')
    await t.reject(/claims\[0\]\.text: cannot be withdrawn after a review/, { reviews: [result('B3', 'C2', 'weakened')], claims: [{ id: 'C2', text: 'narrower' }] })
  })

  test('a new wording keeps what spoke for caution, or says why it no longer holds', async () => {
    const t = await open(project()), claim = (id, extra) => ({ id, q: 'Q1', text: 'text of ' + id, supports: ['E1'], ...extra })
    await t.add({ ...base, claims: [claim('C1', { depends: ['the rank in the database'], lower: { to: 'likely', why: 'not seen in production' }, rivals: ['C3'] }), claim('C3')] })
    const next = extra => ({ questions: [{ id: 'Q1', answer: 'C2' }], claims: [claim('C2', { replaces: 'C1', ...extra })] })
    await t.reject(/C2: leaves out what C1 said: the rank in the database, lower, C3\. Repeat it, or say under "dropped" why/, next())
    await t.reject(/C2: leaves out what C1 said: lower, C3\./, next({ depends: ['the rank in the database'], dropped: ['C3'] }))
    await t.add(next({ depends: ['the rank in the database'], lower: { to: 'guess', why: 'still' }, dropped: ['C3: it cannot happen, see E1'] }))
    await t.do('report')
    assert.match(t.read('report.md'), /^書き直しで外したことと、その理由:\n\n- C2: C3: it cannot happen, see E1$/m)
    // Whoever judges the new wording sees what was left out and why.
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C2')
    assert.match(t.read('workspace/brief-B1.md'), /前の文から外したことと、その理由（妥当かどうかも確かめる）:\n\n- C3: it cannot happen, see E1\n/)
    // Taking a newer wording of the same rival is not dropping it.
    await t.add({ claims: [claim('C4'), claim('C5', { rivals: ['C4'] }), claim('C6', { replaces: 'C4' }), claim('C7', { replaces: 'C5', rivals: ['C6'], text: 'other' })] })
  })

  test('words that did not stand up do not come back under a new name', async () => {
    const t = await open(project()), claim = (id, text, extra) => ({ id, q: 'Q1', text, supports: ['E1'], ...extra })
    await t.add({ ...base, claims: [claim('C1', '会員は、常に送料が無料。'), claim('C2', 'Guests pay 550')] })
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1,C2')
    await t.add({ reviews: [result('B1', 'C1', 'weakened'), result('B1', 'C2', 'refuted', { counter: [{ path: 'src/Shipping.cs', lines: 5, expect: 'member', fact: 'members pay nothing' }] })] })
    await t.reject(/C3: says the same as C1, which B1 called overstated\. Write what can still be said$/m, { claims: [claim('C3', '会員は常に送料が無料', { replaces: 'C1' })] })
    await t.reject(/C3: says the same as C2, which B1 called wrong\. Write what can still be said, or answer the counterexample under "settled" of C2$/m, { claims: [claim('C3', 'guests pay  550.')] })
    await t.add({ claims: [claim('C3', '会員は、5,000 円未満でも送料が無料', { replaces: 'C1' })] })
    // What was upheld may be said again, for example as a part of another claim.
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C3'); await t.add({ reviews: [result('B2', 'C3', 'upheld')] })
    await t.add({ claims: [claim('C4', '会員は 5,000 円未満でも送料が無料。')] })
  })

  test('a specification that was handed over is a document, not something that happened', async () => {
    const t = await open(project()), at = (id, extra) => ({ id, path: 'inputs/spec.md', lines: 3, expect: '5,000', origin: 'the client', fact: 'f', ...extra })
    put(t.dir, 'inputs/spec.md', '# Shipping\n\nFree from 5,000 yen.\n'); put(t.dir, 'inputs/memo.txt', 'Free from 5,000 yen.\n')
    for (const kind of ['log', 'data']) await t.reject(/evidence\[0\]: a document says what somebody wrote, not what happened\. Quote it with kind doc: inputs\/spec\.md/, { evidence: [at('E1', { kind })] })
    assert.match(await t.add({ ...base, evidence: [at('E1', { kind: 'doc' }), { ...at('E2', { kind: 'doc' }), path: 'inputs/memo.txt', lines: 1 }], claims: [{ ...base.claims[0], role: 'documented' }] }), /^E1 inputs\/spec\.md:3 \(a document, indirect\) \| Free from 5,000 yen\.$/m)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('workspace/brief-B1.md'), /inputs\/spec\.md:3（渡された文書。書かれていることは示すが、実際の動きは示さない）/)
    // A reviewer who quotes it without a kind does not turn it into a log.
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ path: `.agent/.local/work/${t.task}/inputs/spec.md`, lines: 3, expect: 'Free', fact: 'f' }] })] }), /C1 counterexample recorded as E3/)
    assert.equal(t.ledger().evidence[2].kind, 'doc')
    // Nor does one that nobody has registered yet.
    put(t.dir, 'inputs/other.md', 'Free from 6,000 yen.\n'); await t.add({ claims: [{ ...base.claims[0], id: 'C2', role: 'documented', text: 'other' }] }); await t.do('brief', '--for', 'claim-refuter', '--targets', 'C2')
    await t.add({ reviews: [result('B2', 'C2', 'refuted', { counter: [{ path: 'inputs/other.md', lines: 1, expect: '6,000', fact: 'f' }] })] })
    assert.equal(t.ledger().evidence[3].kind, 'doc')
  })

  test('an answer out of documents never speaks for the system', async () => {
    const t = await open(project({ 'docs/spec.md': '# Shipping\n\nFree from 5,000 yen.\n' }))
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', plain: '5,000 円以上で無料です。' }], evidence: [{ id: 'E1', path: 'docs/spec.md', lines: 3, expect: '5,000', fact: 'f' }], claims: [{ ...base.claims[0], role: 'documented' }] })
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^Q1 \[explain\] answered confirmed \(as written in documents, not checked in the system\)$/m)
    await t.do('report'); await t.do('report', '--for', 'external')
    assert.match(t.read('report.md'), /^- 確度: \*\*確定\*\*.*\n- \*\*文書に書かれていることの確度。\*\* システムが実際にそう動くかは、確かめていない$/m)
    assert.match(t.read('report-external.md'), /^確認の状況: 資料に書かれている内容です。システムの実際の動きは確かめていません。$/m)
  })

  test('files that may hold secrets are named as closed, and nobody is sent to open them', async () => {
    const root = project({ 'k8s/secret.yaml': 'stringData:\n  LegacyPay: x\n' }), t = await open(root)
    put(root, '.gitignore', '/.agent/.local/\n/config/master.key\n/secrets/\n/local.json\n'); put(root, 'config/master.key', 'x\n'); put(root, 'secrets/a.json', '{}\n'); put(root, 'local.json', '{}\n')
    const scans = [{ id: 'S1', q: 'Q1', find: 'LegacyPay' }, { id: 'S2', q: 'Q1', find: 'legacy_pay' }]
    const out = await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'used?', answer: 'C1' }], scans, claims: [{ id: 'C1', q: 'Q1', role: 'absent', text: 'not used', supports: ['S1', 'S2'] }] })
    assert.match(out, /^S1 0 hit\(s\), \d+ file\(s\) searched, 0 new \| unread 1: local\.json \| not opened, may hold secrets 2: secrets, k8s\/secret\.yaml/m)
    assert.match(out, /S1 left 2 file\(s\) with secrets closed: secrets \/ k8s\/secret\.yaml\. Do not open them\. Ask the user/)
    assert.match(await t.do('show', '--q', 'Q1', '--state', 'unread'), /^ {2}k8s\/secret\.yaml \(may hold secrets, do not open it, S1 S2\)$/m)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('workspace/brief-B1.md'), /秘密情報を含みうるため開いていないもの 2 件: secrets, k8s\/secret\.yaml（開かない）/)
    assert.doesNotMatch(await t.add({ scans: scans.map(s => ({ id: s.id, not: ['k8s', 'secrets', 'local.json'] })) }), /closed|unread/)
  })

  test('a request names the place where a quotation stands today, and asks about the claims in a table', async () => {
    const root = project(), t = await open(root), matrix = { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: 'x', by: ['C2'] }, { c: 'X1', o: 'O2', text: 'y', by: ['E1'] }], pick: 'O1' }
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'compare', text: 'which?', matrix, answer: 'C1' }], claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 'a', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'a is fast', supports: ['E1'] }] })
    put(root, 'src/Shipping.cs', '// x\n'.repeat(20) + source)
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B1 for claim-refuter: C1, C2$/m)
    assert.match(t.read('workspace/brief-B1.md'), /^- E1: src\/Shipping\.cs:24-26$/m)
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld'), result('B1', 'C2', 'weakened')] }), /^ {2}C1 likely \| C2 is likely$/m)
  })

  test('a search is narrowed by naming only what is new', async () => {
    const root = project({ '.gitignore': '/.agent/.local/\ndata/\n' }), t = await open(root)
    put(root, 'data/a.txt', 'x\n')
    assert.match(await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'freelimit', ignoreCase: true, not: ['docs'] }] }), /unread 1: data/)
    assert.match(await t.add({ scans: [{ id: 'S1', not: ['docs', 'data'] }] }), /^S1 2 hit\(s\), \d+ file\(s\) searched, 0 new$/m)
    const { find, ignoreCase, not } = t.ledger().scans[0]
    assert.deepEqual([find, ignoreCase, not], ['freelimit', true, ['docs', 'data']])
    for (const change of [{ not: ['data'] }, { find: 'other' }, { ignoreCase: false }]) await t.reject(/this ID was used for a different search/, { scans: [{ id: 'S1', ...change }] })
  })
})
