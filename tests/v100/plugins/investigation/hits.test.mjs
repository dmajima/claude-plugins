// Which line of today is which recorded one. A verdict stays with its line, no hit is lost, and what changed is named. The values are made up here.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { align, isElsewhere, isInPlace, mergeHits, pastOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/hits.mjs'
import { openRepository } from '../../../../distributions/claude-code/investigation/scripts/ledger/git.mjs'
import { openMemory } from '../../../../distributions/claude-code/investigation/scripts/ledger/memory.mjs'
import { READING } from '../../../../distributions/claude-code/investigation/scripts/ledger/outline.mjs'
import { listFiles, prepare, runAll } from '../../../../distributions/claude-code/investigation/scripts/ledger/scan.mjs'
import { inTime, worked } from '../../support/clock.mjs'
import { commit, concurrency, handOn, open, project, put, result } from './helper.mjs'

const v = n => ['s3cr', 'etValue', n].join(''), yml = value => `db:\n  user: shop\n  password: ${value}\n  pool: 5\n`
const many = n => Array.from({ length: n }, (_, i) => `"option${i}":"value${i}"`).join(',')
const search = (id, words, more) => ({ id, q: 'Q1', ...(words instanceof RegExp ? { regex: words.source } : { find: words }), ...more }), sorted = (match, as, why, more) => ({ q: 'Q1', match, as, ...(as === 'in' ? { label: why } : { reason: why }), ...more })
const notes = more => ({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?', ...(more.claims && { answer: 'C1' }) }], ...more })
const hitsOf = t => readFileSync(join(t.dir, t.ledger().hits), 'utf8').split('\n').filter(Boolean).map(line => JSON.parse(line)), list = t => hitsOf(t).map(hit => `${hit.path}:${hit.line} ${hit.as ?? '-'} ${hit.label ?? hit.reason ?? '-'} ${hit.by}`)
// The marks of an older version of the plugin cannot be compared with those of today.
function age(t) {
  const next = t.ledger(), rows = readFileSync(join(t.dir, next.hits), 'utf8').replaceAll(`":"${READING}:`, '":"3:'), sum = text => createHash('sha256').update(text).digest('hex'), hits = `hits-${sum(rows).slice(0, 12)}.jsonl`
  put(t.dir, hits, rows); next.hits = hits; put(t.dir, 'investigation.json', JSON.stringify({ ...next, seal: sum(JSON.stringify({ ...next, seal: undefined })) }, null, 2) + '\n')
}
// Every line of a list was sorted, and a reviewer has agreed.
async function confirmed(root, scans, label) {
  const t = await open(root)
  await t.add(notes({ scans, sort: [sorted('**', 'in', label)], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'These are all', supports: scans.map(scan => scan.id) }] }))
  await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^ {2}C1 confirmed$/m)
  return t
}

test('lines are matched by their numbers, by their words, and among equal ones by their place and order', () => {
  const stamp = READING + ':', row = (line, text, more) => ({ path: 'a', line, text, raw: text, ...more }), past = pastOf(), show = ({ pairs, unclear }) => [[...pairs].map(([now, old]) => `${old.line}>${now.line}`), [...unclear].map(now => now.line)]
  const same = { file: stamp + 'x' }, a = { scope: stamp + 'a' }, b = { scope: stamp + 'b' }
  // In the same file only the number counts, however equal the words are.
  assert.deepEqual(show(align([row(2, 'x', same), row(7, 'x', same)], [row(7, 'x', same), row(9, 'x', same)], past)), [['7>7'], []])
  // In another file: those under the same lines first, then as many as before in their order, and otherwise the closest.
  assert.deepEqual(show(align([row(2, 'x', a), row(7, 'x', b)], [row(4, 'x', b)], past)), [['7>4'], []])
  assert.deepEqual(show(align([row(1, 'x'), row(3, 'x')], [row(3, 'x'), row(5, 'x')], past)), [['1>3', '3>5'], []])
  assert.deepEqual(show(align([row(10, 'x'), row(20, 'x'), row(30, 'x')], [row(19, 'x'), row(29, 'x')], past)), [['20>19', '30>29'], []])
  assert.deepEqual(show(align([row(10, 'x'), row(20, 'x')], [row(5, 'x'), row(11, 'x'), row(21, 'x')], past)), [['10>11', '20>21'], [5, 11, 21]])
  assert.deepEqual(show(align([row(1, 'x', { as: 'in' }), row(2, 'x', { as: 'out' })], [row(2, 'x')], past)), [['2>2'], [2]])
  // As many as before in one function stay in their order, also with different verdicts. In an entry of another name nothing is the same.
  const mixed = [row(10, 'x', { ...a, as: 'in' }), row(20, 'x', { ...a, as: 'out' })]; assert.deepEqual(show(align(mixed, [row(12, 'x', a), row(22, 'x', a)], past)), [['10>12', '20>22'], []]); assert.deepEqual(show(align(mixed, [row(12, 'x', { ...a, home: 'h' }), row(22, 'x', { ...a, home: 'h' })], past)), [[], []])
  assert.deepEqual([isInPlace({ ...a, home: 'h' }, { ...a, home: 'h' }), isInPlace({ ...a, home: 'h' }, { ...a, home: 'i' }), isInPlace({ ...a, home: 'h' }, { ...b, home: 'h' }), isInPlace({ home: 'h' }, { home: 'h' })], [true, false, false, false])
  // What is hidden may differ. Only the same search can tell something by the order, and a line that is shown in another way is not recognized.
  const veiled = (line, raw) => ({ path: 'a', line, text: 'k: ****', raw }), old = [veiled(1), veiled(3)]
  assert.deepEqual(show(align(old, [veiled(3, 'k: 1'), veiled(5, 'k: 2')], past)), [['1>3', '3>5'], []]); assert.deepEqual(show(align(old, [veiled(3, 'k: 1')], past, () => false)), [[], []]); assert.deepEqual(show(align(old, [row(3, 'k: ${KEY}')], past)), [[], []])
  assert.deepEqual(show(align([row(1, `k: ${v(1)}`)], [{ ...veiled(4, `k: ${v(1)}`) }, { ...veiled(5, `k: ${v(2)}`) }], past)), [['1>4'], []])
  assert.deepEqual(show(align([row(10, 'x'), row(20, 'x')], [row(15, 'x')], past)), [['10>15'], []])
  // Of a long line the mark speaks for all that was shown. Only where the file holds hidden values something else may be in it.
  const long = more => ({ text: 'a…', mark: 'm', raw: 'a b', ...more }); assert.deepEqual([past.isSame(long(), long({ raw: 'a c' })), past.isSame(long({ veil: 'x' }), long()), past.isSame(long(), long({ mark: 'n' })), past.isSame(long({ text: 'k: ****…' }), long({ text: 'k: ****…' }))], [true, undefined, false, undefined])
  const memory = openMemory(), sealed = long({ seal: memory.seal('a b'), veil: 'x' }); assert.deepEqual([pastOf({ memory }).isSame(sealed, long()), pastOf({ memory }).isSame(sealed, long({ raw: 'a c' })), pastOf({ memory: openMemory() }).isSame(sealed, long())], [true, false, undefined])
  const { hits, added } = mergeHits([{ q: 'Q1', ...row(1, 'x'), by: ['S1'], as: 'in', label: 'l' }], 'Q1', 'S2', undefined, [row(1, 'x', same), row(8, 'y', same)])
  assert.deepEqual([added, hits.map(({ line, by, as }) => [line, by, as])], [1, [[1, ['S1', 'S2'], 'in'], [8, ['S2'], null]]])
  // The same line for another question, or in another repository, has a verdict of its own.
  const others = [{ q: 'Q2', ...row(1, 'x'), by: ['S9'], as: 'in' }, { q: 'Q1', repo: 'api', ...row(1, 'x'), by: ['S8'], as: 'out' }], apart = mergeHits(others, 'Q1', 'S1', undefined, [row(1, 'x')]); assert.deepEqual([apart.added, apart.hits.map(({ q, repo, by, as }) => [q, repo, by, as])], [1, [['Q1', undefined, ['S1'], null], ['Q1', 'api', ['S8'], 'out'], ['Q2', undefined, ['S9'], 'in']]])
})

test('of a long line that is cut at another place the words of today are shown, unless both are surely the same', () => {
  const memory = openMemory(), raw = 'key: abc def', old = more => ({ q: 'Q1', path: 'a', line: 1, text: 'key: abc…', mark: 'm', seal: memory.seal(raw), file: READING + ':x', by: ['S1'], as: 'in', label: 'l', ...more }), now = { path: 'a', line: 1, text: '…: **** def…', mark: 'n', raw, file: READING + ':x' }
  const shown = (one, other) => { const { hits } = mergeHits([old(one)], 'Q1', 'S2', undefined, [{ ...now, ...other }], pastOf({ memory })); assert.equal(hits.length, 1); return hits[0].text }
  // What a reviewer has seen stays, also when more of it is hidden by now. Older rules may have shown more than those of today.
  assert.deepEqual([shown({ seal: undefined }, { mark: 'm' }), shown(), shown({ file: '3:x' })], ['key: abc…', 'key: abc…', '…: **** def…'])
})

// The same line stands in every entry of a list. Whose verdict does each of them have, when entries come, go and change their order?
test('a verdict stays with the entry in which its line stands', () => {
  const lists = {
    'a.json': rows => '{\n  "jobs": [\n' + rows.map(n => `    {\n      "name": "${n}",\n      "uses": "mailer",\n      "retries": 3\n    }`).join(',\n') + '\n  ]\n}\n', 'a.ini': rows => rows.map(n => `[${n}]\nuses = mailer\nretries = 3\n`).join('\n'), 'a.yml': rows => 'jobs:\n' + rows.map(n => `  - name: ${n}\n    uses: mailer\n    retries: 3\n`).join(''),
    'a.js': rows => 'export const jobs = [\n' + rows.map(n => `  {\n    name: '${n}',\n    uses: 'mailer',\n    retries: 3\n  }`).join(',\n') + '\n]\n', 'a.sql': rows => rows.map(n => `CREATE PROCEDURE ${n}\nAS\nBEGIN\n  EXEC send 'mailer';\nEND\nGO\n`).join('\n'), 'a.xml': rows => '<jobs>\n' + rows.map(n => `  <job>\n    <name>${n}</name>\n    <uses>mailer</uses>\n  </job>`).join('\n') + '\n</jobs>\n', 'a.md': rows => '# Jobs\n\n' + rows.map(n => `## ${n}\n\nIt uses the mailer.\n`).join('\n')
  }
  const root = project(Object.fromEntries([...Object.keys(lists), ...'a.toml b.json a.py b.py a.go a.cs b.cs a.test.js b.md c.md c.yml b.xml b.html c.json c.cs'.split(' ')].map(path => [path, 'x\n']))), repo = openRepository(root), find = (path, text) => { put(root, path, text); const listing = listFiles(repo); return runAll(repo, [prepare({ id: 'S1', q: 'Q1', find: 'mailer', in: [path] }, listing)], listing)[0].hits }
  const then = ['Alpha', 'Bravo', 'Charlie'], entryOf = (write, rows, line) => rows.findLast(name => write(rows).split('\n').findIndex(row => row.includes(name)) < line)
  for (const [path, write] of Object.entries(lists)) for (const [now, kept] of [[['Bravo', 'Charlie', 'Delta'], ['Bravo']], [['Charlie', 'Alpha', 'Bravo'], ['Alpha', 'Bravo']], [['Bravo', 'Charlie'], ['Bravo']], [['Delta', 'Alpha', 'Bravo', 'Charlie'], ['Alpha', 'Bravo']]]) {
    const old = mergeHits([], 'Q1', 'S1', undefined, find(path, write(then)), pastOf()).hits; for (const hit of old) { const name = entryOf(write, then, hit.line); Object.assign(hit, name === 'Charlie' ? { as: 'out', reason: name } : { as: 'in', label: name }) }
    // What was ruled out is judged again, because the rest of its file is another one.
    const { hits } = mergeHits(old, 'Q1', 'S1', undefined, find(path, write(now)), pastOf()), seen = hits.map(hit => [entryOf(write, now, hit.line), hit.label ?? hit.reason ?? null]); assert.deepEqual(seen, now.map(name => [name, kept.includes(name) ? name : null]), `${path} ${now}`)
  }
  // Its name tells what a line belongs to, also where only one line of its kind stands in the file. Whoever edits the rest of an entry leaves it what it is, and whoever gives it another name, or puts another one there, does not.
  const others = {
    ...lists, 'a.toml': rows => rows.map(n => `[[jobs]]\nuses = "mailer"\nname = "${n}"\nretries = 3\n`).join('\n'), 'b.json': rows => `{\n${rows.map(n => `  "${n}": {\n    "uses": "mailer",\n    "retries": 3\n  }`).join(',\n')}\n}\n`, 'a.py': rows => 'jobs = [\n' + rows.map(n => `    dict(\n        uses="mailer",\n        name="${n}",\n        retries=3,\n    ),\n`).join('') + ']\n', 'b.py': rows => rows.map(n => `def ${n}(total):\n    retries = 3\n    send("mailer")\n`).join('\n\n'),
    'a.go': rows => 'var jobs = []Job{\n' + rows.map(n => `\t{\n\t\tName: "${n}",\n\t\tUses: "mailer",\n\t\tRetries: 3,\n\t},\n`).join('') + '}\n', 'a.cs': rows => 'class Jobs\n{\n    List<Job> all = new List<Job>\n    {\n' + rows.map(n => `        new Job\n        {\n            Uses = "mailer",\n            Name = "${n}",\n            Retries = 3,\n        },\n`).join('') + '    };\n}\n', 'b.cs': rows => 'class Jobs\n{\n' + rows.map(n => `    public void ${n}()\n    {\n        Send("mailer");\n        Wait(3);\n    }\n`).join('\n') + '}\n',
    'a.test.js': rows => rows.map(n => `it('sends ${n}', () => {\n  const retries = 3\n  send('mailer')\n})\n`).join('\n'), 'b.md': rows => '# Jobs\n\n' + rows.map((n, i) => `## ${i + 1}. ${n}\n\nIt uses the mailer.\n\nretries: 3\n`).join('\n'), 'c.md': rows => '# Jobs\n\n## All\n\n' + rows.map((n, i) => `${i + 1}. ${n}\n   - uses the mailer\n   - retries: 3\n`).join(''), 'c.yml': rows => rows.map(n => `kind: Job\nmetadata:\n  name: ${n}\nspec:\n  uses: mailer\n  retries: 3\n`).join('---\n'), 'b.xml': rows => '<jobs>\n' + rows.map(n => `  <job name="${n}">\n    <uses>mailer</uses>\n    <retries>3</retries>\n  </job>`).join('\n') + '\n</jobs>\n', 'b.html': rows => rows.map(n => `<form id="${n}">\n  <p>the mailer</p>\n  <p>3</p>\n</form>`).join('\n') + '\n'
  }
  for (const [path, write] of Object.entries(others)) for (const as of ['in', 'unsure']) {
    const at = (rows, name) => { const all = write(rows).split('\n'), hits = all.map((row, i) => row.includes('mailer') ? i : -1).filter(i => i >= 0); return all.map((row, i) => row.includes('mailer') && i !== hits[rows.indexOf(name)] ? row.replace('mailer', 'nobody') : row).join('\n') }
    const after = text => { const old = mergeHits([], 'Q1', 'S1', undefined, find(path, at(then, 'Alpha')), pastOf()).hits; assert.equal(old.length, 1, path); Object.assign(old[0], { as, ...(as === 'in' ? { label: 'l' } : { reason: 'l' }) }); const { hits } = mergeHits(old, 'Q1', 'S1', undefined, find(path, text), pastOf()); assert.equal(hits.length, 1, path); return hits[0].as }
    assert.deepEqual([after(at(['Bravo', 'Charlie', 'Delta'], 'Delta')), after(at(['Delta', 'Bravo', 'Charlie'], 'Delta')), after(at(then, 'Bravo'))], [null, null, null], `${path} ${as}`)
    if (as === 'in') assert.deepEqual([after(at(['Bravo', 'Charlie', 'Alpha'], 'Alpha')), after(at(then, 'Alpha').replaceAll('3', '5')), after(at(['Delta', ...then], 'Alpha'))], ['in', 'in', 'in'], path)
  }
  // Whatever somebody approved before, they have not seen a line that came later or that was judged again. Before the first request for a review there is nothing to tell apart.
  const marked = since => { const old = mergeHits([], 'Q1', 'S1', undefined, find('a.json', lists['a.json'](then)), pastOf(), 0).hits; for (const hit of old) Object.assign(hit, { as: 'in', label: 'l' }); return mergeHits(old, 'Q1', 'S1', undefined, find('a.json', lists['a.json'](['Bravo', 'Charlie', 'Delta'])), pastOf(), since).hits.map(hit => hit.since) }; assert.deepEqual([marked(0), marked(2)], [[undefined, undefined, undefined], [undefined, undefined, 2]])
  // An entry without a name is known by its words, and a brace on a line of its own opens the list or the entry.
  const bare = (...rows) => '{\n  "jobs": [\n' + rows.map(([uses, n]) => `    {\n      "uses": "${uses}",\n      "retries": ${n}\n    }`).join(',\n') + '\n  ]\n}\n', again = (path, was, now) => { const old = mergeHits([], 'Q1', 'S1', undefined, find(path, was), pastOf()).hits; for (const hit of old) Object.assign(hit, { as: 'in', label: 'l' }); return mergeHits(old, 'Q1', 'S1', undefined, find(path, now), pastOf()).hits.map(hit => hit.as) }
  assert.deepEqual([again('c.json', bare(['mailer', 3], ['other', 1]), bare(['mailer', 3], ['other', 2])), again('c.json', bare(['mailer', 3], ['other', 1]), bare(['mailer', 4], ['other', 1]))], [['in'], [null]])
  const cs = n => `class A\n{\n    List<Job> all = new List<Job>\n    {\n        new Job { Uses = "mailer" },\n        new Job { Uses = "other", Retries = ${n} },\n    };\n}\n`; assert.deepEqual(again('c.cs', cs(1), cs(2)), ['in'])
  // A tag may hold a whole picture.
  const tag = n => `<jobs>\n  <job name="a" ${'a0'.repeat(100000)}\n  >\n    <uses>mailer</uses>\n    <retries>${n}</retries>\n  </job>\n</jobs>\n`, began = worked(); assert.deepEqual(again('b.xml', tag(1), tag(2)), ['in']); inTime(began, 15000)
})

test('a long list in which every entry holds the line is read within seconds', () => {
  const range = n => Array.from({ length: n }, (_, i) => i), text = 'openapi: 3.0.0\npaths:\n' + range(600).map(s => `  /item${s}:\n    get:\n      summary: s${s}\n      parameters:\n` + range(3).map(p => `        - name: p${p}\n          in: query\n          required: true\n          schema:\n            type: string\n`).join('') + range(12).map(k => `      x-note${k}: n${k}\n`).join('')).join('')
  const root = project({ 'api.yml': text, 'api.xml': '<jobs>\n' + range(1800).map(k => `  <job>\n    <name>n${k}</name>\n    <in>in: query</in>\n    <retries>${k}</retries>\n  </job>\n`).join('') + '</jobs>\n', 'one.sql': 'SELECT\n' + range(1800).map(k => `  CASE WHEN x = 'in: query' THEN ${k} END AS c${k},\n`).join('') + '  1\nFROM t;\n' }), repo = openRepository(root), listing = listFiles(repo), began = worked()
  assert.deepEqual(runAll(repo, ['api.yml', 'api.xml', 'one.sql'].map((path, i) => prepare({ id: 'S' + i, q: 'Q1', find: 'in: query', in: [path] }, listing)), listing).map(({ hits }) => [hits.length, new Set(hits.map(hit => hit.home)).size]), [[1800, 1800], [1800, 1800], [1800, 1]]); inTime(began, 8000)
})

test('a line is judged again at another place, under another condition, and when it went into a remark or out of one', () => {
  const at = (scope, more) => ({ ...(scope && { scope: READING + ':' + scope }), ...more }), cases = [[at('a', { as: 'in', home: 'x' }), at('a', { home: 'y' }), true], [at('a', { as: 'in', home: 'x' }), at('b', { home: 'x' }), true], [{ scope: '1:a', home: '1:x', as: 'in' }, at('a', { home: 'y' }), false], [at('a', { as: 'in' }), at('b'), true], [at('a', { as: 'out' }), at('b'), true], [at('a', { as: 'unsure' }), at('b'), true], [at('a', { as: 'out' }), at('a'), false], [at('a', { as: 'in' }), at('a', { comment: true }), true], [at('a', { as: 'in', comment: true }), at('a'), true], [{ scope: '1:a', as: 'out' }, at('b'), false], [{ as: 'out', comment: true }, at('b'), false]]
  for (const [old, now, expected] of cases) assert.equal(isElsewhere(old, now), expected, JSON.stringify([old, now]))
  const { hits, added } = mergeHits([{ q: 'Q1', path: 'a', line: 1, text: 'fee()', by: ['S1'], as: 'in', label: 'use', ...at('a') }], 'Q1', 'S1', undefined, [{ path: 'a', line: 1, text: 'fee()', raw: 'fee()', ...at('a', { comment: true }) }]); assert.deepEqual([added, hits[0].as, hits[0].comment], [1, null, true])
  // Another program around it, and nothing else: what was ruled out is judged again, the rest stays. A line that nobody has sorted yet is no new one.
  const again = (as, now, more) => { const { hits, added } = mergeHits([{ q: 'Q1', path: 'a', line: 1, text: 'fee()', by: ['S1'], as, ...(as && { reason: 'r' }), ...at('a', { file: READING + ':1', code: READING + ':1' }), ...more }], 'Q1', 'S1', undefined, [{ path: 'a', line: 1, text: 'fee()', raw: 'fee()', ...at('a', { file: READING + ':2', code: READING + ':2' }), ...now }]); return [added, hits.length, hits[0].as, hits[0].text] }
  assert.deepEqual([again('out'), again('unsure'), again('in'), again('out', { code: READING + ':1' }), again(null), again(null, { comment: true })], [[1, 1, null, 'fee()'], [1, 1, null, 'fee()'], [0, 1, 'in', 'fee()'], [0, 1, 'out', 'fee()'], [0, 1, null, 'fee()'], [0, 1, null, 'fee()']])
  // What is hidden by now is shown as it is now.
  assert.deepEqual(again('in', { text: '****', raw: 'fee()' }), [0, 1, 'in', '****'])
})

describe('hits', { concurrency }, () => {
  const jobs = rows => '{\n  "jobs": [\n' + rows.map(([name, uses]) => `    {\n      "name": "${name}",\n      "uses": "${uses}"\n    }`).join(',\n') + '\n  ]\n}\n'
  test('when the only use goes and another one comes, the answer falls and no draft tells the old one', async () => {
    for (const as of ['in', 'out']) {
      const root = project({ 'jobs.json': jobs([['TestAlpha', 'old-mailer'], ['Reminder', 'mailer']]) }), t = await open(root), scans = [search('S1', 'old-mailer'), search('S2', 'OldMailer')]
      await t.add(notes({ questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', plain: 'No', answer: 'C1' }], scans, sort: [sorted('**', as, 'only a test')], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'Only a test uses it', supports: ['S1', 'S2'] }] })); await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^ {2}C1 confirmed$/m); assert.match(await t.do('report', '--for', 'external'), /^draft /m)
      put(root, 'jobs.json', jobs([['Reminder', 'mailer'], ['MonthlyBill', 'old-mailer']])); const out = await t.do('recheck'); assert.match(out, /^ {2}~ jobs\.json:9 "uses": "old-mailer" \(in another function, section or entry now\)$/m); assert.match(out, /^C1 needs another look: S1 changed$/m); assert.match(out, /^Q1 partial likely against/m)
      await t.refuse(/the files changed after the searches S1\. Add the same searches again/, 'report', '--for', 'external'); assert.match(await t.add({ scans }), /^S1 1 hit\(s\), \d+ file\(s\) searched, 1 new$/m); assert.ok(list(t).includes('jobs.json:9 - - S1'))
      // Judged once more, it stands where it belongs. Whoever approved the claim has not seen it there, so the approval does not come back.
      assert.match(await t.add({ sort: [sorted('**', as, 'only a test')] }), /^ {2}C1 likely \| changed after claim-refuter approved it\. Ask again/m); assert.match(await t.do('recheck'), /^nothing changed$/m); await t.refuse(/^Q1 is not confirmed/m, 'report', '--for', 'external')
    }
  })

  test('in a file that nobody has committed, a ledger of an older version keeps its verdicts as long as every line stands where it stood', async () => {
    const root = project(), scans = [search('S1', 'mailer')], all = ['Alpha', 'Bravo', 'Charlie'].map(name => [name, 'mailer']); put(root, 'jobs.json', jobs(all)); const t = await open(root)
    await t.add(notes({ scans, sort: [sorted('jobs.json:5', 'in', 'a'), sorted('jobs.json:9', 'in', 'b'), sorted('jobs.json:13', 'out', 'c')] })); age(t); const out = await t.do('recheck'); assert.doesNotMatch(out, /^ {2}[+~-] /m); assert.match(out, /^S1 was recorded by an older version of the plugin, so where its lines stand cannot be compared in jobs\.json\. Read the lines that were ruled out there$/m)
    assert.match(await t.add({ scans }), /^S1 3 hit\(s\), \d+ file\(s\) searched, 1 new$/m); assert.deepEqual(list(t), ['jobs.json:5 in a S1', 'jobs.json:9 in b S1', 'jobs.json:13 - - S1'])
    // Every entry takes four lines, so with a new one at the top each number still holds the same words, and yet it is another entry.
    age(t); put(root, 'jobs.json', jobs([['Zero', 'mailer'], ...all])); await t.add({ scans }); assert.deepEqual(list(t), [5, 9, 13, 17].map(line => `jobs.json:${line} - - S1`)); put(root, 'jobs.json', jobs(all)); await t.add({ scans, sort: [sorted('**', 'in', 'a')] })
    // Two lines that differ have changed their places.
    const two = names => names.map(name => `${name} mailer\n`).join(''); put(root, 'b.txt', two(['send', 'stop'])); await t.add({ scans, sort: [sorted('b.txt:1', 'in', 'sends'), sorted('b.txt:2', 'in', 'stops')] }); age(t); put(root, 'b.txt', two(['stop', 'send'])); await t.add({ scans }); assert.ok(!list(t).includes('b.txt:1 in sends S1')); put(root, 'b.txt', two(['send', 'stop'])); await t.add({ scans, sort: [sorted('**', 'in', 'a')] })
    // Once one of them is gone, the numbers tell nothing any more.
    age(t); put(root, 'jobs.json', jobs(all.slice(1))); assert.match(await t.do('recheck'), /^ {2}- jobs\.json:/m)
  })

  test('a line that is gone does not stand in the report as if it were there', async () => {
    const root = project({ 'jobs.json': jobs([['Alpha', 'mailer'], ['Bravo', 'mailer']]) }), t = await open(root); await t.add(notes({ scans: [search('S1', 'mailer')], sort: [sorted('jobs.json:5', 'in', 'a'), sorted('jobs.json:9', 'in', 'b')] }))
    put(root, 'jobs.json', jobs([['Bravo', 'mailer']])); await t.do('report'); assert.match(t.read('report.md'), /^\| `jobs\.json:5`（今はない） \| `"uses": "mailer"` \| a \|\n\| `jobs\.json:5` \| `"uses": "mailer"` \| b \|$/m)
  })

  test('the number of a line belongs to the version that its search has seen, also in the ledger of an older version of the plugin', async () => {
    const js = 'log("start")\nfee(1)\nsave()\n', root = project({ 'a.js': js }), t = await open(root); await t.add(notes({ scans: [search('S1', 'fee('), search('S2', 'log(')], sort: [sorted('a.js:2', 'in', 'a use'), sorted('a.js:1', 'out', 'only a log')] }))
    // Another line above it, and only one of the two searches has seen that.
    put(root, 'a.js', 'import x\n' + js); commit(root, 'an import'); await t.add({ scans: [search('S2', 'log(')], sort: [sorted('a.js:2', 'out', 'only a log', { text: 'log' })] }); const before = ['a.js:2 out only a log S2', 'a.js:2 in a use S1']; assert.deepEqual(list(t).toSorted(), before.toSorted())
    age(t); assert.match(await t.add({ scans: [search('S2', 'log(')] }), /, 0 new$/m); assert.deepEqual(list(t).toSorted(), before.toSorted())
    // A file that is still the one of that time keeps what was ruled out there, whatever search meets the line.
    age(t); assert.match(await t.add({ scans: [search('S3', /l.g\(/)] }), /, 0 new$/m); assert.ok(list(t).includes('a.js:2 out only a log S2,S3')); assert.match(await t.add({ scans: [search('S1', 'fee(')] }), /, 0 new$/m); assert.ok(list(t).includes('a.js:3 in a use S1'))
  })

  test('a search still hears of a hidden value that changed, when another search has met the line since then', async () => {
    const root = project({ 'app.yml': yml(v(1)) }), t = await confirmed(root, [search('S1', 'password'), search('S2', 'pass_word')], 'sets it'); put(root, 'app.yml', yml(v(2))); assert.match(await t.add({ scans: [search('S3', /pass.ord/)] }), /^S3 1 hit\(s\), \d+ file\(s\) searched, 1 new$/m)
    const out = await t.do('recheck'); assert.match(out, /^ {2}~ app\.yml:3 password: \*{4} \(a hidden value in it changed\)$/m); assert.match(out, /^C1 needs another look: S1 changed$/m); assert.doesNotMatch(out, /S3 1 ->/)
    // Added again, it sees the line of today, and there is one line for both.
    await t.add({ scans: [search('S1', 'password')] }); assert.deepEqual(list(t), ['app.yml:3 - - S3,S1']); assert.match(await t.do('recheck'), /^nothing changed$/m)
  })

  test('what is hidden later on changes no line, whether it held stars of its own or was too long to be shown', async () => {
    const root = project({ 'run.sh': `login --mask **** --with ${v(1)}\n`, 'a.js': `const conf = { freeLimit: 5000, ${many(30)}, send: go(${v(1)}), oldFee: 1 }\n`, 'conf.txt': `password: ${v(1)}\n` }), t = await confirmed(root, [search('S1', /login|freeLimit/), search('S2', 'free_limit')], 'l')
    assert.match(await t.add({ evidence: [{ id: 'E1', path: 'conf.txt', lines: 1, expect: 'password', fact: 'f' }] }), /^a value that is hidden now also stood in S1, and is hidden there as well/m); assert.ok(!hitsOf(t).some(hit => hit.text.includes(v(1)))); assert.match(await t.do('recheck'), /^nothing changed$/m)
    // Another search cuts the long line at another place. The approval holds, because nobody has to read it again.
    assert.match(await t.add({ scans: [search('S3', 'oldFee')] }), /, 0 new$/m); assert.match(await t.do('show'), /^ {2}C1 confirmed$/m); put(root, 'run.sh', `login --mask **** --with ${v(2)}\n`); assert.match(await t.do('recheck'), /^ {2}~ run\.sh:1 .+ \(a hidden value in it changed\)$/m)
  })

  test('a line that another search has found stays, with its verdict, however alike the new one looks', async () => {
    const root = project({ 'config/app.yml': `main:\n  password: \${DB_PASSWORD}\ntest:\n  password: ${v(1)}\n`, 'conf.yml': `a:\n  password: ${v(2)}\nb:\n  password: ${v(3).toUpperCase()}\n` }), t = await open(root)
    await t.add(notes({ scans: [search('S1', /password: [a-z0-9]/, { in: ['config/**'] })], sort: [sorted('**', 'in', 'written in the file')] })); assert.deepEqual(list(t), ['config/app.yml:4 in written in the file S1'])
    assert.match(await t.add({ scans: [search('S2', 'DB_PASSWORD')] }), /^S2 1 hit\(s\), \d+ file\(s\) searched, 1 new$/m); assert.deepEqual(list(t), ['config/app.yml:2 - - S2', 'config/app.yml:4 in written in the file S1'])
    // Two lines that look the same, each found by a search of its own, also within one request
    await t.add({ scans: [search('S3', /password: [a-z]\d/, { in: ['conf.yml'] }), search('S4', /password: [A-Z]\d/, { in: ['conf.yml'] })] }); assert.deepEqual(list(t).slice(0, 2), ['conf.yml:2 - - S3', 'conf.yml:4 - - S4']); assert.match(await t.do('recheck'), /^nothing changed$/m)
  })

  test('a line with something new behind its mark is named, and is judged again', async () => {
    const line = paid => `{"db":{"password":"${v(1)}"},"FreeLimit":5000,${many(25)},"MemberFree":${paid}}\n`, root = project({ 'config/app.json': line(true) }), scans = [search('S1', 'FreeLimit', { in: ['config/**'] }), search('S2', 'free_limit')], t = await confirmed(root, scans, 'setting')
    put(root, 'config/app.json', line(false)); commit(root, 'members pay'); assert.match(await t.do('recheck'), /^ {2}~ config\/app\.json:1 .+ \(the line is long, and a part that is not shown changed\)$/m)
    assert.match(await t.add({ scans }), /^S1 1 hit\(s\), 1 file\(s\) searched, 1 new$[^]*^ {2}C1 likely \| 1 hit\(s\) unsorted/m)
  })

  test('a value that became a variable, or another value, is a change of its line', async () => {
    const root = project({ 'app.yml': yml(v(1)) }), scans = [search('S1', 'password'), search('S2', 'passwd')], t = await confirmed(root, scans, 'plain text')
    for (const value of ['${DB_PASSWORD}', v(2)]) { put(root, 'app.yml', yml(value)); const out = await t.do('recheck'); assert.match(out, /^S1 1 -> 1 hit\(s\)\n {2}~ app\.yml:3 password: .+ \(a hidden value in it changed\)\nC1 needs another look: S1 changed$/m); assert.match(out, /^Q1 partial likely against/m); assert.ok(!out.includes(v(2))) }
    commit(root, 'another password'); assert.match(await t.add({ scans }), /^S1 1 hit\(s\), \d+ file\(s\) searched, 1 new$/m)
    // Never committed. Handed on, nobody can tell more than that it is shown in another way.
    const loose = project(); put(loose, 'new.yml', yml(v(1))); const u = await open(loose); await u.add(notes({ scans })); put(loose, 'new.yml', yml(v(2))); assert.match(await u.do('recheck'), /^ {2}~ new\.yml:3 password: \*{4} \(a hidden value in it changed\)$/m); put(loose, 'new.yml', yml('${DB_PASSWORD}')); handOn(u); assert.match(await u.do('recheck'), /^ {2}~ new\.yml:3 password: \$\{DB_PASSWORD\} \(its hidden part cannot be compared\)$/m)
  })

  test('another search changes neither what a reviewer has seen nor what was compared', async () => {
    const root = project({ 'a.js': `const conf = { freeLimit: 5000, ${many(30)}, oldFee: 1 }\n`, 'conf.js': `export const conf = {\n  apiKey: "${v(1)}",\n}\n` }), t = await confirmed(root, [search('S1', 'freeLimit', { in: ['*.js'] }), search('S2', 'free_limit')], 'conf')
    assert.match(await t.add({ scans: [search('S3', 'oldFee')] }), /^S3 1 hit\(s\), \d+ file\(s\) searched, 0 new$[^]*^ {2}C1 confirmed$/m); assert.match(await t.add({ sort: [sorted('a.js', 'in', 'conf', { text: 'freeLimit' })] }), /^sorted 1 as in: a\.js$/m)
    // The second search meets the line in a later version, under another number.
    await t.add({ scans: [search('S4', 'apiKey')] }); put(root, 'conf.js', `import x from "x"\n\n${readFileSync(join(root, 'conf.js'), 'utf8')}`); commit(root, 'an import'); assert.match(await t.add({ scans: [search('S5', /api.ey/)] }), /, 0 new$/m)
    // The first one still hears that the file changed since then, until it is added again or the file is as it was.
    const told = /^S4 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.js$/m; let out = await t.do('recheck'); assert.match(out, told); assert.doesNotMatch(out, /^S5/m); await t.add({ scans: [search('S6', /apiKe./)] }); assert.match(await t.do('recheck'), told); const now = readFileSync(join(root, 'conf.js'), 'utf8')
    put(root, 'conf.js', now.replace('import x from "x"\n\n', '')); out = await t.do('recheck'); assert.doesNotMatch(out, /^S4/m); assert.match(out, /^S5 finds its lines unchanged/m); put(root, 'conf.js', now); await t.add({ scans: [search('S4', 'apiKey')] }); assert.match(await t.do('recheck'), /^nothing changed$/m)
  })

  test('equal lines keep their own verdicts, and the one that went away is named', async () => {
    const text = `password=${v(1)}\nuser=x\npassword=${v(2)}\n`, root = project({ 'app.properties': text, 'a.js': 'function a() {\n  fee()\n}\nfunction b() {\n  run()\n  fee()\n}\n' }), scans = [search('S1', 'password'), search('S2', 'fee()')], t = await open(root)
    await t.add(notes({ scans, sort: [sorted('app.properties:1', 'out', 'guest'), sorted('app.properties:3', 'in', 'admin')] })); put(root, 'app.properties', '# a\n# b\n' + text)
    assert.match(await t.add({ scans }), /^S1 2 hit\(s\), \d+ file\(s\) searched, 0 new$/m); assert.deepEqual(list(t).filter(row => row.startsWith('app')), ['app.properties:3 out guest S1', 'app.properties:5 in admin S1'])
    put(root, 'a.js', 'function b() {\n  run()\n  fee()\n}\n'); assert.match(await t.do('recheck'), /^S2 2 -> 1 hit\(s\)\n {2}- a\.js:2 fee\(\)$/m)
  })

  test('stars that somebody wrote are not taken for a hidden value, and a real one in their place is told', async () => {
    const files = value => ({ 'app.yml': `db:\n  password: ${value}\n`, 'deploy/env.sample': `DB_USER=shop\nDB_PASSWORD=${value}\n`, 'web.config': `<add key="ApiSecret" value="${value}" />\n`, 'swap.yml': `one:\n  api_key: ${value}\n  port: 1\ntwo:\n  api_key: ${value === '****' ? v(1) : '****'}\n  port: 2\n` }), write = (root, value) => { for (const [path, text] of Object.entries(files(value))) put(root, path, text) }
    for (const isCommitted of [true, false]) {
      const root = project(isCommitted ? files('****') : {}); write(root, '****'); const scans = [search('S1', /password|secret/, { ignoreCase: true, not: ['swap.yml'] }), search('S2', 'passwd')], t = await open(root)
      await t.add(notes({ scans: [...scans, search('S3', 'port: 1')], sort: [sorted('**', 'out', 'only stars')], evidence: [{ id: 'E1', path: 'swap.yml', lines: 3, expect: 'port: 1', fact: 'f' }] })); assert.match(await t.do('recheck'), /^nothing changed$/m); write(root, v(1)); if (isCommitted) commit(root, 'real ones')
      const out = await t.do('recheck'); assert.equal(out.match(/^ {2}~ .+ \(a hidden value in it changed\)$/gm)?.length, 3); assert.match(out, /^swap\.yml holds another hidden value than before, outside E1$/m); assert.match(out, /^S3 finds its lines unchanged in 1 file\(s\) that changed around them: swap\.yml$/m); assert.match(await t.add({ scans }), /^S1 3 hit\(s\), \d+ file\(s\) searched, 3 new$/m)
    }
  })

  test('of equal lines one that went away and one that came are two, and names of their own are not mixed up', async () => {
    const one = name => `function ${name}(cart) {\n  return calcFee(cart)\n}\n`, root = project({ 'fee.js': one('memberFee') + one('guestFee'), 'list.txt': 'a\nlimit 5000\nb\nlimit 5000\n' }), scans = [search('S1', 'calcFee('), search('S2', 'limit 5000')], t = await open(root)
    await t.add(notes({ scans, sort: [sorted('fee.js:2', 'in', 'members'), sorted('fee.js:5', 'in', 'guests'), sorted('list.txt:2', 'in', 'a'), sorted('list.txt:4', 'in', 'b')] })); put(root, 'fee.js', one('guestFee') + one('giftFee')); put(root, 'list.txt', 'b\nlimit 5000\n')
    const out = await t.do('recheck'); assert.match(out, /^S1 2 -> 2 hit\(s\)\n {2}\+ fee\.js:5 return calcFee\(cart\)\n {2}- fee\.js:2 return calcFee\(cart\)$/m); assert.match(out, /^S2 2 -> 1 hit\(s\)$/m)
    const added = await t.add({ scans }); assert.match(added, /^S1 2 hit\(s\), \d+ file\(s\) searched, 1 new\nS2 1 hit\(s\), \d+ file\(s\) searched, 1 new$/m); assert.deepEqual(list(t), ['fee.js:2 in guests S1', 'fee.js:5 - - S1', 'list.txt:2 - - S2'])
  })

  test('a number that stands for two lines is not sorted by, and a hidden value beside a line that was ruled out is a reason to judge again', async () => {
    const fee = 'function fee(cart) {\n  return calcFee(cart)\n}\n', conf = value => `db:\n  host: db01\n  password: ${value}\n`, root = project({ 'fee.js': fee, 'app.yml': conf(v(1)) }), t = await open(root)
    await t.add(notes({ scans: [search('S1', 'calcFee('), search('S2', 'host:')], sort: [sorted('fee.js', 'in', 'the fee'), sorted('app.yml', 'out', 'a setting')] })); put(root, 'fee.js', 'function log() {\n  logFee("start")\n}\n' + fee); put(root, 'app.yml', conf(v(2))); await t.add({ scans: [search('S3', 'logFee(')] })
    await t.reject(/sort\[0\]: this number stands for two lines, because the file changed between S1 and S3\. Add the older search again, and then sort/, { sort: [sorted('fee.js:2', 'out', 'only a log')] }); assert.match(await t.add({ scans: [search('S1', 'calcFee('), search('S2', 'host:')], sort: [sorted('fee.js:2', 'out', 'only a log')] }), /^S1 1 hit\(s\), \d+ file\(s\) searched, 0 new\nS2 1 hit\(s\), \d+ file\(s\) searched, 1 new\nsorted 1 as out: fee\.js:2$/m)
    assert.deepEqual(list(t), ['app.yml:2 - - S2', 'fee.js:2 out only a log S3', 'fee.js:5 in the fee S1'])
  })

  test('on another machine a line keeps its verdict as well, whichever search meets it again', async () => {
    const root = project({ 'conf.js': `const conf = { freeLimit: 5000, ${many(30)}, oldFee: 1 }\n`, 'app.yml': yml(v(1)) }), scans = [search('S1', 'freeLimit'), search('S2', 'password')], t = await open(root); await t.add(notes({ scans, sort: [sorted('**', 'in', 'L')] })); handOn(t)
    for (const path of ['conf.js', 'app.yml']) put(root, path, (path === 'conf.js' ? '// new\n' : '# new\n') + readFileSync(join(root, path), 'utf8')); assert.match(await t.add({ scans: [search('S3', 'oldFee'), search('S4', /pass.ord/)] }), /^S3 1 hit\(s\), \d+ file\(s\) searched, 0 new\nS4 1 hit\(s\), \d+ file\(s\) searched, 0 new$/m)
    assert.deepEqual(list(t), ['app.yml:4 in L S2,S4', 'conf.js:2 in L S1,S3']); assert.match(await t.add({ scans }), /^S1 1 hit\(s\), \d+ file\(s\) searched, 0 new\nS2 1 hit\(s\), \d+ file\(s\) searched, 0 new$/m); assert.equal(list(t).filter(row => / in L /.test(row)).length, 2)
  })

  test('three dots at the end of a line are a part of it', async () => {
    const root = project({ 'ja.yml': 'loading: 送料を計算しています…\n' }), t = await open(root); await t.add(notes({ scans: [search('S1', '送料を計算')], evidence: [{ id: 'E1', path: 'ja.yml', lines: 1, expect: '送料を計算', fact: 'f' }] }))
    put(root, 'ja.yml', 'loading: 送料を計算しています。会員は無料です\n'); const out = await t.do('recheck'); assert.match(out, /^E1 changed: ja\.yml:1$/m); assert.match(out, /^ {2}\+ ja\.yml:1 .+\n {2}- ja\.yml:1 loading: 送料を計算しています…$/m)
  })

  test('a list that another program holds open does not get in the way of the next one', { skip: process.platform !== 'win32' && 'only Windows refuses to delete an open file' }, async context => {
    const root = project(), t = await open(root); await t.add(notes({ scans: [search('S1', 'FreeLimit')] })); const old = join(t.dir, t.ledger().hits)
    const holder = spawn('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', '$f = [IO.File]::Open($env:HELD, "Open", "Read", "Read"); "ready"; Start-Sleep 60'], { env: { ...process.env, HELD: old }, stdio: ['ignore', 'pipe', 'ignore'] }); context.after(() => holder.kill()); await once(holder.stdout, 'data')
    assert.match(await t.add({ scans: [search('S2', '5000')] }), /^S2 \d+ hit\(s\)/m); assert.notEqual(join(t.dir, t.ledger().hits), old); assert.match(await t.do('show'), /^Q1 /m)
  })

  test('a file that became a folder is gone, and is no link', async () => {
    const root = project({ conf: 'OnlyHere\n' }), t = await open(root); await t.add(notes({ scans: [search('S1', 'OnlyHere')] }))
    rmSync(join(root, 'conf')); put(root, 'conf/new.txt', 'OnlyHere\n'); const out = await t.do('recheck'); assert.match(out, /^S1 1 -> 1 hit\(s\)\n {2}\+ conf\/new\.txt:1 OnlyHere\n {2}- conf:1 OnlyHere$/m); assert.ok(!/link/.test(out))
  })
})
