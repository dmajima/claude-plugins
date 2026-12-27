// What was hidden once stays hidden, and nothing else does. The values are made up here.
import assert from 'node:assert/strict'
import { existsSync, mkdtempSync, readdirSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { cover, cutOut, hiddenRanges, mask, recallPart, secretsIn } from '../../../../distributions/claude-code/investigation/scripts/ledger/mask.mjs'
import { openMemory } from '../../../../distributions/claude-code/investigation/scripts/ledger/memory.mjs'
import { isApart, placesOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/spans.mjs'
import { acrossChanges, between, contextsOf, linesOfChange, stayHidden } from '../../../../distributions/claude-code/investigation/scripts/ledger/veil.mjs'
import { inTime, worked } from '../../support/clock.mjs'
import { commit, concurrency, git, handOn, open, project, put, sandbox } from './helper.mjs'

const v = n => ['s3cr', 'etValue', n].join(''), pass = ['correcthorse', 'batterystaple'].join('')
const Q = [{ id: 'Q1', type: 'explain', text: 'q' }], notes = more => ({ title: 't', request: 'r', questions: Q, ...more }), env = '.' + 'env', ignore = { '.gitignore': `/.agent/.local/\n/${env}\n` }
// Remember what a line hides. `tied` is the line with only those values hidden that belong to a name.
const learn = (memory, path, raw, shown, tied = shown) => { const at = line => line === raw ? [] : hiddenRanges(raw, line) ?? []; memory.learn(path, raw, at(shown), at(tied)) }
const all = t => { const ledger = t.ledger(); return JSON.stringify(ledger) + (ledger.hits ? readFileSync(join(t.dir, ledger.hits), 'utf8') : '') }, memoryOf = t => join(t.dir, '..', '.fingerprints', t.task + '.json')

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

test('between the same words stands a value again, to its quotation mark, to the end of the word or to the end of the line', () => {
  const of = (line, row) => between(contextsOf([line].flat()))(row).map(([from, to]) => row.slice(from, to))
  for (const [line, row, ...values] of [['use("****", 5)', `let a = use("${v(1)}", 6)`, v(1)], ['use("****", 5)', `use("${v(1)}", 5) + use("${v(2)}", 7)`, v(1), v(2)], ['key ****', `my key ${v(1)}`, v(1)], ['key ****', `key ${v(1)} # ours`, `${v(1)} # ours`], ['use("****…', `use("${v(1)}", 6)`, v(1)], ['…se(****)', `use(${v(1)}, 6)`, `${v(1)}, 6`], ['make(****)', `make(${v(1)}; go`, v(1)], ['key: ****', `key: "${v(1)}" // x`, `"${v(1)}" // x`], ['key: ****', `key: "${v(1)}"`, v(1)], ['key: ****,', `key: '${v(1)}'`, v(1)],
    ['key a5 = "****"', `key a6 = "${v(1)}"`, v(1)], [['fn(****, 5)', 'send("****")'], `fn(${v(1)}, send("${v(2)}"))`, v(1), v(2)], ['use("****", 5)', `use("${pass}", 5)`, pass], ['"****",', `"${v(1)}",`], ['a ****', `a ${v(1)}`], ['use("****", 5)', 'use("${KEY_1}", 5)'], ['use("****", 5)', 'use("sesame", 5)'], ['use("****", 5)', `other("${v(1)}", 5)`]]) assert.deepEqual(of(line, row), values, `${line} | ${row}`)
  assert.deepEqual(between(contextsOf(['nothing here']))(`nothing ${v(1)}`), [])
})

test('a value is known again wherever it stands, and so is its line, but no word that merely stood beside a name', () => {
  const memory = openMemory(), shown = text => cover(text, memory.spans(text))
  learn(memory, 'a.yml', `  password: ${v(1)};`, '  password: ****'); assert.equal(shown(`dump db01 ${v(1)} --fast\nhttps://app:${v(1)}@db ${v(2)}\n${v(1)}${v(1)}`), `dump db01 **** --fast\nhttps://app:****@db ${v(2)}\n****`)
  // A plain word says too little to be hidden everywhere. Its own line is another matter, at any place.
  learn(memory, 'users.csv', 'bob,maplegate', 'bob,****'); assert.equal(shown('x\n  bob,maplegate\nmaplegate street\nbob,maplegate,1'), 'x\n  bob,****\nmaplegate street\nbob,maplegate,1')
  const row = 'dump --password="$P" --charset=utf8mb4', mixture = ['Ab1Cd2', 'Ef3Gh4'].join(''); learn(memory, 'b.sh', row, row.replace('utf8mb4', '****'), row); assert.equal(shown(`${row}\nCHARSET=utf8mb4`), 'dump --password="$P" --charset=****\nCHARSET=utf8mb4')
  learn(memory, 'c.sh', `${row} ${mixture}`, `${row} ****`, `${row} ${mixture}`); assert.equal(shown(`go ${mixture}`), 'go ****')
  // Of an environment file only the secrets count, and none of its lines. What is shown in full teaches nothing.
  learn(memory, 'settings.env', 'MODE=blue-green-deploy', 'MODE=****'); learn(memory, 'settings.env', `API_KEY=${v(3)}`, 'API_KEY=****'); learn(memory, 'd', `open ${v(4)}`, `open ${v(4)}`); assert.equal(shown(`MODE=blue-green-deploy ${v(3)} ${v(4)}`), `MODE=blue-green-deploy **** ${v(4)}`)
  // A remark behind the value, an address around it, and a value with a sign that ends it
  for (const [n, text] of [[5, `${v(5)} # ours`], [6, `postgres://app:${v(6)}@db/shop`], [7, `${v(7)},`]]) { learn(memory, 'e.yml', `url: ${text}`, 'url: ****'); assert.ok(!shown(`go ${v(n)}!`).includes(v(n)), text) }
  // The words of a longer value count for themselves: neither a plain one nor a variable is a secret.
  learn(memory, 'f.yml', `password: sunflower ${v(8)}`, 'password: ****'); learn(memory, 'g.yml', `password: \${SOME_LONG_VALUE_1} ${v(9)}`, 'password: ****'); assert.equal(shown('sunflower oil, ${SOME_LONG_VALUE_1}'), 'sunflower oil, ${SOME_LONG_VALUE_1}')
  // A line of the settings is no secret either, and neither are stars that somebody wrote, or two lines that do not belong together.
  assert.equal(shown('MODE=blue-green-deploy'), 'MODE=blue-green-deploy'); const none = openMemory(); learn(none, 'a.md', 'Price: **** yen', 'Price: **** yen'); learn(none, 'a.md', 'one', 'two ****'); assert.ok(!none.isDirty)
})

test('the file keeps fingerprints only, which say nothing without their key', () => {
  const memory = openMemory(); assert.ok(memory.isEmpty && !memory.isDirty); learn(memory, 'a.yml', `password: ${v(1)}`, 'password: ****'); learn(memory, 'a.yml', `password: ${pass}`, 'password: ****'); learn(memory, 'users.csv', 'bob,maplegate', 'bob,****'); const seal = memory.seal('a line'), text = JSON.stringify(memory)
  assert.ok(!/s3cret|Value1|correcthorse|password|maple|bob/.test(text)); assert.deepEqual([...memory.fresh.keys()], [v(1), pass]); assert.ok(!memory.isEmpty && memory.isDirty)
  const again = openMemory(JSON.parse(text)), other = openMemory(); assert.equal(mask(`go ${v(1)} ${pass}`, { known: again }), 'go **** ****'); assert.deepEqual([v(1), 'bob,maplegate', 'maplegate'].map(row => mask(row, { known: again })), ['****', 'bob,****', 'maplegate']); assert.deepEqual([again.isDirty, again.isEmpty, again.fresh.size], [false, false, 0]); learn(again, 'b', `x ${v(1)}`, 'x ****'); assert.equal(again.fresh.size, 0); assert.ok(again.isDirty)
  assert.deepEqual([again.isSame(seal, 'a line'), again.isSame(seal, 'another'), other.isSame(seal, 'a line'), again.isSame(undefined, 'a line'), again.isMine(undefined)], [true, false, undefined, undefined, false]); assert.equal(other.spans(v(1)).length, 0)
  learn(other, 'a.yml', `password: ${v(1)}`, 'password: ****'); assert.notDeepEqual(JSON.parse(JSON.stringify(other)).values, JSON.parse(text).values)
})

test('many known words are looked for at once, the weak ones only where they stand alone', () => {
  for (const more of [0, 30]) {
    const words = new Map([...Array.from({ length: more }, (_, i) => [`other${i}word`, i % 2 === 0]), ['maple-rain', true], ['k3y7', false], ['k3y7m2q9', false], ['elm-7x', true], ['elm', false]]), of = text => placesOf(words, text).map(place => text.slice(...place))
    assert.deepEqual([of('go maple-rain now'), of('go maple-rains'), of('xmaple-rain'), of('"maple-rain"'), of('xk3y7s'), of('')], [['maple-rain'], [], [], ['maple-rain'], ['k3y7'], []]); assert.ok(of('xk3y7m2q9s').includes('k3y7m2q9')); assert.deepEqual([of('elm-7xs'), of('elm-7x').includes('elm-7x')], [['elm'], true]); assert.equal(cover('xk3y7m2q9s', placesOf(words, 'xk3y7m2q9s')), 'x****s')
  }
  // Signs at the ends part a word from what stands beside it.
  assert.deepEqual([isApart('a-b-c', 1, 4), isApart('ab-c', 1, 4), isApart('a-bc', 1, 3), isApart('ab', 0, 2)], [true, false, false, true])
  const list = ['k3y7', 'maple']; assert.deepEqual(placesOf(list, 'xk3y7 maples'), [[1, 5], [6, 11]])
})

test('every place of a value is found, and no other one', () => {
  let seed = 7; const random = n => { seed = (seed * 48271) % 2147483647; return seed % n }, pick = list => list[random(list.length)], word = (size, signs = 'abcXYZ019-_=/+.') => Array.from({ length: size }, () => pick([...signs])).join('')
  let met = 0
  for (let round = 0; round < 60; round++) {
    const values = Array.from({ length: 1 + random(12) }, (_, i) => `k${i}Q` + word(6 + random(14)) + '7z'), memory = openMemory(); for (const value of values) learn(memory, 'a', 'key: ' + value, 'key: ****')
    const kept = [...memory.fresh], text = Array.from({ length: 40 }, () => pick([word(random(9), 'abZ019-日ｶ\u{1F600}é'), ' ', '\n', pick(values), pick(values).slice(1), pick(values).slice(0, -1)])).join(''), places = kept.flatMap(([value, isWeak]) => { const found = []; for (let at = text.indexOf(value); at >= 0; at = text.indexOf(value, at + 1)) if (!isWeak || isApart(text, at, at + value.length)) found.push(`${at} ${at + value.length}`); return found })
    met += places.length; assert.deepEqual([...new Set(memory.spans(text).map(place => place.join(' ')))].sort(), [...new Set(places)].sort())
  }
  assert.ok(met > 300, String(met))
  // Many values of many lengths in a long text
  const memory = openMemory(); for (let i = 0; i < 300; i++) learn(memory, 'a', `key: ${v(i)}${'x'.repeat(i % 20)}`, 'key: ****'); const long = 'const fee = (total, member) => member ? 0 : 550\n'.repeat(40000), started = worked(); assert.equal(memory.spans(long + v(120)).length, 1); inTime(started, 15000)
})

test('of an environment file only the secrets are kept, although all of it is hidden', () => {
  const text = `AWS_REGION=ap-northeast-1\nAPI_BASE_URL=https://api.example.com/v1\nAPI_KEY=${v(1)}\nDATABASE_URL=postgres://app:${v(2)}@db/shop\n# OLD_TOKEN="${v(3)}"\nLIMIT=5000`
  assert.deepEqual([...secretsIn(text.split('\n')).keys()].sort(), [v(1), v(2), v(3)])
  // Under any name a long mixture is one, also at the end of an address. A word, a variable and what is only half of a mixture are none.
  const mixture = ['Ab1Cd2', 'Ef3Gh4'].join(''), of = row => [...secretsIn([row]).keys()]
  for (const row of ['BUILD=' + mixture, 'HOOK=https://x.example/' + mixture, `postgres://app:${mixture}@db/x`, `export API_KEY="${mixture}" # x`, `API_KEY=${mixture} # x`]) assert.deepEqual(of(row), [mixture], row)
  for (const row of ['BUILD=' + mixture.slice(3), 'BUILD=' + mixture.toLowerCase(), 'BUILD=' + mixture.toUpperCase(), 'BUILD=AbCdEfGhIjKlMnOp', 'API_KEY=opensesame', 'API_KEY=${KEY_1234567890}']) assert.deepEqual(of(row), [], row)
})

test('two versions of a file hide the same, and an ordinary line stays readable', () => {
  const file = (rows, shown) => ({ rows, shown: [...shown], ranges: rows.map((row, i) => row === shown[i] ? [] : hiddenRanges(row, shown[i])), values() { return this.rows.flatMap((row, i) => row === this.shown[i] ? [] : [v(1), v(2), 'sesame'].filter(value => row.includes(value) && !this.shown[i].includes(value))) }, cover(i, more) { const old = this.shown[i]; for (const [from, to] of more.toSorted((a, b) => b[0] - a[0])) this.shown[i] = this.shown[i].length === this.rows[i].length ? this.rows[i].slice(0, from) + '****' + this.rows[i].slice(to) : this.shown[i]; return this.shown[i] !== old } })
  const stars = '/********/', before = file([`- ${v(1)}`, '- sesame', 'open("sesame")', stars], ['- ****', '- ****', 'open("sesame")', stars]), now = file([`go ${v(1)}`, '- sesame', 'sesame oil', "'sesame'", stars], [`go ${v(1)}`, '- sesame', 'sesame oil', "'sesame'", stars]); stayHidden(before, now)
  assert.deepEqual([before.shown, now.shown], [['- ****', '- ****', 'open("****")', stars], ['go ****', '- ****', 'sesame oil', "'****'", stars]])
  const alone = file([`go ${v(1)}`, `x ${v(1)}`], ['go ****', `x ${v(1)}`]); stayHidden(null, alone); assert.deepEqual(alone.shown, ['go ****', 'x ****'])
  // Across a change the same words lead to a value on the other side. Stars of the file itself lead nowhere.
  const a = file([`use("${v(1)}", 5)`, 'Price: ****', `go ${v(1)}`], [`use("${v(1)}", 5)`, 'Price: ****', `go ${v(1)}`]), b = file([`use("${v(2)}", 5)`, 'Price: offer-2026x', `go ${v(1)}`], ['use("****", 5)', 'Price: offer-2026x', `go ${v(1)}`]); acrossChanges(a, b, [[0, 2, 0, 2]])
  assert.deepEqual([a.shown, b.shown], [['use("****", 5)', 'Price: ****', 'go ****'], ['use("****", 5)', 'Price: offer-2026x', 'go ****']])
})

describe('hidden values and the commands', { concurrency }, () => {
  test('what a quotation has hidden stays hidden without a commit, without the settings, and after the line was moved, changed or taken away', async context => {
    const plain = realpathSync(mkdtempSync(join(tmpdir(), 'inv-plain-'))); context.after(() => rmSync(plain, { recursive: true, force: true, maxRetries: 10 }))
    const word = ['Maple', 'gate77'].join(''), text = `use("${v(1)}", 5)\n- ${word}\nopen("zone12")\nopen("${v(2)}")\n`
    for (const root of [project({ ...ignore, 'a.js': `// old\n${text}` }), project(ignore), plain]) {
      put(root, env, `API_KEY=${v(1)}\nLIST_SECRET=${word}\nOPEN_TOKEN=${v(2)}\n`); put(root, 'a.js', text); const t = await open(root), look = async () => { const out = await t.do('history', '--since', 'E1') + await t.do('recheck') + await t.do('show') + all(t); for (const value of [v(1), v(2), word]) assert.ok(!out.includes(value), value); return out }
      await t.add(notes({ evidence: [{ id: 'E1', path: 'a.js', lines: '1-4', expect: 'zone12', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'open(' }] })); assert.equal(t.ledger().evidence[0].excerpt, 'use("****", 5)\n- ****\nopen("zone12")\nopen("****")'); rmSync(join(root, env))
      assert.match(await look(), /open\("zone12"\)/); put(root, 'a.js', 'x()\n'.repeat(50) + text); await look(); put(root, 'a.js', `x()\n${text.replace(', 5', ', 6').replace('- ', '* ')}`); await look(); put(root, 'a.js', 'use(process.env.API_KEY, 5)\n'); put(root, 'b.sh', `run ${v(2)} ${word}\n`)
      await look(); await t.add({ evidence: [{ id: 'E2', path: 'b.sh', lines: 1, expect: 'run', fact: 'f' }] }); assert.match(await look(), /run \*{4} \*{4}/)
    }
  })

  test('the lines close to a quotation, which the ledger keeps as well, stay hidden', async () => {
    const root = project(ignore); put(root, env, [1, 2, 3, 4].map(n => `KEY_${n}=${v(n)}\n`).join('')); put(root, 'a.js', [`use("${v(4)}")`, `use("${v(1)}")`, 'a()', 'b()', 'fee(5000)', 'c()', 'd()', `use("${v(2)}")`, `use("${v(3)}")`].join('\n') + '\n')
    const t = await open(root); await t.add(notes({ evidence: [{ id: 'E1', path: 'a.js', lines: 5, expect: '5000', fact: 'f' }] })); rmSync(join(root, env)); const out = await t.do('history', '--since', 'E1'); assert.deepEqual([1, 2, 3, 4].map(n => out.includes(v(n))), [false, false, true, true]); assert.ok(!all(t).includes(v(1)))
  })

  test('a value stays known however often its line is searched again, and when its version or its repository is gone', async () => {
    const yml = n => `db:\n  password: ${v(n)}\n`, api = project({ 'conf.yml': yml(3) }), root = project({ 'conf.yml': yml(1), 'backup.sh': `dump db01 ${v(1)} ${v(2)} ${v(3)} --fast\n` }), t = await open(root), scans = [{ id: 'S1', q: 'Q1', find: 'password' }], look = async () => (await t.do('history', '--commit', git(root, 'rev-list', '--max-parents=0', 'HEAD'), '--path', 'backup.sh')).match(/^\+dump.+$/m)[0]
    await t.add(notes({ repos: [{ name: 'api', root: api }], scans: [...scans, { id: 'S9', q: 'Q1', repo: 'api', find: 'password' }] })); assert.equal(await look(), `+dump db01 **** ${v(2)} **** --fast`)
    // Another line in front, another search, another password under the same search
    put(root, 'conf.yml', '# a\n# b\n' + yml(1)); commit(root, 'remarks'); await t.add({ scans: [{ id: 'S2', q: 'Q1', regex: 'pass.ord' }] }); assert.equal(await look(), `+dump db01 **** ${v(2)} **** --fast`)
    put(root, 'conf.yml', yml(2)); commit(root, 'another password'); await t.add({ scans }); renameSync(api, api + '-gone'); assert.equal(await look(), '+dump db01 **** **** **** --fast'); assert.ok(!all(t).includes(v(1)))
  })

  test('the values in a long change are remembered, although only a part of it is quoted', async () => {
    const line = n => `{"pad":"${'abc '.repeat(700)}","apiKey":"${v(n)}","limit":5000,"more":"${'def '.repeat(700)}"}\n`, root = project({ 'conf.json': line(1) }); put(root, 'conf.json', line(2)); const sha = commit(root, 'another key'), t = await open(root)
    await t.add(notes({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf.json', expect: 'limit', fact: 'f' }] })); assert.match(t.ledger().evidence[0].excerpt, /"apiKey":"\*{4}"/); put(root, 'go.sh', `run ${v(1)} ${v(2)}\n`); await t.add({ scans: [{ id: 'S1', q: 'Q1', find: 'run ' }] }); assert.ok(!all(t).includes(v(1)) && !all(t).includes(v(2)))
  })

  test('a word that stands beside the name of a secret can be written and quoted, and is hidden only in that line', async () => {
    const line = 'mysqldump -h db --password="$DB_PASSWORD" --label=dump7c9f1ab2 --default-character-set=utf8mb4 shop', root = project({ 'dump.sh': line + '\n', 'schema.sql': 'create table dump7c9f1ab2 (b int) CHARSET=utf8mb4;\n' }), t = await open(root)
    await t.add(notes({ scans: [{ id: 'S1', q: 'Q1', find: 'DB_PASSWORD' }] })); assert.ok(all(t).includes('--label=**** --default-character-set=utf8mb4'))
    await t.add({ evidence: [{ id: 'E1', path: 'schema.sql', lines: 1, expect: 'utf8mb4', fact: 'dump7c9f1ab2 uses utf8mb4' }], claims: [{ id: 'C1', q: 'Q1', text: 'The table dump7c9f1ab2 uses utf8mb4', supports: ['E1'] }] }); assert.equal(t.ledger().evidence[0].excerpt, 'create table dump7c9f1ab2 (b int) CHARSET=utf8mb4;')
  })

  test('what was recorded before anybody knew better is hidden as well, in the same request and in earlier ones', async () => {
    const root = project({ 'a/backup.sh': `dump db01 ${v(1)} --fast\n`, 'conf.yml': `password: ${v(1)}\n`, 'b.sh': `run ${v(2)}\n` }), t = await open(root), quote = (id, path, expect) => ({ id, path, lines: 1, expect, fact: 'f' })
    assert.match(await t.add(notes({ evidence: [quote('E1', 'a/backup.sh', 'dump'), quote('E2', 'conf.yml', 'password')], scans: [{ id: 'S1', q: 'Q1', find: 'dump' }] })), /^a value that is hidden now also stood in E1, and is hidden there as well$/m); assert.ok(!all(t).includes(v(1))); assert.equal(t.ledger().evidence[0].excerpt, 'dump db01 **** --fast'); assert.match(await t.do('recheck'), /^nothing changed$/m)
    // A sentence, a search and a draft for outside that were written before
    await t.add({ evidence: [quote('E3', 'b.sh', 'run')], scans: [{ id: 'S2', q: 'Q1', find: v(2) }], questions: [{ id: 'Q1', answer: 'C1', plain: `It goes to ${v(2)}` }], claims: [{ id: 'C1', q: 'Q1', text: `It goes to ${v(2)}`, supports: ['E3'] }] }); assert.ok(all(t).includes(v(2)))
    put(root, 'late.yml', `password: ${v(2)}\n`); assert.match(await t.add({ evidence: [quote('E4', 'late.yml', 'password')] }), /^a value that is hidden now also stood in Q1, C1, E3, S2, and is hidden there as well\. It still stands in workspace\/n\d+\.json\. Make a report again, and take it out of the other files$/m); assert.ok(!all(t).includes(v(2)))
    put(root, 'b.sh', `run ${v(4)}\n`); assert.match(await t.do('recheck'), /^E3 changed: b\.sh:1 \(a hidden value changed\)$/m); put(root, 'b.sh', `run ${v(2)}\n`); assert.doesNotMatch(await t.do('recheck'), /^E3/m)
    assert.match(await t.do('recheck'), /^S2 failed: its words held a value that is hidden by now, so they are gone\. Search for the name of its key under a new ID$/m);
    const u = await open(root), answer = { questions: [{ ...Q[0], answer: 'C1', plain: `It runs with ${v(2)}` }], claims: [{ id: 'C1', q: 'Q1', text: 'It runs', supports: ['E3'] }], gaps: [{ q: 'Q1', text: 'Not reviewed', needs: 'a review', effect: 'It may be another one' }] }; await u.add(notes({ ...answer, evidence: [quote('E3', 'b.sh', 'run')] })); await u.do('report', '--for', 'external'); assert.ok(u.read('report-external.md').includes(v(2)))
    await u.add({ evidence: [quote('E4', 'late.yml', 'password')] }); await u.do('report', '--for', 'external'); assert.ok(!u.read('report-external.md').includes(v(2)))
    // The settings of today are asked at every way out, whatever the ledger holds.
    await t.add({ claims: [{ id: 'C2', q: 'Q1', text: `Later it goes to ${v(5)}`, supports: ['E3'] }] }); put(root, env, `API_KEY=${v(5)}\n`); const out = await t.do('show') + await t.do('recheck') + await t.do('brief', '--for', 'claim-refuter', '--targets', 'C2'); assert.ok(!out.includes(v(5))); await t.do('report'); assert.ok(!t.read('report.md').includes(v(5))); assert.ok(!t.read('workspace/brief-B1.md').includes(v(5)))
    // The next request, whatever it is about, takes it out of the ledger as well, and then it stays known without the settings.
    assert.match(out, /^a value that is hidden now also stood in C2, and is hidden there as well\. It still stands in workspace\/n\d+\.json\. Make a report again, and take it out of the other files$/m); await t.add({ next: [{ text: 'Ask the owner' }] }); assert.ok(!all(t).includes(v(5))); rmSync(join(root, env)); await t.reject(/claims\[0\]\.text: looks like a secret value/, { claims: [{ id: 'C3', q: 'Q1', text: `Now ${v(5)}`, supports: ['E3'] }] })
  })

  test('the fingerprints lie beside the task folders, go on to a follow-up, and are missed where they are not', async () => {
    const root = project({ 'conf.yml': `password: ${v(1)}\n`, 'b.sh': `go ${v(1)}\n` }), t = await open(root); assert.ok(!existsSync(memoryOf(t))); await t.add(notes({ evidence: [{ id: 'E1', path: 'conf.yml', lines: 1, expect: 'password', fact: 'f' }] }))
    const none = await open(root); await none.add(notes({ evidence: [{ id: 'E1', path: 'docs/spec.md', lines: 1, expect: 'free', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'free' }] })); await none.do('recheck'); await none.do('report'); assert.ok(!existsSync(memoryOf(none)))
    assert.ok(!readFileSync(memoryOf(t), 'utf8').includes(v(1))); assert.ok(!readdirSync(t.dir, { recursive: true }).some(name => /fingerprint/.test(name))); rmSync(join(root, 'conf.yml')); const later = await open(root, '--previous', t.task); assert.match(await later.do('history', '--commit', 'HEAD', '--path', 'b.sh'), /^\+go \*{4}$/m)
    writeFileSync(memoryOf(t), '{'); await t.refuse(/\.json cannot be read\. It tells what must stay hidden\. Restore it, or delete it when it is lost for good/, 'show'); handOn(t); const missed = /^what this ledger has hidden is remembered only where it was recorded \(\.agent\/\.local\/work\/\.fingerprints\/ there\)\./m; for (const operation of ['show', 'recheck']) assert.match(await t.do(operation), missed)
    // What is recorded here from now on is remembered here. The rest is still missed.
    put(root, 'here.yml', `password: ${v(6)}\n`); await t.add({ evidence: [{ id: 'E2', path: 'here.yml', lines: 1, expect: 'password', fact: 'f' }] }); assert.match(await t.do('show'), missed); assert.equal(t.ledger().keys.length, 2)
  })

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
    const t = await open(root); assert.match(await t.add(notes({ scans: [{ id: 'S1', q: 'Q1', find: 'password' }] })), /^S1 7 hit\(s\)/m); await t.reject(/scans\[0\]: the search words hold a value that is hidden as a secret \(users\.csv:2\)/, { scans: [{ id: 'S2', q: 'Q1', find: v(9) }] }); assert.match(await t.do('recheck'), /^nothing changed$/m); handOn(t); assert.match(await t.do('recheck'), /^S1 finds lines in 7 file\(s\) with hidden values, and nobody can tell/m)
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
