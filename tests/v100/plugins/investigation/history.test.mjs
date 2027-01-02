// The history of a repository, as far as an investigation needs it.
import assert from 'node:assert/strict'
import { cpSync, mkdtempSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { differences } from '../../../../distributions/claude-code/investigation/scripts/ledger/diff.mjs'
import { inTime, worked } from '../../support/clock.mjs'
import { commit, concurrency, git, ok, open, project, put, runWith, sandbox, source } from './helper.mjs'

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
  const long = Array.from({ length: 30000 }, (_, i) => 'line ' + (i % 3 ? i : 'same')), edited = long.flatMap((line, i) => i % 97 === 5 ? [] : i % 101 === 7 ? [line, 'new ' + i] : [line]), began = worked()
  assert.ok(differs(long, edited) < 1000); assert.equal(differs(long, [...long.slice(20000), ...long.slice(0, 20000)]), 20000); assert.equal(differs(long.map((_, i) => 'x' + i % 5), long.map((_, i) => 'y' + i % 5)), 60000)
  // Behind the last line that stands only once, equal lines still count.
  const tail = Array.from({ length: 900 }, () => 'same'); assert.ok(differs([...long, 'p', ...tail, 'q'], [...edited, ...tail, 'r']) < 1000); inTime(began, 10000)
})

describe('history', { concurrency }, () => {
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
    for (const [pattern, ...args] of [[/E9 is not in this ledger/, 'E9'], [/E3 does not quote a file of a repository/, 'E3'], [/give --path with a file that S1 searched/, 'S1'], [/E1 names its file already\. Leave out --path/, 'E1', '--path', 'conf.js'], ...[['--commit', sha], ['--repo', 'api'], ['--lines', '1'], ['--find', 'x'], ['--at', 'HEAD']].map(more => [/--since goes with --path and --limit only/, 'E1', ...more]), [/invalid --since/, 'x']]) await refuse(pattern, ...args)
  })

  test('without an earlier version, what was recorded stands beside the lines of today, and nothing hidden is shown', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), root = project({ '.gitignore': '/.agent/.local/\nlocal/\n', 'big.txt': 'x'.repeat(5 * 1024 * 1024 + 1) }), rows = Array.from({ length: 100 }, (_, i) => `run(${i + 1})`), yml = n => `shop:\n  name: demo\npayment:\n  password: ${value(n)}\n  retries: 3\n`, t = await open(root), look = (...args) => t.do('history', '--since', ...args)
    put(root, 'long.js', rows.join('\n') + '\n'); put(root, 'many.js', 'step\n'.repeat(300)); put(root, 'new.yml', yml(1)); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'long.js', lines: 50, expect: 'run(50)', fact: 'f' }, { id: 'E2', path: 'new.yml', lines: 4, expect: 'password', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'legacyFee' }, { id: 'S2', q: 'Q1', find: 'run(9' }, { id: 'S4', q: 'Q1', find: 'step' }] })
    // A short file is shown from its first line, also when the place lies further down.
    put(root, 'short.js', rows.slice(0, 40).join('\n') + '\n'); await t.add({ evidence: [{ id: 'E3', path: 'short.js', lines: 30, expect: 'run(30)', fact: 'f' }] }); assert.match(await look('E3'), /\nthe file as it is now:\n@@ line 1\n {6}1 run\(1\)\n[^]*\n {5}40 run\(40\)\n$/)
    const why = `${short(git(root, 'rev-parse', 'HEAD'))} does not hold it. It was not committed then, or it had another name`, around = (from, to, change = {}) => Array.from({ length: to - from + 1 }, (_, i) => `${String(from + i).padStart(7)} ${change[from + i] ?? rows[from + i - 1]}\n`).join('')
    put(root, 'long.js', rows.with(51, 'stop(52)').join('\n') + '\n'); assert.equal(await look('E1'), `long.js: ${why}\nrecorded in E1:\n     50 run(50)\nthe file as it is now:\n@@ line 35\n${around(35, 65, { 52: 'stop(52)' })}`)
    // Of many lines only the first ones are named, and the rest is counted.
    assert.match(await look('S4', '--path', 'many.js'), /^many\.js: .+\nrecorded in S4:\n {6}1 step\n(?: +\d+ step\n){39}\.\.\. 260 more\nthe file as it is now:\n@@ line 1\n/)
    // The places that a search names now lie close together or far apart. One that is gone still shows where it stood.
    assert.equal(await look('S2', '--path', 'long.js'), `long.js: ${why}\nrecorded in S2:\n${[9, ...Array.from({ length: 10 }, (_, i) => 90 + i)].map(n => around(n, n)).join('')}the file as it is now:\n@@ line 1\n${around(1, 24)}@@ line 75\n${around(75, 100)}`)
    put(root, 'long.js', rows.map(row => row.replace('run(9', 'walk(9')).join('\n') + '\n'); assert.match(await look('S2', '--path', 'long.js'), /^S2 finds nothing in the file as it is now\nthe file as it is now:\n@@ line 1\n[^]*\n {5}90 walk\(90\)\n/m); assert.match(await look('S2', '--path', 'long.js', '--limit', '3'), /\n {6}2 run\(2\)\n\.\.\. 49 more\. Raise --limit\n$/)
    put(root, 'new.yml', yml(2)); const out = await look('E2'); assert.match(out, /^recorded in E2:\n {6}4 {3}password: \*{4}\nthe file as it is now:\n@@ line 1\n {6}1 shop:\n {6}2 {3}name: demo\n {6}3 payment:\n {6}4 {3}password: \*{4}\n {6}5 {3}retries: 3\nThe hidden values in the recorded lines are not the same as then\n$/m); assert.ok(!out.includes(value(1)) && !out.includes(value(2)))
    // A file that Git leaves out turned up later. The search names it, and shows what it finds there.
    put(root, 'local/more.json', `{\n${'  "a": 1,\n'.repeat(70)}  "legacyFee": 1,\n  "password": "${value(3)}"\n}\n`); put(root, 'local/other.json', '{}\n'); assert.match(await t.do('recheck'), /^S1 cannot read 1 more file\(s\): local \(ignored by Git\)$/m)
    assert.match(await look('S1', '--path', 'local'), /^local: this is a folder\. Give --path with one of the files in it\n$/); assert.match(await look('S1', '--path', 'local/other.json'), /^local\/other\.json: .+\nS1 finds nothing in the file as it is now\n$/); assert.match(await look('S1', '--path', 'local/gone.json'), /^local\/gone\.json: file not found: local\/gone\.json\n$/)
    const more = await look('S1', '--path', 'local/more.json'); assert.match(more, /^local\/more\.json: .+\nthe file as it is now:\n@@ line 57\n[^]*\n {5}72 {3}"legacyFee": 1,\n {5}73 {3}"password": "\*{4}"\n {5}74 \}\nIt holds hidden values, and nobody can tell here whether one of them changed\n$/); assert.ok(!more.includes(value(3)))
    // Nobody read the earlier version of this one, because it was too large.
    put(root, 'big.txt', 'a\nlegacyFee\n'); assert.match(await look('S1', '--path', 'big.txt'), /^big\.txt: the earlier version is too large to compare\nthe file as it is now:\n@@ line 1\n {6}1 a\n {6}2 legacyFee\n$/)
    // An expression that never comes to an end stops for a file, and says so here as well.
    put(root, 'local/slow.txt', 'a'.repeat(60) + 'b\n'); await t.add({ scans: [{ id: 'S3', q: 'Q1', regex: '(a+)+$' }] }); await t.refuse(/the expression takes too long in this file/, 'history', '--since', 'S3', '--path', 'local/slow.txt')
    put(root, 'k8s/secret.yaml', 'a: legacyFee\n'); await t.refuse(/files that hold secrets are neither quoted nor searched: k8s\/secret\.yaml/, 'history', '--since', 'S1', '--path', 'k8s/secret.yaml'); rmSync(join(root, 'new.yml')); assert.match(await look('E2'), /^new\.yml: file not found: new\.yml\nrecorded in E2:\n {6}4 {3}password: \*{4}\n$/)
  })

  test('a part names what it stands under, for the line that changed and not for those shown before it', async () => {
    const pad = Array.from({ length: 4 }, (_, i) => `  p${i}: 1\n`).join(''), yml = `shop:\n  list:\n    - a\n    - b\n  token: x\n${pad}mail:\n${pad}  host: a\n  port: 25\n`, md = '# Rules\n\n## Fees\n\none\ntwo\nthree\nfour 5000\n\n## Islands\n\none\ntwo\nthree\nfour 800\n', root = project({ 'a.yml': yml, 'spec.md': md }), t = await open(root), heads = async id => (await t.do('history', '--since', id)).split('\n').filter(row => row.startsWith('@@'))
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.yml', lines: 2, expect: 'list', fact: 'f' }, { id: 'E2', path: 'spec.md', lines: 1, expect: 'Rules', fact: 'f' }] })
    put(root, 'a.yml', yml.replace('token: x', 'token: y')); assert.deepEqual(await heads('E1'), ['@@ line 3, under shop:']); put(root, 'a.yml', yml.replace('host: a', 'host: b')); assert.deepEqual(await heads('E1'), ['@@ line 13, under mail:'])
    // A line that came at the end of a part belongs to that part, and not to the next one.
    put(root, 'a.yml', yml.replace('  p3: 1\nmail:', '  p3: 1\n  extra: 1\nmail:')); assert.deepEqual(await heads('E1'), ['@@ line 8, under shop:'])
    // A line that only went away stood in the earlier version, where the numbers are others.
    put(root, 'a.yml', yml.replace('    - a\n    - b\n', '').replace('  port: 25\n', '')); assert.deepEqual(await heads('E1'), ['@@ line 1', '@@ line 12, under mail:'])
    const wide = n => `function fee(${'total, '.repeat(20)}) {\n  a()\n  b()\n  c()\n  return ${n}\n}\n`; put(root, 'wide.js', wide(550)); commit(root, 'wide'); const next = await open(root); await next.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'wide.js', lines: 2, expect: 'a()', fact: 'f' }] }); put(root, 'wide.js', wide(600)); assert.match(await next.do('history', '--since', 'E1'), /^@@ line 3, under function fee\((?:total, )+t?o?t?a?l?,?…$/m)
    put(root, 'spec.md', md.replace('four 800', 'four 900').replace('5000', '8000')); assert.deepEqual(await heads('E2'), ['@@ line 6, under # Rules > ## Fees', '@@ line 13, under # Rules > ## Islands'])
  })

  test('what was not committed at that time is named, values that were hidden then stay hidden, and long lines are cut where they differ', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), wide = n => `var a="${'x'.repeat(900)}";var limit=${n};var b="${'y'.repeat(900)}"\n`
    const root = project({ 'conf.js': `use("${value(1)}", 5)\nrun()\n`, 'packed.js': wide(4000), 'old.js': 'fee(1)\nfee(2)\nfee(3)\n' }); put(root, '.env', `API_KEY=${value(1)}\n`); put(root, 'old.js', 'fee(1)\nfee(5)\nfee(3)\n'); git(root, 'mv', 'packed.js', 'p.js'); const t = await open(root), look = (...args) => t.do('history', '--since', ...args); git(root, 'mv', 'p.js', 'packed.js')
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 1, expect: 'use(', fact: 'f' }, { id: 'E2', path: 'old.js', lines: 2, expect: 'fee(5)', fact: 'f' }, { id: 'E3', path: 'packed.js', lines: 1, expect: 'limit=4000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'use(' }, { id: 'S2', q: 'Q1', find: 'fee(' }] })
    // The secret is another one now, and nothing tells any more that the old one was a secret.
    put(root, '.env', `API_KEY=${value(2)}\n`); put(root, 'conf.js', `use("${value(2)}", 5)\nrun()\n`)
    for (const args of [['E1'], ['S1', '--path', 'conf.js']]) { const out = await look(...args); assert.match(out, /^conf\.js, \w{10} -> the file as it is now\n@@ line 1\n- {5}1 use\("\*{4}", 5\)\n\+ {5}1 use\("\*{4}", 5\) \(a hidden value in it is new or changed\)\n {6}2 run\(\)\n$/); assert.ok(!out.includes(value(1)) && !out.includes(value(2))) }
    for (const args of [['E2'], ['S2', '--path', 'old.js']]) assert.match(await look(...args), new RegExp(`^old\\.js, \\w{10} -> the file as it is now\nWhatever was not committed when ${args[0]} was recorded is shown here as well\nrecorded in ${args[0]}:\n(?: {6}\\d fee.+\n)*? {6}2 fee\\(5\\)\n(?: {6}3 .+\n)?@@ line 1\n {6}1 fee\\(1\\)\n- {5}2 fee\\(2\\)\n\\+ {5}2 fee\\(5\\)\n`))
    put(root, 'packed.js', wide(8000)); assert.match(await look('E3'), /^- {5}1 …x{60,80}";var limit=4000;var b="y+…\n\+ {5}1 …x{60,80}";var limit=8000;var b="y+…\n$/m)
    assert.match(await t.do('history', '--commit', commit(root, 'raise'), '--path', 'packed.js'), /^@@ -1 \+1 @@\n-…x{60,80}";var limit=4000;var b="y+…\n\+…x{60,80}";var limit=8000;var b="y+…\n$/m)
    // More lines came than went: each long one is cut, and the last ones have nothing to stand against.
    put(root, 'packed.js', wide(9000) + wide(1) + 'short\n'); const more = await look('E3'); assert.match(more, /limit=9000;[^]*\n\+ {5}2 …x+";var limit=1;var b="y+…\n\+ {5}3 short\n$/); assert.ok(more.split('\n').every(line => line.length < 420))
    // Lines that only changed places hold no other value.
    put(root, '.env', `API_KEY=${value(1)}\n`); put(root, 'conf.js', `run()\nuse("${value(1)}", 5)\n`); assert.doesNotMatch(await look('E1'), /new or changed/)
  })

  test('every part of a long line that differs is shown or counted, whatever stands around the line', async () => {
    const pad = n => '\u3042'.repeat(n), text = (...limits) => limits.map((limit, i) => `${pad(300)}${i + 1}:${limit}\u5186`).join('') + pad(300), root = project({ 'spec.md': `# Fees\n\n${text(5000, 8000)}\n`, 'data.csv': Array.from({ length: 30 }, (_, i) => `v${i}:${pad(200)}`).join(';') + '\n', 'same.md': `top\n${text(1)}\nb\n` }), t = await open(root), look = (id, ...more) => t.do('history', '--since', id, ...more), rowsOf = out => out.split('\n').filter(row => /^[+-]/.test(row))
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'spec.md', lines: 3, expect: '1:5000', fact: 'f' }, { id: 'E2', path: 'data.csv', lines: 1, expect: 'v0:', fact: 'f' }, { id: 'E3', path: 'same.md', lines: 1, expect: 'top', fact: 'f' }] })
    put(root, 'spec.md', `# Fees\n\n${text(6000, 9000)}\n`); let [gone, came, ...rest] = rowsOf(await look('E1')); assert.deepEqual(rest, []); for (const [row, sign, a, b] of [[gone, '-', 5000, 8000], [came, '+', 6000, 9000]]) assert.match(row, new RegExp(`^\\${sign} {5}3 …\\u3042{70,80}1:${a}\\u5186\\u3042{70,80}…\\u3042{70,80}2:${b}\\u5186\\u3042{70,80}…$`))
    const sha = commit(root, 'raise both'); assert.deepEqual(rowsOf(await t.do('history', '--commit', sha, '--path', 'spec.md')).slice(2).map(row => row.replace(/^([+-])/, '$1     3 ')), [gone, came])
    // One more line in front of it: the counterpart is the one that looks alike.
    put(root, 'spec.md', `# Fees\n\nnew: ${'\u3044'.repeat(500)}\n${text(5000, 9000)}\n`); [gone, , came, ...rest] = rowsOf(await look('E1')); assert.deepEqual(rest, []); assert.match(gone, /^- {5}3 …\u3042{70,80}2:8000/); assert.match(came, /^\+ {5}4 …\u3042{70,80}2:9000/)
    const [, head, count, tail] = /^\+ {5}3 new: (\u3044{190,200})…\[(\d+) more signs\]…(\u3044{200})$/.exec(rowsOf(await look('E1'))[1]); assert.equal(head.length + Number(count) + tail.length, 500)
    // The other line holds more words, and none of them is the same.
    put(root, 'spec.md', `# Fees\n\n${Array.from({ length: 150 }, (_, i) => 'n' + i).join(' ')}\n${text(5000, 9000)}\n`); assert.match(rowsOf(await look('E1'))[0], /^- {5}3 …\u3042{70,80}2:8000/)
    // So many parts that not all of them are shown
    put(root, 'data.csv', Array.from({ length: 30 }, (_, i) => `w${i}:${pad(200)}`).join(';') + '\n'); const csv = rowsOf(await look('E2')).at(-1); assert.match(csv, /… \(18 more parts of this line differ\)$/); assert.equal(csv.match(/w\d+:/g).length, 12)
    put(root, 'data.csv', Array.from({ length: 30 }, (_, i) => `${i < 12 ? 'w' : 'v'}${i}:${pad(200)}`).join(';') + '\n'); const twelve = rowsOf(await look('E2')).at(-1); assert.match(twelve, /w11:\u3042+…$/); assert.doesNotMatch(twelve, /more parts/)
    // The same long line beside a change, and lines that went away or came without a counterpart
    put(root, 'same.md', `c\n${text(1)}\nb\n`); assert.match(await look('E3'), /^ {6}2 \u3042{300}1:1\u5186\u3042{96}…\[204 more signs\]$/m); put(root, 'same.md', 'top\nb\n'); assert.match(rowsOf(await look('E3'))[0], /^- {5}2 \u3042{200}…\[204 more signs\]…\u3042{200}$/)
    put(root, 'same.md', `top\n${text(1).slice(0, 380)}\nb\n`); assert.match(rowsOf(await look('E3'))[1], /^\+ {5}2 \u3042{300}1:1\u5186\u3042{76}$/)
    // A line of half a million letters, and two of which nobody compares all words
    const huge = n => `${'x '.repeat(120000)}${n}${' y'.repeat(120000)}\n`; put(root, 'same.md', huge(1)); commit(root, 'huge'); const next = await open(root); await next.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'same.md', lines: 1, expect: 'x x', fact: 'f' }] }); put(root, 'same.md', huge(2)); assert.match(rowsOf(await next.do('history', '--since', 'E1')).at(-1), /^\+ {5}1 …(?: x|x ){20,}2 y[ y]+…$/)
    put(root, 'same.md', 'x' + 'z '.repeat(150000) + 'y\n'); assert.match(rowsOf(await next.do('history', '--since', 'E1')).at(-1), /^\+ {5}1 xz [z ]+…\[299\d{3} more signs\]…[z ]+y$/)
  })

  test('without an earlier version a long line stands beside the recorded one, with the parts that differ', async () => {
    const plain = realpathSync(mkdtempSync(join(tmpdir(), 'inv-plain-'))), pad = '\u3042'.repeat(500), text = n => `${pad}${n}\u5186${pad}\n`
    try {
      put(plain, 'spec.md', 'a\n' + text(5000)); const t = await open(plain); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'spec.md', lines: 2, expect: '5000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'a' }] })
      assert.match(await t.do('history', '--since', 'S1', '--path', 'spec.md'), /^spec\.md: this folder has no history\nrecorded in S1:\n {6}1 a\nthe file as it is now:\n@@ line 1\n {6}1 a\n/)
      assert.match(await t.do('history', '--since', 'E1'), /^ {6}2 \u3042{400}…\[605 more signs\]\nthe file as it is now:\n@@ line 1\n {6}1 a\n {6}2 \u3042{400}…\[605 more signs\]\n$/m)
      put(plain, 'spec.md', 'a\n' + text(6000)); assert.match(await t.do('history', '--since', 'E1'), /^recorded in E1:\n {6}2 …\u3042{80}5000\u5186\u3042{76}…\nthe file as it is now:\n@@ line 1\n {6}1 a\n {6}2 …\u3042{80}6000\u5186\u3042{76}…\n$/m)
    } finally { rmSync(plain, { recursive: true, force: true, maxRetries: 10 }) }
  })

  test('a quoted change is found without an earlier version as well, and a named encoding is kept', async () => {
    const root = project({ 'conf.js': 'const conf = {\n  limit: 4000,\n  rate: 1\n}\n' }), kana = n => Buffer.concat([Buffer.from('// '), Buffer.from([0xb1, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6]), Buffer.from(`\nfee(${n})\n`)])
    // The first line that came is blank, and a blank line stands in many places.
    put(root, 'conf.js', 'const conf = {\n\n  limit: 5000,\n  rate: 1\n}\n'); put(root, 'kana.js', kana(1)); const sha = commit(root, 'raise'), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf.js', expect: 'limit: 5000', fact: 'f' }, { id: 'E2', path: 'kana.js', lines: 1, encoding: 'shift_jis', expect: 'ｱｲｳ', fact: 'f' }] })
    put(root, 'kana.js', kana(2)); assert.match(await t.do('history', '--since', 'E2'), /^ {6}1 \/\/ ｱｲｳｴｵｶ\n- {5}2 fee\(1\)\n\+ {5}2 fee\(2\)$/m)
    put(root, 'conf.js', '\n' + '// new\n'.repeat(79) + 'const conf = {\n  limit: 5000,\n  rate: 2\n}\n'); git(root, 'commit', '-qa', '--amend', '-m', 'again'); git(root, 'reflog', 'expire', '--expire=now', '--all'); git(root, 'gc', '-q', '--prune=now')
    assert.match(await t.do('history', '--since', 'E1'), /is not here any more\nrecorded in E1:\n[^]*\n {8}\+ {2}limit: 5000,\n[^]*\nthe file as it is now:\n@@ line 67\n[^]*\n {5}82 {3}limit: 5000,\n/); put(root, 'conf.js', 'other()\n'); assert.match(await t.do('history', '--since', 'E1'), /\n {8} \}\nthe file as it is now:\n@@ line 1\n {6}1 other\(\)\n$/); put(root, 'conf.js', ''); assert.match(await t.do('history', '--since', 'E1'), /\n {8} \}\nthe file as it is now is empty\n$/)
  })

  // Only the settings told that the word in the program is a secret. The ledger still knows its place.
  test('what the ledger hid stays hidden in every command, also when the settings that gave it away are gone', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), run = async (how, { committed, edited, rotated }) => {
      const line = (n, more) => `use("${value(n)}", ${more})\nrun()\n`, root = project({ '.gitignore': '/.agent/.local/\n/.env\n', ...(committed && { 'new.js': line(1, 5) }) }); put(root, '.env', `API_KEY=${value(1)}\n`); put(root, 'new.js', line(1, 5))
      const t = await open(root), quote = { id: 'E1', path: 'new.js', lines: 1, expect: 'use(', fact: 'f' }; await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], ...(how[0] === 'E1' ? { evidence: [quote] } : { scans: [{ id: 'S1', q: 'Q1', find: 'use(' }] }) })
      if (rotated) put(root, '.env', `API_KEY=${value(2)}\n`); else rmSync(join(root, '.env')); put(root, 'new.js', line(1, edited ? 6 : 5)); put(root, 'other.js', line(1, 7))
      const since = await t.do('history', '--since', ...how), again = await t.do('recheck'); await t.add({ evidence: [{ ...quote, id: 'E9', path: 'other.js' }], scans: [{ id: 'S9', q: 'Q1', find: 'use("' }] }); const later = await t.do('show', '--q', 'Q1'), all = since + again + later + JSON.stringify(t.ledger())
      assert.ok(!all.includes(value(1)), JSON.stringify([how, committed, edited, rotated]) + all); assert.match(since, edited ? /\n.{6}1 use\("\*{4}", 6\)/ : /\n {6}1 use\("\*{4}", 5\)/); assert.match(later, /other\.js \(1\)\n.*use\("\*{4}", 7\)/)
    }
    for (const how of [['E1'], ['S1', '--path', 'new.js']]) await Promise.all([run(how, {}), run(how, { edited: true }), run(how, { edited: true, rotated: true }), run(how, { committed: true, edited: true })])
  })

  test('a line that was edited before anybody committed it keeps its value hidden', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), root = project({ '.gitignore': '/.agent/.local/\n/.env\n' }), rows = (a, b, c) => ['run()', a, b, c, 'run()', ''].join('\n'); put(root, '.env', [1, 2, 3].map(n => `KEY_${n}=${value(n)}\n`).join('')); put(root, 'new.txt', rows(`use("${value(1)}", 5)`, `name a5 = "${value(2)}"`, `- ${value(3)}`))
    const t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'new.txt', lines: '2-4', expect: 'use(', fact: 'f' }] }); rmSync(join(root, '.env'))
    // Other words in front of it, another number in its name, and a remark behind a line that holds nothing else
    put(root, 'new.txt', '# new\n' + rows(`let x = use("${value(1)}", 6)`, `name a6 = "${value(2)}"`, `- ${value(3)} // seen`)); put(root, 'other.txt', [1, 2, 3].map(value).join('\n') + '\n')
    const since = await t.do('history', '--since', 'E1'); await t.add({ scans: [{ id: 'S1', q: 'Q1', regex: '\\S', in: ['*.txt'] }] }); const later = await t.do('show', '--q', 'Q1'), all = since + later + await t.do('recheck'); for (const n of [1, 2, 3]) assert.ok(!all.includes(value(n)), n + all)
    assert.match(since, /\n {6}3 let x = use\("\*{4}", 6\)\n {6}4 name a6 = "\*{4}"\n {6}5 - \*{4} \/\/ seen\n/); assert.match(later, /^other\.txt \(3\)$/m)
  })

  test('in a folder without an earlier version, a value beside its name is hidden where it stands without it', async () => {
    const value = ['s3cr', 'etValue'].join(''), plain = realpathSync(mkdtempSync(join(tmpdir(), 'inv-plain-'))), text = n => `export const conf = {\n  password: "${value}",\n  driver: "sesame",\n  secret: "sesame",\n  retries: ${n}\n}\nopen("${value}", ${n})\n`
    try {
      put(plain, 'conf.js', text(3)); const t = await open(plain); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 5, expect: 'retries', fact: 'f' }] }); put(plain, 'conf.js', text(4))
      assert.match(await t.do('history', '--since', 'E1'), /\n {6}2 {3}password: "\*{4}",\n {6}3 {3}driver: "\*{4}",\n {6}4 {3}secret: "\*{4}",\n {6}5 {3}retries: 4\n {6}6 \}\n {6}7 open\("\*{4}", 4\)\nThe hidden values in it are the same as then\n$/)
      put(plain, 'conf.js', ''); assert.match(await t.do('history', '--since', 'E1'), /\n {6}5 {3}retries: 3\nthe file as it is now is empty\n$/)
    } finally { rmSync(plain, { recursive: true, force: true, maxRetries: 10 }) }
  })

  test('a long name between the same words as a hidden value is no secret', async () => {
    const value = ['s3cr', 'etValue'].join(''), text = (name, n) => `make("${name}", ${n})\nmake("NUMERICIDENTIFIER", ${n})\nmake("another-plain-name", 1)\n`, root = project({ '.gitignore': '/.agent/.local/\n/.env\n' }), t = await open(root)
    put(root, '.env', `API_KEY=${value}\n`); put(root, 'a.js', text(value, 1)); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], scans: [{ id: 'S1', q: 'Q1', find: 'make(' }] }); put(root, 'a.js', text(value, 2))
    assert.match(await t.do('history', '--since', 'S1', '--path', 'a.js'), /\n {6}1 make\("\*{4}", 2\)\n {6}2 make\("NUMERICIDENTIFIER", 2\)\n {6}3 make\("another-plain-name", 1\)\nIt holds hidden values, and nobody can tell here whether one of them changed\n$/)
    // Two of them on one line look like one long value.
    put(root, 'b.js', `make("${value}")\n`); await t.add({ evidence: [{ id: 'E1', path: 'b.js', lines: 1, expect: 'make', fact: 'f' }] }); put(root, 'b.js', `make("${value}")\nmake("notes12.txt") && make("list5.txt")\n`); assert.match(await t.do('history', '--since', 'E1'), /\n {6}1 make\("\*{4}"\)\n {6}2 make\("notes12\.txt"\) && make\("list5\.txt"\)\n/)
  })

  test('a variable that takes the place of a password is shown, and so is a line beside a list of hidden values', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), yml = to => `db:\n  environment:\n    MYSQL_PASSWORD: ${to}\n    TZ: Asia/Tokyo\n`, json = n => `{\n  "name": "shop",\n  "fee-rule": "free from ${n}000 yen",\n  "tokens": [\n    "${value(1)}",\n    "${value(2)}"\n  ]\n}\n`, list = n => `fees:\n  - okinawa ${n} yen\n  - from 2026-10-01\npasswords:\n  - ${value(1)}\n`
    const root = project({ 'compose.yml': yml(value(1)), 'conf.json': json(5), 'list.yml': list(1200) }), t = await open(root), came = async id => (await t.do('history', '--since', id)).split('\n').filter(row => /^[+-]/.test(row)).map(row => row[0] + row.slice(8).trimStart())
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'compose.yml', lines: 4, expect: 'Asia', fact: 'f' }, { id: 'E2', path: 'conf.json', lines: '4-5', expect: 'tokens', fact: 'f' }, { id: 'E3', path: 'list.yml', lines: '4-5', expect: 'passwords', fact: 'f' }, { id: 'E4', path: 'compose.yml', lines: 3, expect: 'MYSQL', fact: 'f' }] })
    for (const to of ['${MYSQL_PASSWORD}', '${DB_PASSWORD:}', '${{ secrets.DB_PASSWORD }}', 'null', '""', 'changeme']) { put(root, 'compose.yml', yml(to)); for (const id of ['E1', 'E4']) assert.deepEqual(await came(id), ['-MYSQL_PASSWORD: ****', '+MYSQL_PASSWORD: ' + to]) }
    put(root, 'compose.yml', yml(value(3))); assert.deepEqual(await came('E1'), ['-MYSQL_PASSWORD: ****', '+MYSQL_PASSWORD: **** (a hidden value in it is new or changed)'])
    put(root, 'conf.json', json(8)); assert.deepEqual(await came('E2'), ['-"fee-rule": "free from 5000 yen",', '+"fee-rule": "free from 8000 yen",']); put(root, 'list.yml', list(1500)); assert.deepEqual(await came('E3'), ['-- okinawa 1200 yen', '+- okinawa 1500 yen'])
  })

  test('a long quotation is shown to its end, and when it fits many places, that is said', async () => {
    const rows = Array.from({ length: 120 }, (_, i) => `step(${i + 1})`), block = i => [`function f${i}() {`, `  a(${i})`, '  return member ? 0 : 550', `  b(${i})`, '}', '', '', ''], all = Array.from({ length: 20 }, (_, i) => block(i)).flat(), root = project(), t = await open(root)
    put(root, 'long.js', rows.join('\n') + '\n'); put(root, 'many.js', all.join('\n') + '\n'); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'long.js', lines: '41-80', expect: 'step(41)', fact: 'f' }, { id: 'E2', path: 'many.js', lines: 123, expect: 'member', fact: 'f' }] })
    put(root, 'long.js', rows.with(69, 'stop(70)').join('\n') + '\n'); const long = await t.do('history', '--since', 'E1'); assert.match(long, /\nthe file as it is now:\n@@ line 26\n {5}26 step\(26\)\n[^]*\n {5}70 stop\(70\)\n[^]*\n {5}95 step\(95\)\n$/); assert.match(await t.do('history', '--since', 'E1', '--limit', '20'), /\n\.\.\. \d+ more\. Raise --limit\n$/)
    const now = all.toSpliced(120, 4, 'function other() {', '  other(1)', '  return member ? 0 : 550', '  other(2)'); put(root, 'many.js', ['// 1', '// 2', '// 3', '// 4', '// 5', ...now].join('\n') + '\n'); assert.match(await t.do('recheck'), /^E2 ambiguous: many\.js:123$/m)
    assert.match(await t.do('history', '--since', 'E2'), /\nE2 fits 20 places now, and nobody can tell which one was quoted: line 104, 112, 120, 128, 136 and others\. The closest one is shown\nthe file as it is now:\n@@ line 105\n[^]*\n {4}120 {3}return member \? 0 : 550\n/)
    // Of two equal lines one is gone, and the other one has new neighbours.
    put(root, 'two.js', 'function a() {\n  return 550\n}\nfunction b() {\n  return 550\n}\n'); await t.add({ evidence: [{ id: 'E3', path: 'two.js', lines: 5, expect: 'return', fact: 'f' }] }); put(root, 'two.js', 'x()\ny()\n  return 550\nz()\n'); assert.match(await t.do('history', '--since', 'E3'), /\nOnly line 3 still fits, and nobody can tell whether it is the one that E3 quoted\nthe file as it is now:\n@@ line 1\n/)
  })

  test('a long line in which nearly everything is another one is shown in part, and a large commit is cut off', async () => {
    const prices = n => JSON.stringify({ items: Array.from({ length: 2500 }, (_, i) => ({ id: 1000 + i, price: i * n })) }) + '\n', root = project({ 'prices.json': prices(7), 'table.csv': Array.from({ length: 900 }, (_, i) => `${i};${'a '.repeat(250)}`).join('\n') + '\n' }), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'prices.json', lines: 1, expect: 'items', fact: 'f' }] }); put(root, 'prices.json', prices(11))
    const changed = async () => (await t.do('history', '--since', 'E1')).split('\n').filter(row => /^[+-]/.test(row)), least = [2, 2]; for (const row of await changed()) { least[0]--; assert.match(row, /…\[\d{5} more signs\]….+… \(\d{3,4} more parts of this line differ\)$/); assert.ok(row.length < 1500, String(row.length)) }
    // Ten long stretches, each of them full of changes: a few are enough here as well.
    const dense = n => 'items ' + Array.from({ length: 10 }, (_, g) => Array.from({ length: 10 }, (_, i) => `${'name '.repeat(10)}${g}${i}:${n}`).join(' ') + ' ' + 'x'.repeat(300)).join(' ') + '\n'; put(root, 'prices.json', dense(1)); commit(root, 'dense'); await t.add({ evidence: [{ id: 'E1', path: 'prices.json', lines: 1, expect: 'items', fact: 'f' }] }); put(root, 'prices.json', dense(2))
    for (const row of await changed()) { least[1]--; assert.match(row, /… \(6 more parts of this line differ\)$/); assert.ok(row.length < 3200, String(row.length)) } assert.deepEqual(least, [0, 0])
    put(root, 'table.csv', Array.from({ length: 900 }, (_, i) => `${i};${'b '.repeat(250)}`).join('\n') + '\n'); const sha = commit(root, 'again'), out = await t.do('history', '--commit', sha, '--path', 'table.csv'); assert.equal(out.split('\n').at(-2), '... 1605 more'); assert.equal(out.split('\n').length, 203)
  })

  test('a search that found half-width kana, a commit that only took lines away and a folder that lost its history are shown as well', async context => {
    const kana = n => Buffer.concat([Buffer.from('* '), Buffer.from([0xb1, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6]), Buffer.from(`\nFEE ${n}\n`)]), steps = Array.from({ length: 80 }, (_, i) => `step(${i + 1})`), root = project({ 'a.cbl': kana(1), 'a.js': steps.join('\n') + '\n' })
    git(root, 'tag', 'v1'); put(root, 'a.js', steps.toSpliced(39, 2).join('\n') + '\n'); const sha = commit(root, 'shorter'), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'a.js', expect: 'step(40)', fact: 'f' }, { id: 'E2', path: 'docs/spec.md', at: 'v1', lines: 1, expect: '5000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'ｱｲｳ' }] })
    put(root, 'a.cbl', kana(2)); assert.match(await t.do('history', '--since', 'S1', '--path', 'a.cbl'), /\n {6}1 \* ｱｲｳｴｵｶ\n- {5}2 FEE 1\n\+ {5}2 FEE 2\n$/)
    // The folder was handed on without its history, outside of any repository.
    const bare = realpathSync(mkdtempSync(join(tmpdir(), 'inv-plain-'))); context.after(() => rmSync(bare, { recursive: true, force: true, maxRetries: 10 })); cpSync(root, bare, { recursive: true, filter: from => !/[\\/]\.git$/.test(from) })
    const look = (...args) => ok(bare, ...args, '--task', t.task); assert.match(await look('history', '--since', 'E1'), /\n {8}-step\(40\)\n[^]*\nthe file as it is now:\n@@ line 23\n {5}23 step\(23\)\n[^]*\n {5}39 step\(39\)\n {5}40 step\(42\)\n/)
    assert.match(await look('recheck'), /^E1 as taken: a\.js \(this folder has no history any more\)\nE2 as taken: docs\/spec\.md:1 \(pinned to \w{8}, and this folder has no history any more\)$/m); assert.match(await look('history', '--since', 'E2'), /^docs\/spec\.md: this folder has no history\nrecorded in E2:\n {6}1 free from 5000\nthe file as it is now:\n@@ line 1\n {6}1 free from 5000\n$/)
  })

  test('of many equal lines the ones closest to the quoted change are shown', async () => {
    const block = (name, n) => `function ${name}(x) {\n  if (x > ${n}) {\n    return 0\n  }\n  return x + ${n}\n}\n`, text = Array.from({ length: 30 }, (_, i) => block('f' + i, i)).join('\n'), api = project({ 'a.js': text }); put(api, 'a.js', text + '\n' + block('fee', 5000)); const sha = commit(api, 'the fee'); put(api, 'a.js', '// not committed\n' + text + '\n' + block('fee', 5000))
    const t = await open(project()); await t.add({ title: 't', request: 'r', repos: [{ name: 'api', root: api }], questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', kind: 'commit', repo: 'api', commit: sha, path: 'a.js', expect: '5000', fact: 'f' }] })
    const shown = (await t.do('history', '--since', 'E1')).split('the file as it is now:\n')[1]; assert.match(shown, /^@@ line 19\d\n/); assert.match(shown, /^ +\d+ function fee\(x\) \{$/m)
  })

  test('a hidden value that went elsewhere, changed places or was written without its name is told and stays hidden', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), conf = (first, second, tail = '') => `export const conf = {\n  primaryPassword: "${first}",\n  secondaryPassword: "${second}",\n  a: 1,\n  b: 1,\n  c: 1,\n  d: 1,\n${tail}}\n`, note = ' (a hidden value in it is new or changed)', root = project({ 'conf.js': conf(value(1), value(2)), 'dev.yml': `dev:\n  password: ${value(1)}\nprod:\n  password: ${value(2)}\n` }), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 1, expect: 'conf', fact: 'f' }, { id: 'E2', path: 'dev.yml', lines: 1, expect: 'dev', fact: 'f' }] })
    const came = async (id, path, text) => { put(root, path, text); const out = await t.do('history', '--since', id); for (const n of [1, 2, 3]) assert.ok(!out.includes(value(n)), out); assert.ok(!out.includes('sesame'), out); return out.split('\n').filter(row => row.startsWith('+')).map(row => row.slice(8)) }
    assert.deepEqual(await came('E1', 'conf.js', conf(value(2), value(1))), ['  primaryPassword: "****",' + note, '  secondaryPassword: "****",' + note]); assert.deepEqual(await came('E2', 'dev.yml', `dev:\n  password: ${value(2)}\nprod:\n  password: ${value(1)}\n`), ['prod:', '  password: ****' + note])
    const moved = n => conf(value(1), value(2)).replace(`  primaryPassword: "${value(1)}",\n`, '').replace('  d: 1,\n', `  d: 1,\n  primaryPassword: "${value(n)}",\n`); assert.deepEqual(await came('E1', 'conf.js', moved(1)), ['  primaryPassword: "****",']); assert.deepEqual(await came('E1', 'conf.js', moved(3)), ['  primaryPassword: "****",' + note])
    // One entry more: the order says nothing any more, and an old value under a new name is no new one.
    assert.deepEqual(await came('E2', 'dev.yml', `dev:\n  password: ${value(1)}\ntest:\n  password: ${value(3)}\nprod:\n  password: ${value(2)}\n`), ['test:', '  password: ****' + note]); assert.deepEqual(await came('E1', 'conf.js', conf(value(1), value(2), `  thirdPassword: "${value(2)}",\n`)), ['  thirdPassword: "****",']); assert.deepEqual(await came('E1', 'conf.js', conf(value(1), value(2), `  thirdPassword: "${value(3)}",\n`)), ['  thirdPassword: "****",' + note])
    // The other way round: only the version of today gives the value a name.
    put(root, 'conf.js', conf(value(1), value(2), `  open: connect("${value(3)}"),\n`)); commit(root, 'open'); const next = await open(root); await next.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 1, expect: 'conf', fact: 'f' }] }); put(root, 'conf.js', conf(value(1), value(2), `  token: "${value(3)}",\n`)); assert.match(await next.do('history', '--since', 'E1'), /^- {5}8 {3}open: connect\("\*{4}"\),\n\+ {5}8 {3}token: "\*{4}",$/m); put(root, 'conf.js', conf(value(1), value(2)))
    // One entry less, and another indentation: the value is still the one from before.
    assert.deepEqual(await came('E2', 'dev.yml', `prod:\n    password: ${value(2)}\n`), ['    password: ****'])
    // Without quotation marks as well
    assert.deepEqual(await came('E2', 'dev.yml', `dev:\n  password: ${value(1)}\n  link: x/${value(1)}\nprod:\n  password: ${value(2)}\n`), ['  link: x/****'])
    // Without its name nothing tells that this is the value from before, but the earlier version does. A plain word is hidden between quotation marks only.
    assert.deepEqual(await came('E1', 'conf.js', conf(value(1), value(2), `  open: connect("${value(1)}"),\n`)), ['  open: connect("****"),']); put(root, 'conf.js', conf('sesame', value(2))); commit(root, 'plain'); const later = await open(root); await later.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 1, expect: 'conf', fact: 'f' }] })
    put(root, 'conf.js', conf('sesame', value(2)).replace('primaryPassword: "sesame"', 'open: connect("sesame")').replace('a: 1', 'sesames: 1')); const out = await later.do('history', '--since', 'E1'); assert.match(out, /^\+ {5}2 {3}open: connect\("\*{4}"\),$/m); assert.match(out, /^\+ {5}4 {3}sesames: 1,$/m)
  })

  test('a value that was known from the settings stays hidden when only a part of its line was kept, or when it was not committed yet', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), long = n => `start("${'x '.repeat(200)}"); use("${value(n)}", 5); end("${'y '.repeat(200)}")\n`, wide = n => `${'a '.repeat(2500)}use("${value(n)}", 5)${' b'.repeat(2500)}\n`, root = project({ 'long.js': long(1), 'wide.js': wide(1), 'new.js': `use("${value(1)}", 3)\nrun()\n` }); put(root, '.env', `API_KEY=${value(1)}\n`); put(root, 'new.js', `use("${value(1)}", 5)\nrun()\n`); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'wide.js', lines: 1, expect: 'use(', fact: 'f' }, { id: 'E2', path: 'new.js', lines: 1, expect: 'use(', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'use(' }] }); assert.ok(t.ledger().evidence[0].cut)
    // Only the value is hidden, and nothing of what stands around it.
    put(root, '.env', `API_KEY=${value(2)}\n`); for (const [path, text, ...args] of [['long.js', long(2), 'S1', '--path', 'long.js'], ['wide.js', wide(2), 'E1']]) { put(root, path, text.replace('", 5)', '", 6)')); assert.match(await t.do('history', '--since', ...args), /^- {5}1 .*[xa] [^*]*use\("\*{4}", 5\)[^*]*[yb] .*\n\+ {5}1 .*[xa] [^*]*use\("\*{4}", 6\)[^*]*[yb] .* \(a hidden value in it is new or changed\)$/m) }
    put(root, 'long.js', long(2)); put(root, 'wide.js', wide(2)); put(root, 'new.js', `use("${value(2)}", 5)\nrun()\n`)
    // Once the settings and the line hold it no more, only the recorded line tells that it was one.
    rmSync(join(root, '.env')); put(root, 'long.js', long(1).replace(`"${value(1)}"`, 'key')); { const out = await t.do('history', '--since', 'S1', '--path', 'long.js'); assert.ok(!out.includes(value(1)), out); assert.match(out, /^- {5}1 .*use\("\*{4}", 5\).*\n\+ {5}1 .*use\(key, 5\)/m) } put(root, '.env', `API_KEY=${value(2)}\n`); put(root, 'long.js', long(2))
    for (const args of [['S1', '--path', 'long.js'], ['S1', '--path', 'wide.js'], ['E1'], ['E2'], ['S1', '--path', 'new.js']]) { const out = await t.do('history', '--since', ...args); assert.ok(!out.includes(value(1)) && !out.includes(value(2)), out); assert.match(out, /^\+ {5}1 .* \(a hidden value in it is new or changed\)$/m) }
  })

  test('what one side of a change hides, the other side hides between the same words, and nothing else', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = (n, list) => `top: 1\nconn: ${n ? value(n) : ''}\nlabel: "${n === 2 ? value(2) : ''}"\nlist:\n  - "${list}"\n`, root = project({ 'new.yml': text(1, 'free') }), t = await open(root); put(root, '.env', `API_KEY=${value(2)}\n`)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'new.yml', lines: 1, expect: 'top: 1', fact: 'f' }] })
    // The settings know the new value only. The old one ends its line, an empty one stays empty, and a bare quotation mark is no word that both sides share.
    put(root, 'new.yml', text(2, value(2))); const out = await t.do('history', '--since', 'E1'); assert.ok(!out.includes(value(1)) && !out.includes(value(2)), out)
    assert.match(out, /\n- {5}2 conn: \*{4}\n- {5}3 label: ""\n\+ {5}2 conn: \*{4}.*\n\+ {5}3 label: "\*{4}".*\n {6}4 list:\n- {5}5 {3}- "free"\n\+ {5}5 {3}- "\*{4}"/)
  })

  test('a file that is written in another encoding by now is read in that one', async () => {
    const text = n => `// 送料の計算\nfee(${n})\nend(1)\n`, sjis = n => Buffer.concat([Buffer.from('2f2f20919797bf82cc8c768e5a0a', 'hex'), Buffer.from(`fee(${n})\nend(1)\n`)]), wide = n => Buffer.from('\ufeff' + text(n), 'utf16le'), root = project({ 'a.js': text(1), 'b.js': sjis(1) }), t = await open(root), quote = (id, path) => ({ id, path, lines: 1, expect: '送料', fact: 'f' })
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [quote('E1', 'a.js'), quote('E2', 'b.js')], scans: [{ id: 'S1', q: 'Q1', find: '送料' }] })
    for (const [id, path, now] of [['E1', 'a.js', sjis(2)], ['E1', 'a.js', wide(2)], ['E2', 'b.js', Buffer.from(text(2))], ['E2', 'b.js', wide(2)], ['S1', 'a.js', sjis(2)]]) { put(root, path, now); assert.match(await t.do('history', '--since', id, ...(id === 'S1' ? ['--path', path] : [])), /\n@@ line 1\n {6}1 \/\/ 送料の計算\n- {5}2 fee\(1\)\n\+ {5}2 fee\(2\)\n {6}3 end\(1\)\n$/, id + ' ' + path) }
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
    const t = await open(root), look = (...args) => t.do('history', '--since', ...args), refuse = (pattern, ...args) => t.refuse(pattern, 'history', '--since', ...args), note = 'Whatever was not committed when'
    await t.add({ title: 't', request: 'r', repos: [{ name: 'api', root: side }], questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'a.js', expect: 'fee(2)', fact: 'f' }, { id: 'E2', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }, { id: 'E3', repo: 'api', path: 'new.js', lines: 1, expect: 'api', fact: 'f' }, { id: 'E4', kind: 'commit', commit: sha, fact: 'f' }, { id: 'E5', path: 'b.js', lines: 3, expect: 'fee(4)', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'fee(2' }] })
    // Between the quoted commit and the day it was quoted, the file changed once more. That is no news.
    assert.equal(await look('E1'), `a.js, ${short(seen)} -> the file as it is now\nnothing in it is different\n`); assert.ok(!(await look('S1', '--path', 'a.js')).includes(note)); assert.ok((await look('S1', '--path', 'docs/spec.md')).includes(note))
    // Another search saw the file later. The first one still speaks of its own version.
    put(root, 'a.js', many('fee(2)', 'x', 'x', 'x', 'x', 'x', 'end(3)')); await t.add({ scans: [{ id: 'S2', q: 'Q1', find: 'end(3' }] }); assert.ok(!(await look('S1', '--path', 'a.js')).includes(note)); assert.ok((await look('S2', '--path', 'a.js')).includes(note))
    // The line stands below the end of the version in the commit, also one with a hidden value.
    put(root, 'lib/b.js', 'x\n'); commit(root, 'lib'); put(root, 'lib/b.js', `x\ny\nz\nconst apiKey = "${['s3cr', 'etValue'].join('')}"\n`); const later = await open(root); await later.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'lib/b.js', lines: 4, expect: 'const apiKey', fact: 'f' }] })
    assert.match(await later.do('history', '--since', 'E1'), /^Whatever was not committed when E1 was recorded is shown here as well\nrecorded in E1:\n {6}4 const apiKey = "\*{4}"\n@@ line 1\n[^]*\n\+ {5}4 const apiKey = "\*{4}" \(a hidden value in it is new or changed\)\n$/m); put(root, 'lib/b.js', 'x\n')
    assert.match(await look('E5'), /^b\.js, \w{10} -> the file as it is now\nWhatever was not committed when E5 was recorded is shown here as well\nrecorded in E5:\n {6}3 fee\(4\)\n@@ line 1\n {6}1 other\(1\)\n\+ {5}2 fee\(3\)\n\+ {5}3 fee\(4\)\n$/)
    assert.match(await look('E3'), /^new\.js: it had changes that were not committed when E3 was recorded, and no commit from that time is known\nrecorded in E3:\n {6}1 api\(2\)\nthe file as it is now:\n@@ line 1\n {6}1 api\(2\)\n$/); await refuse(/E4 does not quote a file of a repository/, 'E4')
    put(root, 'lib/a.js', many('fee(2)', 'x', 'x', 'x', 'x', 'x', 'end(4)')); rmSync(join(root, 'a.js')); assert.match(await look('E2'), new RegExp(`^a\\.js, ${short(seen)} -> lib/a\\.js\n@@ line 5\n`))
  })

  test('a branch is compared with what it is now, and a copy that lost the old version says how to get it back', async () => {
    const root = project({ 'a.js': 'fee(1)\n' }), old = git(root, 'rev-parse', 'HEAD').trim(); git(root, 'branch', 'side'); git(root, 'tag', 'v1')
    const t = await open(root), look = (...args) => t.do('history', '--since', ...args); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', at: 'side', lines: 1, expect: 'fee', fact: 'f' }, { id: 'E2', path: 'a.js', at: 'v1', lines: 1, expect: 'fee', fact: 'f' }] })
    put(root, 'a.js', 'fee(2)\n'); const now = commit(root, 'two'); put(root, 'a.js', 'fee(3)\n')
    assert.match(await look('E1'), /-> the file as it is now\n@@ line 1\n- {5}1 fee\(1\)\n\+ {5}1 fee\(3\)\n$/)
    git(root, 'branch', '-f', 'side', now); assert.match(await look('E1'), new RegExp(`^a\\.js, ${short(old)} -> ${short(now)}\n@@ line 1\n- {5}1 fee\\(1\\)\n\\+ {5}1 fee\\(2\\)\n$`)); assert.match(await look('E2'), /\+ {5}1 fee\(3\)\n$/)
    git(root, 'checkout', '-qf', 'side'); git(root, 'rm', '-q', 'a.js'); commit(root, 'gone'); assert.match(await look('E1'), /^a\.js: \w{10} has no a\.js any more\nrecorded in E1:\n {6}1 fee\(1\)\n$/)
    // A copy without the history holds one version only. Once it is taken again, the quoted one is gone.
    const from = project({ 'a.js': 'fee(1)\n' }), home = project(), short1 = await open(home, '--from', from, '--history', 'none'); await short1.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }] })
    assert.match(await short1.do('history', '--since', 'E1'), /^a\.js, \w{10} -> the copy as it is now\nnothing in it is different\n$/); put(from, 'a.js', 'fee(2)\n'); commit(from, 'two'); await short1.do('copy')
    assert.match(await short1.do('history', '--since', 'E1'), /^a\.js: the version that E1 saw \(\w{10}\) is not here any more\. Take the copy again with --history all to compare with it\nrecorded in E1:\n {6}1 fee\(1\)\nthe copy as it is now:\n@@ line 1\n {6}1 fee\(2\)\n$/); await short1.do('copy', '--history', 'all'); assert.match(await short1.do('history', '--since', 'E1'), /-> the copy as it is now\n@@ line 1\n- {5}1 fee\(1\)\n\+ {5}1 fee\(2\)\n$/)
  })

  test('a repository that holds only a part of its history says how to get the rest', async context => {
    const origin = project({ 'a.js': 'fee(1)\n' }), t = await open(origin); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }] }); put(origin, 'a.js', 'fee(2)\n'); commit(origin, 'two')
    const base = sandbox('inv-shallow-'), part = join(base, 'part'); context.after(() => rmSync(base, { recursive: true, force: true, maxRetries: 10 })); git(origin, 'clone', '-q', '--depth', '1', pathToFileURL(origin).href, part); cpSync(join(origin, '.agent'), join(part, '.agent'), { recursive: true })
    const look = () => ok(part, 'history', '--task', t.task, '--since', 'E1'); assert.match(await look(), /^a\.js: the version that E1 saw \(\w{10}\) is not here\. This repository holds only a part of its history\. The rest comes with "git fetch --unshallow", which only the user may run\nrecorded in E1:\n {6}1 fee\(1\)\nthe file as it is now:\n@@ line 1\n {6}1 fee\(2\)\n$/)
    // The copy that a cloud session works in is thrown away. Nobody has to be asked there.
    assert.match((await runWith({ CLAUDE_CODE_REMOTE: 'true' }, part, 'history', '--task', t.task, '--since', 'E1')).out, /only a part of its history\. "git fetch --unshallow" brings the rest\nrecorded in E1:/)
    git(part, 'fetch', '-q', '--unshallow'); assert.match(await look(), /\n- {5}1 fee\(1\)\n\+ {5}1 fee\(2\)\n$/)
  })

  test('a folder without Git, or without a commit, has no earlier version', async context => {
    const plain = realpathSync(mkdtempSync(join(tmpdir(), 'inv-plain-'))), fresh = sandbox('inv-'); context.after(() => rmSync(plain, { recursive: true, force: true, maxRetries: 10 })); git(fresh, 'init', '-q', '-b', 'main')
    for (const root of [plain, fresh]) { put(root, 'a.js', 'fee(1)\n'); const t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }] }); assert.match(await t.do('history', '--since', 'E1'), /^a\.js: this folder has no history\nrecorded in E1:\n {6}1 fee\(1\)\nthe file as it is now:\n@@ line 1\n {6}1 fee\(1\)\n$/) }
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
