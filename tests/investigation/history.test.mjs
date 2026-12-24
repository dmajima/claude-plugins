// The history of a repository, as far as an investigation needs it.
import assert from 'node:assert/strict'
import { mkdtempSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { differences } from '../../plugins/investigation/references/scripts/ledger/diff.mjs'
import { sandbox } from '../wave0/sandbox.mjs'
import { commit, git, open, project, put, source } from './helper.mjs'

const short = id => id.slice(0, 10), listed = out => out.trim().split('\n').map(row => row.slice(0, 10))

test('two versions of a file are compared without losing a line', () => {
  let seed = 7; const random = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed % n }, differs = (a, b) => {
    // Whatever lies between two parts is the same in both versions, and so is what lies before the first and after the last one.
    let i = 0, j = 0, count = 0
    for (const [p, pEnd, q, qEnd] of [...differences(a, b), [a.length, a.length, b.length, b.length]]) { assert.deepEqual(a.slice(i, p), b.slice(j, q)); assert.ok(p >= i && q >= j); [i, j] = [pEnd, qEnd]; count += pEnd - p + qEnd - q }
    assert.deepEqual([i, j], [a.length, b.length]); return count
  }
  for (let n = 0; n < 2000; n++) { const words = 1 + random(6), some = () => Array.from({ length: random(9) }, () => 'w' + random(words)); differs(some(), some()) }
  assert.equal(differs(['a', 'b', 'c', 'd'], ['a', 'x', 'c', 'd', 'e']), 3); assert.equal(differs(['x', 'a', 'b'], ['a', 'b', 'x']), 2); assert.equal(differs(['x', 'a', 'b', 'a', 'y'], ['z', 'a', 'a', 'w']), 5)
  // Long files are read by the lines that stand in them once. Without any, one follows the other.
  const long = Array.from({ length: 30000 }, (_, i) => 'line ' + (i % 3 ? i : 'same')), edited = long.flatMap((line, i) => i % 97 === 5 ? [] : i % 101 === 7 ? [line, 'new ' + i] : [line]), began = Date.now()
  assert.ok(differs(long, edited) < 1000); assert.equal(differs(long, [...long.slice(20000), ...long.slice(0, 20000)]), 20000); assert.equal(differs(long.map((_, i) => 'x' + i % 5), long.map((_, i) => 'y' + i % 5)), 60000)
  // Behind the last line that stands only once, equal lines still count.
  const tail = Array.from({ length: 900 }, () => 'same'); assert.ok(differs([...long, 'p', ...tail, 'q'], [...edited, ...tail, 'r']) < 1000); assert.ok(Date.now() - began < 10000)
})

describe('history', { concurrency: 8 }, () => {
  test('what became of a file since it was recorded is shown without opening it, also when that is not committed', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = (limit, n) => `export const conf = {\n  limit: ${limit},\n  a: 1,\n  b: 1,\n  c: 1,\n  d: 1,\n  apiKey: "${value(n)}"\n}\n`, root = project({ 'conf.js': text(4000, 1) }); put(root, 'conf.js', text(5000, 1)); const sha = commit(root, 'raise')
    put(root, 'open.js', 'fee(1)\n'); const t = await open(root), look = (...args) => t.do('history', '--since', ...args), refuse = (pattern, ...args) => t.refuse(pattern, 'history', '--since', ...args); put(t.dir, 'inputs/a.log', 'fee 1\n')
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 2, expect: 'limit', fact: 'f' }, { id: 'E2', kind: 'commit', commit: sha, path: 'conf.js', expect: 'limit: 5000', fact: 'f' }, { id: 'E3', kind: 'log', path: 'inputs/a.log', lines: 1, expect: 'fee', origin: 'user', fact: 'f' }, { id: 'E4', path: 'open.js', lines: 1, expect: 'fee', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'limit' }] })
    assert.equal(await look('E1'), `conf.js, ${short(sha)} -> the file as it is now\nnothing in it is different\n`)
    put(root, 'conf.js', text(8000, 1)); commit(root, 'raise again'); put(root, 'conf.js', text(8000, 2))
    const told = `conf.js, ${short(sha)} -> the file as it is now\n@@ line 1\n      1 export const conf = {\n-     2   limit: 5000,\n+     2   limit: 8000,\n      3   a: 1,\n      4   b: 1,\n      5   c: 1,\n      6   d: 1,\n-     7   apiKey: "****"\n+     7   apiKey: "****" (a hidden value in it is new or changed)\n      8 }\n`
    for (const args of [['E1'], ['E2'], ['S1', '--path', 'conf.js'], ['S1', '--path', join(root, 'conf.js')]]) assert.equal(await look(...args), told)
    assert.match(await t.do('recheck'), /^To see what changed: history --since E1, or history --since S1 --path <file>$/m)
    assert.match(await look('E1', '--limit', '3'), /^conf\.js.+\n@@ line 1\n.+\n-.+\n\.\.\. 8 more\. Raise --limit\n$/)
    // A file that got another name is followed.
    git(root, 'mv', 'conf.js', 'settings.js'); commit(root, 'rename'); for (const args of [['E1'], ['E2'], ['S1', '--path', 'conf.js']]) assert.match(await look(...args), /^conf\.js, \w{10} -> settings\.js\n@@ line 1\n/)
    for (const [pattern, ...args] of [[/E9 is not in this ledger/, 'E9'], [/E3 does not quote a file of a repository/, 'E3'], [/\w{10} has no open\.js\. The file is new, or it had another name then/, 'E4'], [/\w{10} has no settings\.js\. The file is new, or/, 'S1', '--path', 'settings.js'], [/give --path with a file in which S1 finds something/, 'S1'], [/E1 names its file already\. Leave out --path/, 'E1', '--path', 'conf.js'], ...[['--commit', sha], ['--repo', 'api'], ['--lines', '1'], ['--find', 'x'], ['--at', 'HEAD']].map(more => [/--since goes with --path and --limit only/, 'E1', ...more]), [/invalid --since/, 'x']]) await refuse(pattern, ...args)
  })

  test('what was not committed at that time is named, values that were hidden then stay hidden, and long lines are cut where they differ', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), wide = n => `var a="${'x'.repeat(900)}";var limit=${n};var b="${'y'.repeat(900)}"\n`
    const root = project({ 'conf.js': `use("${value(1)}", 5)\nrun()\n`, 'packed.js': wide(4000), 'old.js': 'fee(1)\nfee(2)\nfee(3)\n' }); put(root, '.env', `API_KEY=${value(1)}\n`); put(root, 'old.js', 'fee(1)\nfee(5)\nfee(3)\n'); git(root, 'mv', 'packed.js', 'p.js'); const t = await open(root), look = (...args) => t.do('history', '--since', ...args); git(root, 'mv', 'p.js', 'packed.js')
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 1, expect: 'use(', fact: 'f' }, { id: 'E2', path: 'old.js', lines: 2, expect: 'fee(5)', fact: 'f' }, { id: 'E3', path: 'packed.js', lines: 1, expect: 'limit=4000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'use(' }, { id: 'S2', q: 'Q1', find: 'fee(' }] })
    // The secret is another one now, and nothing tells any more that the old one was a secret.
    put(root, '.env', `API_KEY=${value(2)}\n`); put(root, 'conf.js', `use("${value(2)}", 5)\nrun()\n`)
    for (const args of [['E1'], ['S1', '--path', 'conf.js']]) { const out = await look(...args); assert.match(out, /^conf\.js, \w{10} -> the file as it is now\n@@ line 1\n- {5}1 use\("\*{4}", 5\)\n\+ {5}1 use\("\*{4}", 5\) \(a hidden value in it is new or changed\)\n {6}2 run\(\)\n$/); assert.ok(!out.includes(value(1)) && !out.includes(value(2))) }
    for (const args of [['E2'], ['S2', '--path', 'old.js']]) assert.match(await look(...args), new RegExp(`^old\\.js, \\w{10} -> the file as it is now\nWhat was not committed when ${args[0]} was recorded is shown here as well\n@@ line 1\n {6}1 fee\\(1\\)\n- {5}2 fee\\(2\\)\n\\+ {5}2 fee\\(5\\)\n`))
    put(root, 'packed.js', wide(8000)); assert.match(await look('E3'), /^- {5}1 …x{60,80}";var limit=4000;var b="y+…\n\+ {5}1 …x{60,80}";var limit=8000;var b="y+…\n$/m)
    assert.match(await t.do('history', '--commit', commit(root, 'raise'), '--path', 'packed.js'), /^@@ -1 \+1 @@\n-…x{60,80}";var limit=4000;var b="y+…\n\+…x{60,80}";var limit=8000;var b="y+…\n$/m)
    // More lines came than went: each long one is cut, and the last ones have nothing to stand against.
    put(root, 'packed.js', wide(9000) + wide(1) + 'short\n'); const more = await look('E3'); assert.match(more, /limit=9000;[^]*\n\+ {5}2 var a="x+…\n\+ {5}3 short\n$/); assert.ok(more.split('\n').every(line => line.length < 420))
    // Lines that only changed places hold no other value.
    put(root, '.env', `API_KEY=${value(1)}\n`); put(root, 'conf.js', `run()\nuse("${value(1)}", 5)\n`); assert.doesNotMatch(await look('E1'), /new or changed/)
  })

  test('only the line whose hidden value is another one says so, and the last lines of a file and of a line are shown', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = (key, limit) => `export const conf = {\n  apiKey: "${value(key)}", limit: ${limit},\n  other: ${limit}\n}`, wide = n => `var a="${'x'.repeat(900)}";var limit=${n}\n`, root = project({ 'conf.js': text(1, 5), 'packed.js': wide(4000) }), t = await open(root), look = async id => (await t.do('history', '--since', id)).split('\n').slice(1)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 3, expect: 'other', fact: 'f' }, { id: 'E2', path: 'packed.js', lines: 1, expect: 'limit=4000', fact: 'f' }] })
    const rows = (note = '') => ['@@ line 1', '      1 export const conf = {', '-     2   apiKey: "****", limit: 5,', '-     3   other: 5', `+     2   apiKey: "****", limit: 6,${note}`, '+     3   other: 6', '      4 }', '']
    put(root, 'conf.js', text(1, 6)); assert.deepEqual(await look('E1'), rows()); put(root, 'conf.js', text(2, 6)); assert.deepEqual(await look('E1'), rows(' (a hidden value in it is new or changed)'))
    put(root, 'packed.js', wide(8000)); const [, gone, came] = await look('E2'); assert.match(gone, /^- {5}1 …x+";var limit=4000$/); assert.match(came, /^\+ {5}1 …x+";var limit=8000$/)
    assert.match(await t.do('history', '--commit', commit(root, 'raise'), '--path', 'conf.js'), /^\w{10} \d{4}-\d\d-\d\d\n/)
  })

  test('the version that was seen counts, whatever happened before it, and a file that was moved without a commit is found', async () => {
    const many = (...rows) => rows.join('\n') + '\n', root = project({ 'a.js': many('fee(1)', 'x', 'x', 'x', 'x', 'x', 'end(1)'), 'b.js': 'other(1)\n' }), side = project({ 'api.js': 'api(1)\n' }); put(side, 'new.js', 'api(2)\n')
    put(root, 'a.js', many('fee(2)', 'x', 'x', 'x', 'x', 'x', 'end(1)')); const sha = commit(root, 'raise'); put(root, 'a.js', many('fee(2)', 'x', 'x', 'x', 'x', 'x', 'end(2)')); const seen = commit(root, 'end'); put(root, 'b.js', many('other(1)', 'fee(3)', 'fee(4)'))
    const t = await open(root), look = (...args) => t.do('history', '--since', ...args), refuse = (pattern, ...args) => t.refuse(pattern, 'history', '--since', ...args), note = 'What was not committed when'
    await t.add({ title: 't', request: 'r', repos: [{ name: 'api', root: side }], questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'a.js', expect: 'fee(2)', fact: 'f' }, { id: 'E2', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }, { id: 'E3', repo: 'api', path: 'new.js', lines: 1, expect: 'api', fact: 'f' }, { id: 'E4', kind: 'commit', commit: sha, fact: 'f' }, { id: 'E5', path: 'b.js', lines: 3, expect: 'fee(4)', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'fee(2' }] })
    // Between the quoted commit and the day it was quoted, the file changed once more. That is no news.
    assert.equal(await look('E1'), `a.js, ${short(seen)} -> the file as it is now\nnothing in it is different\n`); assert.ok(!(await look('S1', '--path', 'a.js')).includes(note)); assert.ok((await look('S1', '--path', 'docs/spec.md')).includes(note))
    // Another search saw the file later. The first one still speaks of its own version.
    put(root, 'a.js', many('fee(2)', 'x', 'x', 'x', 'x', 'x', 'end(3)')); await t.add({ scans: [{ id: 'S2', q: 'Q1', find: 'end(3' }] }); assert.ok(!(await look('S1', '--path', 'a.js')).includes(note)); assert.ok((await look('S2', '--path', 'a.js')).includes(note))
    // The line stands below the end of the version in the commit, also one with a hidden value.
    put(root, 'lib/b.js', 'x\n'); commit(root, 'lib'); put(root, 'lib/b.js', `x\ny\nz\nconst apiKey = "${['s3cr', 'etValue'].join('')}"\n`); const later = await open(root); await later.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'lib/b.js', lines: 4, expect: 'const apiKey', fact: 'f' }] })
    assert.match(await later.do('history', '--since', 'E1'), /^What was not committed when E1 was recorded is shown here as well\n@@ line 1\n[^]*\n\+ {5}4 const apiKey = "\*{4}"\n$/m); put(root, 'lib/b.js', 'x\n')
    assert.match(await look('E5'), /^b\.js, \w{10} -> the file as it is now\nWhat was not committed when E5 was recorded is shown here as well\n@@ line 1\n {6}1 other\(1\)\n\+ {5}2 fee\(3\)\n\+ {5}3 fee\(4\)\n$/)
    await refuse(/new\.js had changes that were not committed when E3 was recorded, and no commit from that time is known/, 'E3'); await refuse(/E4 does not quote a file of a repository/, 'E4')
    put(root, 'lib/a.js', many('fee(2)', 'x', 'x', 'x', 'x', 'x', 'end(4)')); rmSync(join(root, 'a.js')); assert.match(await look('E2'), new RegExp(`^a\\.js, ${short(seen)} -> lib/a\\.js\n@@ line 5\n`))
  })

  test('a branch is compared with what it is now, and a copy that lost the old version says how to get it back', async () => {
    const root = project({ 'a.js': 'fee(1)\n' }), old = git(root, 'rev-parse', 'HEAD').trim(); git(root, 'branch', 'side'); git(root, 'tag', 'v1')
    const t = await open(root), look = (...args) => t.do('history', '--since', ...args); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', at: 'side', lines: 1, expect: 'fee', fact: 'f' }, { id: 'E2', path: 'a.js', at: 'v1', lines: 1, expect: 'fee', fact: 'f' }] })
    put(root, 'a.js', 'fee(2)\n'); const now = commit(root, 'two'); put(root, 'a.js', 'fee(3)\n')
    assert.match(await look('E1'), /-> the file as it is now\n@@ line 1\n- {5}1 fee\(1\)\n\+ {5}1 fee\(3\)\n$/)
    git(root, 'branch', '-f', 'side', now); assert.match(await look('E1'), new RegExp(`^a\\.js, ${short(old)} -> ${short(now)}\n@@ line 1\n- {5}1 fee\\(1\\)\n\\+ {5}1 fee\\(2\\)\n$`)); assert.match(await look('E2'), /\+ {5}1 fee\(3\)\n$/)
    git(root, 'checkout', '-qf', 'side'); git(root, 'rm', '-q', 'a.js'); commit(root, 'gone'); await t.refuse(/\w{10} has no a\.js any more/, 'history', '--since', 'E1')
    // A copy without the history holds one version only. Once it is taken again, the quoted one is gone.
    const from = project({ 'a.js': 'fee(1)\n' }), home = project(), short1 = await open(home, '--from', from, '--history', 'none'); await short1.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }] })
    assert.match(await short1.do('history', '--since', 'E1'), /^a\.js, \w{10} -> the copy as it is now\nnothing in it is different\n$/); put(from, 'a.js', 'fee(2)\n'); commit(from, 'two'); await short1.do('copy')
    await short1.refuse(/the version that E1 saw \(\w{10}\) is not here any more\. Take the copy again with --history all/, 'history', '--since', 'E1'); await short1.do('copy', '--history', 'all'); assert.match(await short1.do('history', '--since', 'E1'), /-> the copy as it is now\n@@ line 1\n- {5}1 fee\(1\)\n\+ {5}1 fee\(2\)\n$/)
  })

  test('a folder without Git, or without a commit, has no earlier version', async context => {
    const plain = realpathSync(mkdtempSync(join(tmpdir(), 'inv-plain-'))), fresh = sandbox('inv-'); context.after(() => rmSync(plain, { recursive: true, force: true, maxRetries: 10 })); git(fresh, 'init', '-q', '-b', 'main')
    for (const root of [plain, fresh]) { put(root, 'a.js', 'fee(1)\n'); const t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }] }); await t.refuse(/this folder has no history/, 'history', '--since', 'E1') }
  })


  test('finds the commit that brought a word, changed a line or belongs to a file under its old name', async () => {
    const root = project(), first = git(root, 'rev-parse', 'HEAD')
    put(root, 'src/Shipping.cs', source.replace('550', '600')); const fee = commit(root, 'raise the fee')
    git(root, 'mv', 'src/Shipping.cs', 'src/Fee.cs'); const moved = commit(root, 'rename')
    put(root, 'docs/spec.md', 'free from 8000\n'); const spec = commit(root, 'docs')
    const t = await open(root), look = (...args) => t.do('history', ...args)
    assert.deepEqual(listed(await look()), [spec, moved, fee, first].map(short))
    assert.deepEqual(listed(await look('--path', 'src/Fee.cs')), [moved, fee, first].map(short))
    assert.deepEqual(listed(await look('--path', join(root, 'src/Fee.cs'), '--lines', '6')), [fee, first].map(short))
    assert.deepEqual(listed(await look('--path', 'src/Fee.cs', '--lines', '1-3')), [first].map(short))
    assert.deepEqual(listed(await look('--find', '600')), [fee].map(short))
    assert.deepEqual(listed(await look('--find', '8000', '--path', 'docs')), [spec].map(short))
    assert.deepEqual(listed(await look('--at', fee.slice(0, 9))), [fee, first].map(short))
    assert.match(await look('--limit', '2'), /^\w{10} \d{4}-\d\d-\d\d docs\n\w{10} .+ rename\n\.\.\. there are older ones\. Raise --limit/)
    // Nothing found is no answer while the question was put in the wrong way.
    assert.equal((await look('--path', 'none.txt')).trim(), 'no commit fits. There is no none.txt in this version')
    assert.equal((await look('--path', 'SRC/fee.cs')).trim(), 'no commit fits. Upper and lower case matter: src/Fee.cs')
    assert.equal((await look('--find', 'neverThere')).trim(), 'no commit fits')
    assert.match(await look('--find', '送料'), /^no commit fits\. Git looks for "送料" in UTF-8 only, and a file in Shift_JIS or EUC-JP never matches\. Search for a word of ASCII letters/)
    assert.match(await look('--commit', fee), new RegExp(`^${short(fee)} \\d{4}-\\d\\d-\\d\\d\nraise the fee\nchanged:\n  M src/Shipping\\.cs$`, 'm'))
    assert.match(await look('--commit', moved), /^ {2}R100 src\/Shipping\.cs src\/Fee\.cs$/m)
    const patch = await look('--commit', fee, '--path', 'src/Shipping.cs')
    assert.ok(patch.includes('-    return total >= limit ? 0 : 550;') && patch.includes('+    return total >= limit ? 0 : 600;'))
  })

  test('hides secrets and addresses, and names nobody', async () => {
    const value = ['h1st', 'oryKey', 99].join(''), root = project({ 'conf/app.yml': 'name: a\n' })
    put(root, '.env', `API_TOKEN=${value}\n`); put(root, 'conf/app.yml', `name: a\ndb_password: ${value}\n`); put(root, 'conf/server.pem', 'x\n')
    const id = commit(root, `set password=${value} for ops@corp-example.test\n\nAsk ops@corp-example.test, token ${value}`)
    const t = await open(root), all = await t.do('history') + await t.do('history', '--commit', id) + await t.do('history', '--commit', id, '--path', 'conf/app.yml') + await t.do('history', '--commit', id, '--path', '.env')
    assert.ok(!all.includes(value) && !all.includes('ops@corp') && !all.includes('Fixture Author'), all)
    assert.ok(all.includes('+db_password: ****') && all.includes('+API_TOKEN=****'))
    await t.refuse(/files that hold secrets are not shown: conf\/server\.pem/, 'history', '--commit', id, '--path', 'conf/server.pem')
  })

  test('looks into a copy, and says where its history was cut off', async () => {
    const origin = project(), first = git(origin, 'rev-parse', 'HEAD')
    put(origin, 'app.config', '<add key="FreeLimit" value="9000" />\n'); const last = commit(origin, 'raise the limit')
    const root = project(), t = await open(root)
    await t.do('copy', '--from', origin, '--as', 'api'); await t.do('copy', '--from', origin, '--as', 'cut', '--history', 'none')
    const path = `.agent/.local/work/${t.task}/workspace/repos/api/app.config`
    assert.deepEqual(listed(await t.do('history', '--repo', 'api', '--path', path)), [last, first].map(short))
    assert.match(await t.do('history', '--repo', 'cut'), new RegExp(`^${short(last)} .+ raise the limit \\(the history of this copy begins here`))
    const cut = await t.do('history', '--repo', 'cut', '--commit', last)
    assert.ok(cut.includes('the history of this copy begins here') && cut.includes('raise the limit') && !cut.includes('changed:'))
    await t.refuse(/the history of this copy begins with/, 'history', '--repo', 'cut', '--commit', last, '--path', 'app.config')
  })

  test('says that numbers of lines count in the last commit', async () => {
    const root = project(), t = await open(root), path = 'src/Shipping.cs', told = /^src\/Shipping\.cs has changes that are not committed\. These numbers count in the last commit, where other words may stand at 4-5$/m
    assert.doesNotMatch(await t.do('history', '--path', path, '--lines', '4-5'), told); put(root, path, '// new\n' + source); assert.match(await t.do('history', '--path', path, '--lines', '4-5'), told)
    assert.doesNotMatch(await t.do('history', '--path', path), told); assert.doesNotMatch(await t.do('history', '--path', path, '--lines', '4-5', '--at', 'main'), told)
  })

  test('explains what it cannot do', async () => {
    const root = project(), t = await open(root)
    for (const [pattern, ...args] of [[/--lines goes with --path, and without --find/, '--lines', '1'], [/--lines goes with --path, and without --find/, '--lines', '1', '--path', 'app.config', '--find', 'x'], [/give --find one short word/, '--find', ' '], [/unknown repo name: api/, '--repo', 'api'],
      [/--commit goes with --path only/, '--commit', 'HEAD', '--find', 'x'], [/unknown revision: gone/, '--commit', 'gone'], [/invalid --limit/, '--limit', '0'], [/does not change docs\/none\.md/, '--commit', 'HEAD~0', '--path', 'docs/none.md'], [/invalid path/, '--path', '../x'], [/git log failed: .*(?:has only|no path)/, '--path', 'app.config', '--lines', '90-95']]) await t.refuse(pattern, 'history', ...args)
  })
})
