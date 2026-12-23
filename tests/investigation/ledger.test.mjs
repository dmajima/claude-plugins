// Run the published command against disposable repositories. No network, no user configuration.
import assert from 'node:assert/strict'
import { execFile, execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const script = join(repo, 'plugins/investigation/references/scripts/ledger.mjs')
const clean = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key)))
const env = { ...clean, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: join(repo, '.agent/.local/none') }
const put = (root, path, content) => { mkdirSync(dirname(join(root, path)), { recursive: true }); writeFileSync(join(root, path), content) }
const git = (root, ...args) => execFileSync('git', ['-c', 'core.autocrlf=false', '-c', 'user.name=Fixture Author', '-c', 'user.email=t@example.invalid', ...args], { cwd: root, env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim()
const commit = (root, message) => { git(root, 'add', '-A'); git(root, 'commit', '-qm', message); return git(root, 'rev-parse', 'HEAD') }

const source = 'class Shipping {\n  // free from 5000\n  decimal Fee(decimal total, bool member) {\n    var limit = config.Get("FreeLimit", 5000);\n    if (member) return 0;\n    return total >= limit ? 0 : 550;\n  }\n}\n'
function project(extra = {}, { ignore = true } = {}) {
  const root = sandbox('inv-')
  git(root, 'init', '-q', '-b', 'main')
  put(root, '.gitignore', ignore ? '/.agent/.local/\n' : 'node_modules/\n')
  for (const [path, content] of Object.entries({ 'src/Shipping.cs': source, 'app.config': '<add key="FreeLimit" value="8000" />\n', 'docs/spec.md': 'free from 5000\n', ...extra })) put(root, path, content)
  commit(root, 'first')
  return root
}
const run = (root, ...args) => new Promise(resolve => execFile(process.execPath, [script, ...args, '--root', root], { cwd: repo, env, encoding: 'utf8', windowsHide: true },
  (error, stdout, stderr) => resolve({ code: error ? error.code : 0, out: stdout, err: stderr })))
async function ok(root, ...args) { const r = await run(root, ...args); assert.equal(r.code, 0, args.join(' ') + '\n' + r.err + r.out); return r.out }
async function fails(pattern, root, ...args) { const r = await run(root, ...args); assert.equal(r.code, 1, r.out); assert.match(r.err, /^ERROR\n/); assert.match(r.err, pattern); return r.err }

let serial = 0
async function open(root, ...options) {
  const out = await ok(root, 'start', '--topic', 't', ...options)
  const task = /^task (\S+)$/m.exec(out)[1]
  const dir = join(root, '.agent/.local/work', task)
  const write = notes => { const name = `workspace/n${++serial}.json`; put(dir, name, typeof notes === 'string' ? notes : JSON.stringify(notes)); return name }
  return {
    task, dir, out,
    add: notes => ok(root, 'add', '--task', task, '--notes', write(notes)), reject: (pattern, notes) => fails(pattern, root, 'add', '--task', task, '--notes', write(notes)),
    do: (operation, ...args) => ok(root, operation, '--task', task, ...args), refuse: (pattern, operation, ...args) => fails(pattern, root, operation, '--task', task, ...args),
    ledger: () => JSON.parse(readFileSync(join(dir, 'investigation.json'), 'utf8')), read: path => readFileSync(join(dir, path), 'utf8')
  }
}
const q = { id: 'Q1', type: 'explain', text: 'When is shipping free?' }
const fee = { id: 'E1', path: 'src/Shipping.cs', lines: '4-6', expect: 'FreeLimit', fact: 'members pay nothing' }
const base = { title: 'Shipping', request: 'Find the rule', questions: [{ ...q, answer: 'C1' }], evidence: [fee], claims: [{ id: 'C1', q: 'Q1', text: 'Members always ship free', supports: ['E1'] }] }
const result = (brief, target, verdict, extra) => ({ brief, target, verdict, tried: ['looked for another path'], opened: ['src/Shipping.cs:1-8'], ...extra })

describe('ledger', { concurrency: 8 }, () => {
  test('stops before writing when the work folder is not ignored or already tracked', async () => {
    const root = project({}, { ignore: false })
    await fails(/\.agent\/\.local\/ is not ignored/, root, 'start', '--topic', 't')
    assert.ok(!existsSync(join(root, '.agent')))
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
    await fails(/does not belong to/, root, 'list', '--notes', 'x')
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
    await t.reject(/put the file under inputs\/ or evidence\//, { evidence: [{ ...good.log, id: 'E9', path: 'progress.md' }] })
    await t.reject(/does not change docs\/spec\.md/, { evidence: [{ ...good.commit, id: 'E9', path: 'docs/spec.md' }] })
    put(t.dir, 'inputs/app.log', 'other\n')
    assert.match(await t.do('recheck'), /^E3 changed: inputs\/app\.log:2$/m)
  })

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
    const error = await t.reject(/evidence\[0\]\.fact: looks like a secret value/, { evidence: [{ ...fee, id: 'E9', fact: 'the value is ' + secret }] })
    assert.ok(!error.includes(secret))
    await t.reject(/files that hold secrets/, { evidence: [{ id: 'E9', path: 'server.pem', lines: 1, expect: 'x', fact: 'f' }] })
  })

  test('keeps every hit, and an unsorted hit keeps the question open', async () => {
    const root = project({ 'web/a.js': 'use("FreeLimit")\n', 'tests/a.cs': 'FreeLimit\nFreeLimit\n' })
    const t = await open(root)
    const out = await t.add({ ...base, questions: [{ ...q, type: 'impact', answer: 'C1' }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }, { id: 'S2', q: 'Q1', find: 'Shipping' }],
      claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'These are all places', supports: ['S1', 'S2'] }] })
    assert.match(out, /^S1 5 hit\(s\) in \d+ file\(s\), 5 new$/m)
    assert.match(out, /partial likely \| todo: 6 hit\(s\) unsorted/)
    assert.match(await t.do('show', '--q', 'Q1'), /^Q1 unsorted: 6 hit\(s\) in 4 file\(s\)\napp\.config \(1\)\n {2}1: /)
    await t.reject(/reason is required/, { sort: [{ q: 'Q1', match: 'tests/**', as: 'out' }] })
    await t.add({ sort: [{ q: 'Q1', match: 'tests/**', as: 'out', reason: 'test code' }, { q: 'Q1', match: '**', as: 'in', label: 'use', unsorted: true }] })
    assert.equal((await t.do('show', '--q', 'Q1', '--state', 'out')).split('\n')[0], 'Q1 out: 2 hit(s) in 1 file(s)')
    // New code appears: the same search finds it, and it must be sorted before the list is complete again.
    put(root, 'web/b.js', 'FreeLimit\n')
    assert.match(await t.do('recheck'), /^S1 5 -> 6 hit\(s\)\n {2}\+ web\/b\.js:1 FreeLimit$/m)
    assert.match(await t.add({ scans: [{ find: 'FreeLimit', id: 'S1', q: 'Q1' }] }), /^S1 6 hit\(s\) in \d+ file\(s\), 1 new[\s\S]*1 hit\(s\) unsorted/m)
    await t.reject(/used for a different search/, { scans: [{ id: 'S1', q: 'Q1', find: 'Other' }] })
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
    await t.reject(/changed after B1 was issued/, { claims: [{ id: 'C1', text: 'Everyone ships free' }], reviews: [result('B1', 'C1', 'upheld')] })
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
    await t.reject(/a reviewed claim already uses this ID/, { evidence: [{ ...fee, lines: 4 }] })
    await t.reject(/a counterexample cannot settle itself/, { claims: [{ id: 'C1', settled: [{ against: 'E2', by: ['E2'], why: 'w' }] }] })
    await t.add({ questions: [{ id: 'Q1', answer: 'C2' }], claims: [{ id: 'C2', q: 'Q1', text: 'Only members always ship free', supports: ['E1', 'E2'], replaces: 'C1' }] })
    await t.reject(/already replaced by C2/, { claims: [{ id: 'C3', q: 'Q1', text: 't', supports: ['E1'], replaces: 'C1' }] })
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B2 for claim-refuter: C2$/m)
    assert.match(await t.add({ reviews: [result('B2', 'C2', 'upheld')] }), /answered confirmed/)
    await t.do('report')
    assert.match(t.read('report.md'), /## 検討して退けた見方\n\n- C1 Members always ship free — 反証 E2 が成り立つ/)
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
    for (const plain of ['See src/Shipping.cs', 'FreeLimit is 8000', 'Fixture Author changed it', 'since ' + git(root, 'rev-parse', '--short', 'HEAD')]) {
      await t.add({ questions: [{ id: 'Q1', plain }], gaps: [{ id: 'G1', q: 'Q1', text: 'g', needs: 'n', effect: 'The amount may change' }] })
      await t.refuse(/still contains internal details/, 'report', '--for', 'external')
    }
    await t.add({ questions: [{ id: 'Q1', plain: 'Members always ship free.' }] })
    await t.do('report', '--for', 'external')
    const text = t.read('report-external.md')
    assert.match(text, /下書き[\s\S]*Members always ship free\.[\s\S]*確認が残っている点:\n\n- The amount may change/)
  })

  test('compares old evidence with the present without touching the old ledger', async () => {
    const root = project({ 'src/Same.cs': 'one\ntwo keep\nthree\n', 'src/Gone.cs': 'unique text here\nsecond line\nthird line\n', 'src/Folder/Moved.cs': 'alpha beta\ngamma delta\nepsilon zeta\n' })
    const t = await open(root)
    const at = (id, path, lines, expect) => ({ id, path, lines, expect, fact: 'f' })
    await t.add({ ...base, evidence: [fee, at('E2', 'src/Same.cs', 2, 'keep'), at('E3', 'src/Gone.cs', '1-3', 'unique'), at('E4', 'src/Folder/Moved.cs', '1-3', 'gamma'), at('E5', 'app.config', 1, 'FreeLimit')],
      claims: [{ ...base.claims[0], supports: ['E1', 'E2'] }, { id: 'C2', q: 'Q1', text: 'b', supports: ['E3'] }, { id: 'C3', q: 'Q1', text: 'c', supports: ['C2', 'E4'] }, { id: 'C4', q: 'Q1', text: 'd', supports: ['E5'] }] })
    const before = t.read('investigation.json')
    assert.match(await t.do('recheck'), /nothing changed\nno claim is affected/)
    put(root, 'src/Shipping.cs', '// header\n\n' + source)
    rmSync(join(root, 'src/Gone.cs'))
    git(root, 'mv', 'src/Folder/Moved.cs', 'src/Moved.cs')
    put(root, 'app.config', '<add key="FreeLimit" value="9000" />\n')
    const out = await t.do('recheck')
    for (const pattern of [/^E1 moved: src\/Shipping\.cs:4-6 -> src\/Shipping\.cs:6-8$/m, /^E3 missing: src\/Gone\.cs:1-3$/m, /^E4 moved: src\/Folder\/Moved\.cs:1-3 -> src\/Moved\.cs:1-3$/m, /^E5 changed: app\.config:1$/m,
      /^C2 needs another look: E3 missing$/m, /^C3 needs another look: rests on C2$/m, /^C4 needs another look: E5 changed$/m]) assert.match(out, pattern)
    assert.doesNotMatch(out, /^E2|^C1 needs/m)
    assert.equal(t.read('investigation.json'), before)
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

  test('two updates at the same time lose nothing', async () => {
    const root = project()
    const t = await open(root)
    await t.add(base)
    put(t.dir, 'workspace/a.json', JSON.stringify({ gaps: [{ id: 'G1', q: 'Q1', text: 'a', needs: 'n' }] }))
    put(t.dir, 'workspace/b.json', JSON.stringify({ gaps: [{ id: 'G2', q: 'Q1', text: 'b', needs: 'n' }] }))
    const pair = await Promise.all(['a', 'b'].map(name => run(root, 'add', '--task', t.task, '--notes', `workspace/${name}.json`)))
    const kept = t.ledger().gaps.map(g => g.id).sort()
    assert.equal(kept.length, pair.filter(r => r.code === 0).length)
    for (const r of pair) if (r.code) assert.match(r.err, /changed while this command was running/)
    assert.ok(!existsSync(join(t.dir, 'investigation.json.lock')))
    assert.ok(!readdirSync(t.dir).some(name => name.endsWith('.tmp')))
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
    for (const args of [['show'], ['brief', '--for', 'claim-refuter'], ['report'], ['recheck']]) await t.do(...args)
    await ok(root, 'list')
    assert.ok(!existsSync(marker))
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
})
