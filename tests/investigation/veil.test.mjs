// What the ledger hid once stays hidden, and nothing else does. The values are made up here.
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { cutOut, recallPart, secretsIn } from '../../plugins/investigation/references/scripts/ledger/mask.mjs'
import { acrossChanges, between, contextsOf, linesOfChange, marksOf, recalled, stayHidden, valuesOf } from '../../plugins/investigation/references/scripts/ledger/veil.mjs'
import { sandbox } from '../wave0/sandbox.mjs'
import { commit, git, open, project, put } from './helper.mjs'

const v = n => ['s3cr', 'etValue', n].join(''), pass = ['correcthorse', 'batterystaple'].join('')
const Q = [{ id: 'Q1', type: 'explain', text: 'q' }], notes = more => ({ title: 't', request: 'r', questions: Q, ...more }), env = '.' + 'env', ignore = { '.gitignore': `/.agent/.local/\n/${env}\n` }
const all = t => { const ledger = t.ledger(); return JSON.stringify(ledger) + (ledger.hits ? readFileSync(join(t.dir, ledger.hits), 'utf8') : '') }

test('a quoted change is read line by line, with the numbers of both versions, also when the quotation begins in the middle of it', () => {
  const head = 'diff --git a/a.sql b/a.sql\nindex 1234567..89abcde 100644\n--- a/a.sql\n+++ b/a.sql\n', first = '@@ -3,3 +3,3 @@ select\n one\n--- two\n+++ 2\n three\n\\ No newline at end of file'
  assert.deepEqual(linesOfChange(head + first), [{ sign: ' ', text: 'one', old: 3, now: 3 }, { sign: '-', text: '-- two', old: 4 }, { sign: '+', text: '++ 2', now: 4 }, { sign: ' ', text: 'three', old: 5, now: 5 }])
  // Below "@@" a line of the file may look like the names above it.
  assert.deepEqual(linesOfChange('--- a/x\n+++ b/x\n@@ -1 +1 @@\n--- a/y\n+++ b/y').map(({ text }) => text), ['-- a/y', '++ b/y'])
  // The lines before the next "@@" belong to the quotation, and nobody knows their numbers.
  assert.deepEqual(linesOfChange('+more(1)\n end\n@@ -40 +52,2 @@\n+here'), [{ sign: '+', text: 'more(1)' }, { sign: ' ', text: 'end' }, { sign: '+', text: 'here', now: 52 }])
  assert.deepEqual(linesOfChange('new file mode 100644\nindex 0000000..1234567\n--- /dev/null\n+++ b/a\n@@ -0,0 +1 @@\n+a'), [{ sign: '+', text: 'a', now: 1 }])
})

test('a part of a long line never ends inside a mark, and the sign beside the mark is kept', () => {
  const text = 'a'.repeat(20) + '("****", 5)' + 'b'.repeat(20)
  for (const one of [text, '****' + 'b'.repeat(20), 'b'.repeat(20) + '****']) for (let at = 0; at <= one.length; at++) for (const cut of [cutOut(one, 0, at), cutOut(one, at, one.length)]) { const stars = cut.match(/\*+/)?.[0]; assert.ok(!stars || (stars === '****' && !/^…\*/.test(cut) && (!/\*…$/.test(cut) || one.endsWith('****'))), `${at} ${cut}`) }
  assert.deepEqual([cutOut('****bcdef', 1, 6), cutOut('****bcdef', 4, 6), cutOut('****bcdef', 5, 7), cutOut('abc****', 0, 4)], ['****bc…', '…bc…', '…cd…', 'abc****…'])
  assert.equal(cutOut(text, 5, 24), '…' + text.slice(5, 27) + '…'); assert.equal(cutOut('abcdef', 0, 3), 'abc…'); assert.equal(cutOut('abcdef', 2, 4), '…cd…')
  // The ledgers of earlier versions still hold such halves.
  const line = `x use("${v(1)}", 5) y`; assert.deepEqual(['…use("****", 5) y', 'x use("**…', '…**", 5) y', 'x use("****…', 'x use("****", 5)…'].map(part => recallPart(part)(line)), [true, true, true, true, true]); assert.equal(recallPart('…use("****", 6) y')(line), false)
})

test('a recorded line is found again by its words, and a line with hardly a word only where the value looks like one', () => {
  const rows = [`  use("${v(1)}", 5)`, 'use("${KEY}", 5)', 'use("sesame", 5)', `- ${v(2)}`, '- free from 5000 yen', `"${v(3)}",`, '"fee": "free from 5000 yen",', 'use("a1b2c3d", 1) || use("x", 5)'], found = (lines, isWanted = () => true) => recalled(rows, lines, isWanted).map(([line, i, from, to]) => [line, i, rows[i].slice(from, to)])
  assert.deepEqual(found(['use("****", 5)']), [['use("****", 5)', 0, v(1)], ['use("****", 5)', 2, 'sesame']]); assert.deepEqual(found(['use("****", 5)'], (value, line, at) => at === 3), [['use("****", 5)', 2, 'sesame']])
  assert.deepEqual(found(['- ****', '"****",', '- ****']), [['- ****', 3, v(2)], ['"****",', 5, v(3)]]); assert.deepEqual(found(['****']).map(([, i]) => i), [])
  assert.deepEqual(recalled(['user1,', 'user1,x', 'user', '', 'user1,sesame'], ['user1,****', 'user1,****,x'], () => true).map(([line, i, from, to]) => [line, i, from, to]), [['user1,****', 1, 6, 7], ['user1,****', 4, 6, 12]]); assert.deepEqual(recalled([`${v(1)} ${v(2)}`, `${v(1)}(1)`, 'sesame', v(3)], ['****'], () => true).map(([, i]) => i), [3])
  assert.deepEqual([['ab ****', ['ab sesame']], ['abc ****', ['abc sesame']]].map(([line, text]) => recalled(text, [line], () => true).length), [0, 1])
  // What was cut off is no hidden value.
  assert.deepEqual(found(['…se("****", 5)', 'use("****"…']).map(([line, i, value]) => [line, i, value]).filter(([, i]) => i === 0), [['…se("****", 5)', 0, v(1)], ['use("****"…', 0, v(1)]])
})

test('between the same words stands a value again, to its quotation mark, to the end of the word or to the end of the line', () => {
  const of = (line, row) => between(contextsOf([line].flat()))(row).map(([from, to]) => row.slice(from, to))
  for (const [line, row, ...values] of [['use("****", 5)', `let a = use("${v(1)}", 6)`, v(1)], ['use("****", 5)', `use("${v(1)}", 5) + use("${v(2)}", 7)`, v(1), v(2)], ['key ****', `my key ${v(1)}`, v(1)], ['key ****', `key ${v(1)} # ours`, `${v(1)} # ours`], ['use("****…', `use("${v(1)}", 6)`, v(1)], ['…se(****)', `use(${v(1)}, 6)`, `${v(1)}, 6`], ['make(****)', `make(${v(1)}; go`, v(1)], ['key: ****', `key: "${v(1)}" // x`, `"${v(1)}" // x`], ['key: ****', `key: "${v(1)}"`, v(1)], ['key: ****,', `key: '${v(1)}'`, v(1)],
    ['key a5 = "****"', `key a6 = "${v(1)}"`, v(1)], [['fn(****, 5)', 'send("****")'], `fn(${v(1)}, send("${v(2)}"))`, v(1), v(2)], ['use("****", 5)', `use("${pass}", 5)`, pass], ['"****",', `"${v(1)}",`], ['a ****', `a ${v(1)}`], ['use("****", 5)', 'use("${KEY_1}", 5)'], ['use("****", 5)', 'use("sesame", 5)'], ['use("****", 5)', `other("${v(1)}", 5)`]]) assert.deepEqual(of(line, row), values, `${line} | ${row}`)
  assert.deepEqual(between(contextsOf(['nothing here']))(`nothing ${v(1)}`), [])
})

// The ledger, the versions of its files and the files of today, all of them in memory.
function known({ evidence = [], hits = [], scans = [], places = {}, versions = {}, today = {}, newer = [] }) {
  const state = { ledger: { evidence, scans }, hits, places: new Map(Object.entries(places)) }, asked = [], split = text => [text].flat().map(one => one.split('\n'))
  const read = (repo, { commit, path }) => { asked.push(commit ?? 'today'); const text = commit ? versions[commit]?.[path] : today[path]; return text === undefined ? [] : split(text) }
  return { values: [...valuesOf([...marksOf(state).values()], read, (repo, paths, commits) => { asked.push(['newer', paths, commits]); return newer.flatMap(split) })].sort(), asked }
}
const quote = (lines, excerpt, more = {}) => ({ id: 'E1', kind: 'file', path: 'a.yml', lines, excerpt, commit: 'c1', ...more }), hit = (line, text, more = {}) => ({ q: 'Q1', path: 'a.yml', line, text, by: ['S1'], ...more })

test('the recorded lines are gathered by repository and file, and only those of files in a repository', () => {
  const item = more => ({ id: 'E1', kind: 'file', path: 'a.yml', lines: [1, 1], excerpt: 'key: ****', commit: null, ...more }), files = marksOf({ ledger: { evidence: [item(), item({ id: 'E2', lines: [7, 7], excerpt: 'token: ****' }), item({ id: 'E3', repo: 'api' }), item({ id: 'E4', path: 'b.yml', excerpt: 'open' }), item({ id: 'E5', kind: 'log', path: 'inputs/a.log' }), { id: 'E6', kind: 'web', url: 'https://x.example', quote: '****' }, { id: 'E7', kind: 'commit', commit: 'c1' }], scans: [{ id: 'S1', commit: 'c2' }, { id: 'S2' }] },
    hits: [{ path: 'a.yml', line: 9, text: '  "****"', by: ['S1', 'S2'], committed: true }, { path: 'a.yml', line: 10, text: 'open', by: ['S1'] }, { path: 'a.yml', line: 12, text: 'x ****', by: ['S1'] }], places: new Map([['E1', { state: 'moved', lines: [3, 3], path: 'c.yml' }], ['E2', { state: 'changed', lines: [4, 4] }]]) })
  assert.deepEqual([...files.values()].map(({ repo, path, today, marks, shown }) => ({ repo, path, today: [...today], shown, marks: marks.map(({ line, n, today, versions }) => [line, n, today, versions]) })), [
    { repo: '', path: 'a.yml', today: ['c.yml', 'a.yml'], shown: ['key: ****', 'token: ****', '  "****"', 'open', 'x ****'], marks: [['key: ****', 1, 3, []], ['token: ****', 7, undefined, []], ['"****"', 9, undefined, [{ commit: 'c2', path: 'a.yml', n: 9 }]], ['x ****', 12, undefined, [{ commit: 'c2', path: 'a.yml' }]]] }, { repo: 'api', path: 'a.yml', today: ['a.yml'], shown: ['key: ****'], marks: [['key: ****', 1, undefined, []]] }])
})

test('a value is read from the line that was recorded, whatever stands in the file of today', () => {
  // Another value stands behind the same words today, and one of two entries that look alike is gone.
  const old = `db:\n  password: ${v(1)}\nmail:\n  password: ${v(2)}\n`
  assert.deepEqual(known({ evidence: [quote([1, 4], 'db:\n  password: ****\nmail:\n  password: ****')], versions: { c1: { 'a.yml': old } }, today: { 'a.yml': `db:\n  password: ${v(3)}\n` } }), { values: [v(1), v(2)], asked: ['c1', 'c1'] })
  assert.deepEqual(known({ hits: [hit(4, 'password: ****', { committed: true })], scans: [{ id: 'S1', commit: 'c1' }], versions: { c1: { 'a.yml': old } }, today: { 'a.yml': '' } }).values, [v(2)])
  // A quoted change holds lines of two versions.
  const change = quote(undefined, 'index 1..2\n@@ -2 +2 @@\n-  password: ****\n+  password: ****', { kind: 'commit' }); assert.deepEqual(known({ evidence: [change], versions: { c1: { 'a.yml': old }, 'c1^1': { 'a.yml': `db:\n  password: ${v(4)}\n` } } }).values, [v(1), v(4)])
  // A remark behind the value, and an address around it
  assert.deepEqual(known({ evidence: [quote([1, 1], 'password: ****')], versions: { c1: { 'a.yml': `password: ${v(1)} # ours` } } }).values, [v(1), `${v(1)} # ours`]); assert.ok(known({ evidence: [quote([1, 1], 'url: ****')], versions: { c1: { 'a.yml': `url: postgres://app:${v(1)}@db/shop` } } }).values.includes(v(1)))
  // A plain word would block every mention of it, and a variable is no value.
  assert.deepEqual(known({ evidence: [quote([1, 2], 'password: ****\nkey: ****')], versions: { c1: { 'a.yml': 'password: sesame\nkey: ${SOME_LONG_VALUE_1}' } } }).values, [])
  // Stars that somebody wrote hide nothing. A file can be read in two ways, and the right one is not the first.
  assert.deepEqual(known({ evidence: [quote([1, 3], 'a\n****\nfee: **** yen')], versions: { c1: { 'a.yml': 'a\n****\nfee: **** yen' } }, today: { 'a.yml': `a\n${v(1)}\nfee: ${v(2)} yen` } }), { values: [], asked: ['c1', 'c1'] })
  assert.deepEqual(known({ evidence: [quote([1, 1], 'ｶﾅ use("****")')], versions: { c1: { 'a.yml': [`渦 use("${v(1)}")`, `ｶﾅ use("${v(1)}")`] } } }).values, [v(1)])
})

test('without that version a line that reads the same has to do, then the lines close to its place, then the files that came since', () => {
  const loose = quote([2, 2], 'use("****", 5)', { commit: null }), at = (text, more) => known({ evidence: [loose], today: { 'a.yml': text }, ...more })
  assert.deepEqual(at(`x\ny\nuse("${v(1)}", 5)`), { values: [v(1)], asked: ['today'] }); assert.deepEqual(at('x\nuse("plain", 5)').values, [])
  // A version that is shorter than it was said to be
  assert.deepEqual(known({ hits: [hit(9, 'use("****", 5)', { committed: true })], scans: [{ id: 'S1', commit: 'c1' }], versions: { c1: { 'a.yml': `use("${v(1)}", 5)` } }, today: {} }).values, [v(1)])
  // The version of the last commit may hold the line, although the file held something else as well when it was searched.
  assert.deepEqual(known({ hits: [hit(9, 'use("****", 5)')], scans: [{ id: 'S1', commit: 'c1' }], versions: { c1: { 'a.yml': `use("${v(1)}", 5)` } }, today: {} }).values, [v(1)])
  // Edited behind the value, in front of it, or in the number of its name. A long word counts there as well.
  assert.deepEqual([`use("${v(1)}", 6)`, `let a = use("${v(1)}")`, `use("${pass}", 6)`].map(row => at('x\n' + row).values), [[v(1)], [v(1)], [pass]]); assert.deepEqual(known({ evidence: [quote([1, 1], 'key a5 = "****"', { commit: null })], today: { 'a.yml': `key a6 = "${v(1)}"` } }).values, [v(1)])
  assert.deepEqual(known({ evidence: [quote([1, 1], '- ****', { commit: null })], today: { 'a.yml': `# new\n- ${v(1)} // seen` } }).values, [v(1)])
  // Far away it is another line, and what the ledger shows is no secret.
  assert.deepEqual(at('x\n'.repeat(60) + `use("${v(1)}", 6)`).values, []); assert.deepEqual(at('x\n'.repeat(31) + `use("${v(1)}", 6)`).values, [v(1)]); assert.deepEqual(known({ evidence: [loose], hits: [hit(3, `use("${v(2)}", 7)`)], today: { 'a.yml': `x\nuse("${v(2)}", 8)` } }).values, [])
  // A line that begins otherwise, and a plain word where the value was, are no answer. Then the files that came since are asked.
  assert.deepEqual(known({ evidence: [quote([1, 1], '- ****', { commit: null })], today: { 'a.yml': `zz${v(2)}` } }).values, []); assert.deepEqual(at('x\nuse("sesame", 6)', { newer: [`use("${v(1)}", 5)`] }).values, [v(1)])
  const moved = at('x', { newer: [`go\nuse("${v(1)}", 5)`, `use("${v(2)}", 6)`] }); assert.deepEqual(moved, { values: [v(1)], asked: ['today', ['newer', ['a.yml'], []]] }); assert.deepEqual(known({ evidence: [quote([1, 1], '- ****', { commit: null })], today: {}, newer: [`- ${v(1)}`] }), { values: [], asked: ['today'] })
})

test('of an environment file only the secrets are kept, although all of it is hidden', () => {
  const text = `AWS_REGION=ap-northeast-1\nAPI_BASE_URL=https://api.example.com/v1\nAPI_KEY=${v(1)}\nDATABASE_URL=postgres://app:${v(2)}@db/shop\n# OLD_TOKEN="${v(3)}"\nLIMIT=5000`
  assert.deepEqual([...secretsIn(text.split('\n'))].sort(), [v(1), v(2), v(3)])
  // Under any name a long mixture is one. An address, a word, a variable and what is only half of a mixture are none.
  const mixture = ['Ab1Cd2', 'Ef3Gh4'].join(''), of = row => [...secretsIn([row])]
  for (const row of ['BUILD=' + mixture, `postgres://app:${mixture}@db/x`, `export API_KEY="${mixture}" # x`, `API_KEY=${mixture} # x`]) assert.deepEqual(of(row), [mixture], row)
  for (const row of ['BUILD=' + mixture.slice(1), 'BUILD=https://x.example/' + mixture, 'BUILD=' + mixture.toLowerCase(), 'BUILD=' + mixture.toUpperCase(), 'BUILD=AbCdEfGhIjKlMnOp', 'API_KEY=opensesame', 'API_KEY=${KEY_1234567890}']) assert.deepEqual(of(row), [], row)
  const rows = text.split('\n').map((row, i) => hit(i + 1, row.replace(/=.*/, '=****'), { path: 'settings.env', committed: true })); assert.deepEqual(known({ hits: rows, scans: [{ id: 'S1', commit: 'c1' }], versions: { c1: { 'settings.env': text } } }), { values: [v(1), v(2), v(3)], asked: ['c1'] })
})

test('two versions of a file hide the same, and an ordinary line stays readable', () => {
  const file = (rows, shown) => ({ rows, shown: [...shown], hidden: 0, secrets() { return this.rows.flatMap((row, i) => row === this.shown[i] ? [] : [v(1), v(2), 'sesame'].filter(value => row.includes(value) && !this.shown[i].includes(value))) }, cover(i, more) { const old = this.shown[i]; for (const [from, to] of more.toSorted((a, b) => b[0] - a[0])) this.shown[i] = this.shown[i].length === this.rows[i].length ? this.rows[i].slice(0, from) + '****' + this.rows[i].slice(to) : this.shown[i]; return this.shown[i] !== old } })
  const stars = '/********/', before = file([`- ${v(1)}`, '- sesame', 'open("sesame")', stars], ['- ****', '- ****', 'open("sesame")', stars]), now = file([`go ${v(1)}`, '- sesame', 'sesame oil', "'sesame'", stars], [`go ${v(1)}`, '- sesame', 'sesame oil', "'sesame'", stars]); stayHidden(before, now, [])
  assert.deepEqual([before.shown, now.shown], [['- ****', '- ****', 'open("****")', stars], ['go ****', '- ****', 'sesame oil', "'****'", stars]])
  // Without an earlier version the recorded line in its own place is hidden, also when its value is a plain word.
  const mark = (line, n, today) => ({ line, n, today, versions: [] }), alone = file(['name sesame', 'name sesame', 'name other'], ['name sesame', 'name sesame', 'name other']); stayHidden(null, alone, [mark('name ****', 5, 2)]); assert.deepEqual(alone.shown, ['name sesame', 'name ****', 'name other']); stayHidden(null, alone, [mark('name ****', 1)]); assert.deepEqual(alone.shown, ['name ****', 'name ****', 'name other'])
  const sure = file(['name sesame'], ['name sesame']); stayHidden(null, sure, [{ ...mark('name ****', 1), versions: [{ commit: 'c1', n: 1 }] }]); assert.deepEqual(sure.shown, ['name sesame'])
  // Across a change the same words lead to a value on the other side. Stars of the file itself lead nowhere.
  const a = file([`use("${v(1)}", 5)`, 'Price: ****', `go ${v(1)}`], [`use("${v(1)}", 5)`, 'Price: ****', `go ${v(1)}`]), b = file([`use("${v(2)}", 5)`, 'Price: offer-2026x', `go ${v(1)}`], ['use("****", 5)', 'Price: offer-2026x', `go ${v(1)}`]); acrossChanges(a, b, [[0, 2, 0, 2]])
  assert.deepEqual([a.shown, b.shown], [['use("****", 5)', 'Price: ****', 'go ****'], ['use("****", 5)', 'Price: offer-2026x', 'go ****']])
})

describe('hidden values and the commands', { concurrency: 6 }, () => {
  test('a repository that is registered together with its first quotation hides the values of its own settings', async () => {
    const api = project({ ...ignore, 'src/a.txt': 'x\n' }), root = project(), t = await open(root), repos = [{ name: 'api', root: api }]; put(api, env, `KEY_1=${v(1)}\n`); put(api, 'src/a.txt', `use("${v(1)}", 5)\n`); commit(api, 'use')
    const quoted = { id: 'E1', repo: 'api', path: 'src/a.txt', lines: 1, expect: 'use(', fact: 'f' }; await t.reject(/evidence\[0\]\.fact: looks like a secret value/, notes({ repos, evidence: [{ ...quoted, fact: `It is ${v(1)}` }] })); assert.ok(!all(t).includes(v(1)))
    await t.add(notes({ repos, evidence: [quoted], scans: [{ id: 'S1', q: 'Q1', repo: 'api', find: 'use(' }] })); assert.equal(t.ledger().evidence[0].excerpt, 'use("****", 5)'); assert.ok(!all(t).includes(v(1)))
  })

  test('a password that was changed since then stays hidden wherever the old one still stands', async () => {
    const yml = n => `db:\n  host: db01\n  password: ${v(n)}\n`, root = project({ 'config/app.yml': yml(1), 'scripts/backup.sh': `dump db01 ${v(1)} --fast\n` }), t = await open(root), look = rev => t.do('history', '--commit', rev, '--path', 'scripts/backup.sh')
    await t.add(notes({ evidence: [{ id: 'E1', path: 'config/app.yml', lines: '1-3', expect: 'host', fact: 'f' }] })); assert.match(await look('HEAD'), /^\+dump db01 \*{4} --fast$/m); put(root, 'config/app.yml', yml(2)); commit(root, 'another password')
    assert.match(await look('HEAD~1'), /^\+dump db01 \*{4} --fast$/m); await t.add({ scans: [{ id: 'S1', q: 'Q1', find: 'dump' }] }); await t.do('report'); assert.ok(!(all(t) + t.read('report.md') + await t.do('recheck')).includes(v(1)))
  })

  test('an ordinary setting stays readable after a search met it in the settings, and what was sorted stays sorted', async () => {
    const root = project({ ...ignore, 'src/api.ts': 'region = env.AWS_REGION ?? "ap-northeast-1"\n', 'src/queue.ts': `if (region === "ap-northeast-1") retry(3)\nuse("${v(1)}")\n` }), t = await open(root); put(root, env, `AWS_REGION=ap-northeast-1\nAPI_KEY=${v(1)}\n`)
    const search = { id: 'S1', q: 'Q1', regex: 'AWS_REGION|region|use' }; await t.add(notes({ scans: [search], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })); await t.add({ scans: [{ id: 'S2', q: 'Q1', find: 'ap-northeast-1' }], evidence: [{ id: 'E1', path: 'src/queue.ts', lines: '1-2', expect: 'ap-northeast-1', fact: 'In ap-northeast-1 it tries three times' }] })
    assert.equal(t.ledger().evidence[0].excerpt, 'if (region === "ap-northeast-1") retry(3)\nuse("****")'); await t.reject(/scans\[0\]\.find: looks like a secret value/, { scans: [{ id: 'S3', q: 'Q1', find: v(1) }] })
    // The settings went away. Without the version of the commit nobody would know the value, and the line would look like a new one.
    rmSync(join(root, env)); assert.match(await t.add({ scans: [{ ...search, not: ['docs/**'] }] }), /^S1 \d+ hit\(s\), \d+ file\(s\) searched, 0 new$/m); assert.match(await t.do('show', '--q', 'Q1', '--state', 'in'), /use\("\*{4}"\)/)
  })

  test('a search meets hidden values before the first commit, and a word that only the heading of a table makes a secret', async () => {
    const root = sandbox('inv-'); git(root, 'init', '-q', '-b', 'main'); put(root, '.gitignore', '/.agent/.local/\n'); for (let i = 0; i < 6; i++) put(root, `c${i}.yml`, `password: ${v(i)}\n`); put(root, 'users.csv', `name,password\nbob,${v(9)}\n`)
    const t = await open(root); assert.match(await t.add(notes({ scans: [{ id: 'S1', q: 'Q1', find: 'password' }] })), /^S1 7 hit\(s\)/m); await t.reject(/scans\[0\]: the search words hold a value that is hidden as a secret \(users\.csv:2\)/, { scans: [{ id: 'S2', q: 'Q1', find: v(9) }] }); assert.match(await t.do('recheck'), /^S1 finds lines in 7 file\(s\) with hidden values, and nobody can tell/m)
  })

  test('a line keeps its verdict when more is known as a secret than at that time', async () => {
    const root = project({ ...ignore, 'a.txt': `go ${v(1)} now\ngo there\n` }), t = await open(root), search = { id: 'S1', q: 'Q1', find: 'go ' }; await t.add(notes({ scans: [search], sort: [{ q: 'Q1', match: 'a.txt:1', as: 'in', label: 'one' }, { q: 'Q1', match: 'a.txt:2', as: 'out', reason: 'two' }] })); assert.ok(all(t).includes(v(1)))
    put(root, env, `API_KEY=${v(1)}\n`); assert.match(await t.add({ scans: [search] }), /, 0 new$/m); assert.ok(!all(t).includes(v(1))); assert.match(await t.do('show', '--q', 'Q1', '--state', 'in'), /^Q1 in: 1 hit\(s\) in 1 file\(s\)\na\.txt \(1\)\n {2}1: go \*{4} now$/m)
  })

  test('where a key or stars stood, the lines that came instead are shown, and can be quoted', async () => {
    const key = ['  tls: |', '    -----BEGIN PRIVATE' + ' KEY-----', ...Array.from({ length: 6 }, (_, i) => '    ' + Buffer.from('made up ' + i).toString('base64').repeat(4)), '    -----END PRIVATE' + ' KEY-----'], tail = n => ['  timeout: 30', 'shipping:', `  freeFrom: ${n}000`, `  fee: ${n}50`, 'members: free'], root = project({ 'values.yaml': ['ingress:', ...key, ...tail(5)].join('\n') + '\n', 'a.md': '# Fee\n\n****\n\nFree from 5000 yen.\n' }), t = await open(root)
    await t.add(notes({ evidence: [{ id: 'E1', path: 'values.yaml', lines: '1-14', expect: 'freeFrom', fact: 'f' }, { id: 'E2', path: 'a.md', lines: '1-5', expect: 'Free from', fact: 'f' }] })); put(root, 'values.yaml', ['ingress:', ...tail(9)].join('\n') + '\n'); put(root, 'a.md', '# Fee\n\nShipping costs 800 yen now.\n\nFree from 5000 yen.\nTax: **** percent\n/' + '*'.repeat(30) + '/\n')
    const out = await t.do('history', '--since', 'E1'); assert.match(out, /^\+ {5}4 {3}freeFrom: 9000$/m); assert.match(out, /^\+ {5}5 {3}fee: 950$/m); assert.match(await t.do('history', '--since', 'E2'), /^- {5}3 \*{4}\n\+ {5}3 Shipping costs 800 yen now\.\n {6}4 \n {6}5 Free from 5000 yen\.\n\+ {5}6 Tax: \*{4} percent\n\+ {5}7 \/\*{30}\/$/m); assert.match(await t.add({ evidence: [{ id: 'E3', path: 'values.yaml', lines: 4, expect: 'freeFrom: 9000', fact: 'free from 9000' }] }), /^E3 values\.yaml:4 \(uncommitted\) \| freeFrom: 9000$/m)
  })

  test('the value is found again in a file of another encoding, in a change that is quoted from its middle, and in a long line of a log', async () => {
    const steps = Array.from({ length: 60 }, (_, i) => `step(${i})`), root = project({ ...ignore, 'a.js': steps.join('\n') + '\n' }); put(root, env, [1, 2, 3, 4].map(n => `KEY_${n}=${v(n)}\n`).join(''))
    writeFileSync(join(root, 'latin.txt'), Buffer.from(`caf\xe9 \xe0 la\nuse("${v(1)}", 5) # caf\xe9 !\n`, 'latin1')); writeFileSync(join(root, 'kana.txt'), Buffer.concat([Buffer.from([0xb6, 0xc5]), Buffer.from(` use("${v(2)}", 5)\n`)]))
    put(root, 'a.js', steps.toSpliced(10, 0, ...Array.from({ length: 16 }, (_, i) => `more(${i})`), `use("${v(3)}", 5)`, 'more(17)').toSpliced(50, 0, 'expected words').join('\n') + '\n'); const sha = commit(root, 'more'), t = await open(root); put(t.dir, 'inputs/app.log', `start\n{"call":["${v(4)}"],"pad":"${'abc '.repeat(1200)}"}\n`)
    await t.add(notes({ scans: [{ id: 'S1', q: 'Q1', find: 'use(', in: ['latin.txt'] }, { id: 'S2', q: 'Q1', find: 'ｶﾅ use(' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'a.js', expect: 'expected words', fact: 'f' }, { id: 'E2', kind: 'log', path: 'inputs/app.log', lines: 2, expect: 'call', origin: 'ops', fact: 'f' }] })); assert.match(t.ledger().evidence[0].excerpt, /^(?!diff)[^]*use\("\*{4}", 5\)[^]*\n@@/)
    rmSync(join(root, env)); put(root, 'other.txt', [1, 2, 3, 4].map(n => `go ${v(n)}\n`).join('')); await t.add({ scans: [{ id: 'S3', q: 'Q1', find: 'go ' }] }); const later = all(t) + await t.do('history', '--since', 'E1') + await t.do('recheck'); for (const n of [1, 2, 3, 4]) assert.ok(!later.includes(v(n)), String(n))
  })

  test('the value is found again when the file got another name before anybody committed it', async context => {
    const plain = realpathSync(mkdtempSync(join(tmpdir(), 'inv-plain-'))); context.after(() => rmSync(plain, { recursive: true, force: true, maxRetries: 10 }))
    for (const [root, isLater] of [[project(ignore), false], [project(ignore), true], [plain, false]]) {
      put(root, env, `KEY=${v(1)}\n`); put(root, 'a.txt', `run()\nuse("${v(1)}", 5)\n`); const t = await open(root); await t.add(notes({ scans: [{ id: 'S1', q: 'Q1', find: 'use(' }] })); if (isLater) commit(root, 'searched')
      rmSync(join(root, env)); renameSync(join(root, 'a.txt'), join(root, 'b.txt')); put(root, 'c.txt', `go ${v(1)}\n`); if (isLater) { git(root, 'add', '-A'); commit(root, 'renamed') }
      const out = await t.do('recheck'); assert.match(out, /^ {2}\+ b\.txt:2 use\("\*{4}", 5\)$/m); await t.add({ scans: [{ id: 'S2', q: 'Q1', find: 'go ' }] }); assert.ok(!(out + all(t)).includes(v(1)))
    }
  })
})
