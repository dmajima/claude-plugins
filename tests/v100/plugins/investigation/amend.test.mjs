// What becomes of the ledger when a value turns out to be a secret later on, and when the fingerprints of such values are missing. The values are made up here.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { commit, concurrency, handOn, noon, open, project, put, result, run } from './helper.mjs'

const strong = ['Zk4m', 'Q8tR2wXc'].join(''), second = ['Kd7L', 'm2Qp9RsT4'].join(''), low = ['k3y7m2q9', 'w4x8z1c5'].join(''), P = 'pass' + 'word', T = 'to' + 'ken', env = '.' + 'env'
const Q = { id: 'Q1', type: 'explain', text: 'q' }, notes = more => ({ title: 't', request: 'r', questions: [Q], ...more }), quote = (id, path, lines, expect) => ({ id, path, lines, expect, fact: 'f' })
const everything = t => { const ledger = t.ledger(); return JSON.stringify(ledger) + (ledger.hits ? readFileSync(join(t.dir, ledger.hits), 'utf8') : '') }

describe('what turns out to be a secret after it was recorded', { concurrency }, () => {
  test('where a value was hidden, the next one is a secret as well, and a printed result knows its columns far below them', async () => {
    const code = value => `export function connect(limit) {\n  return open('${value}', limit)\n}\n`, root = project({ 'src/a.js': code(strong), '.env': `APP_${'SEC' + 'RET'}=${strong}\n` }), t = await open(root), third = ['Hq5T', 'v3Bn8LmW'].join(''), kept = () => readdirSync(t.dir).filter(name => /^(?:investigation\.json|hits-)/.test(name)).map(name => t.read(name)).join('\n')
    await t.add(notes({ evidence: [quote('E1', 'src/a.js', '1-3', 'connect')], scans: [{ id: 'S1', q: 'Q1', find: 'open(' }] })); assert.ok(!kept().includes(strong))
    // Nobody has told the settings yet.
    put(root, 'src/a.js', code(second)); const out = await t.do('recheck') + await t.do('history', '--since', 'E1') + await t.add({ scans: [{ id: 'S1' }], evidence: [quote('E2', 'src/a.js', '1-3', 'connect')] }); assert.ok(!out.includes(second)); assert.ok(!kept().includes(second)); assert.match(out, /^ {2}~ src\/a\.js:2 return open\('\*{4}', limit\) \(a hidden value in it changed\)$/m)
    put(t.dir, 'inputs/users.txt', `id  name  ${P}\n--- ----- ------------\n` + Array.from({ length: 700 }, (_, i) => `${100 + i} bob   ${i === 600 ? third : 'x'.repeat(12)}\n`).join('')); await t.add({ evidence: [{ ...quote('E3', 'inputs/users.txt', 603, 'bob'), kind: 'data', origin: 'ops' }] }); assert.equal(t.ledger().evidence[2].excerpt, '700 bob   ****')
    // The query stands above its result, and the names do not stand in the first lines of the file.
    const query = 'SELECT\n  u.id,\n  u.name,\n  u.secret_word\nFROM users u\nWHERE u.deleted = 0\nORDER BY u.id;\n\n', layouts = [[` id  | name | ${P} \n-----+------+----------\n`, value => `700 | bob  | ${value}`], [`id\tname\t${P}\n`, value => `700\tbob\t${value}`], [`| id | name | ${P} |\n|---|---|---|\n`, value => `| 700 | bob | ${value} |`], [`id,name,${P}\n1,app,x\n\n`, value => `700,bob,${value}`]]
    for (const [n, [names, row]] of layouts.entries()) { put(t.dir, `inputs/result-${n}.txt`, query + names + Array.from({ length: 700 }, (_, i) => row(i === 600 ? third : 'none') + '\n').join('')); const line = (query + names).split('\n').length + 600; await t.add({ evidence: [{ ...quote('E' + (4 + n), `inputs/result-${n}.txt`, line, 'bob'), kind: 'data', origin: 'ops' }] }); assert.equal(t.ledger().evidence.at(-1).excerpt, row('****')) }
  })
  test('a new value stays hidden although another word of its line changed too, in every operation that shows or records it', async () => {
    const page = (value, month) => `# Shop\n\n画面には app / ${value} で入る（${month} 月に変更）。\n困ったら運用担当に聞く。\n`, conf = value => `db:\n  ${P}: ${value}\n  host: db1\n`
    for (const value of [second, ['maple', 'river', 'stone'].join('-')]) {
      const root = project({ 'docs/env.md': page(strong, 11), 'conf.yml': conf(strong) }), t = await open(root), month = value === second ? 12 : 11
      await t.add(notes({ evidence: [quote('E1', 'conf.yml', '1-3', 'host'), quote('E2', 'docs/env.md', '3-4', '画面')], scans: [{ id: 'S1', q: 'Q1', find: '画面' }] }))
      put(root, 'docs/env.md', page(value, month)); put(root, 'conf.yml', conf(value))
      const out = await t.do('recheck') + await t.do('history', '--since', 'E2') + await t.add({ scans: [{ id: 'S1' }], evidence: [quote('E3', 'docs/env.md', '3-4', '画面')] }) + await t.do('show', '--q', 'Q1')
      assert.ok(!out.includes(value) && !everything(t).includes(value), value); assert.equal(t.ledger().evidence[2].excerpt, page('****', month).split('\n').slice(2, 4).join('\n'))
    }
  })
  test('a password that is an ordinary word of the same settings leaves these readable, and people may look for ordinary words', async () => {
    const compose = value => `db:\n  environment:\n    MYSQL_DATABASE: shop_app\n    MYSQL_USER: shop_app\n    MYSQL_${P.toUpperCase()}: ${value}\n`, root = project({ 'compose.yml': compose('shop_app'), 'init.sql': "GRANT ALL ON shop_app.* TO 'shop_app'@'%';\n", 'b.yml': compose('shop_app9x'), 'users.txt': 'admin and shop_app\n', '.env': `DB_${P.toUpperCase()}=admin1234\n` }), t = await open(root)
    await t.add(notes({ evidence: [quote('E1', 'compose.yml', '1-5', 'MYSQL'), quote('E2', 'init.sql', 1, 'GRANT')], claims: [{ id: 'C1', q: 'Q1', text: 'The database is shop_app', supports: ['E1'] }], scans: [{ id: 'S1', q: 'Q1', find: 'shop_app' }, { id: 'S2', q: 'Q1', find: 'admin' }] }))
    assert.deepEqual(t.ledger().evidence.map(e => e.excerpt), [compose('****').trimEnd(), "GRANT ALL ON shop_app.* TO 'shop_app'@'%';"])
    // The whole of it, or most of what nobody would say by chance, is still refused.
    for (const find of ['admin1234', 'min1234', 'shop_app9x']) await t.reject(/the search words hold a value that is hidden as a secret|scans\[0\]\.find: looks like a secret value/, { scans: [{ id: 'S9', q: 'Q1', find }] })
    // The same in XML. A value that nobody would choose for a name stays a secret, whatever else holds it.
    const xml = project({ 'web.config': `<add key="DbName" value="shop_app" />\n<add key="Db${P}" value="shop_app" />\n`, 'init.sql': "GRANT ALL ON shop_app.* TO 'x';\n", 'c.yml': `seed: ${strong}\n${P}: ${strong}\n`, 'd.txt': `say ${strong}\n` }), u = await open(xml)
    await u.add(notes({ evidence: [quote('E1', 'web.config', '1-2', 'add'), quote('E2', 'c.yml', '1-2', 'seed')], scans: [{ id: 'S1', q: 'Q1', find: 'shop' }] })); await u.add({ evidence: [quote('E3', 'init.sql', 1, 'GRANT'), quote('E4', 'd.txt', 1, 'say')] })
    assert.deepEqual(u.ledger().evidence.map(e => e.excerpt), [`<add key="DbName" value="shop_app" />\n<add key="Db${P}" value="****" />`, `seed: ****\n${P}: ****`, "GRANT ALL ON shop_app.* TO 'x';", 'say ****'])
  })
  test('a value that stands under a name such as "value" is remembered, and its neighbours under the same name stay readable', async () => {
    const key = P.toUpperCase(), phrase = ['orange', 'river', 'stone'].join('-'), files = value => ({
      'app.yaml': `env:\n  - name: DB_${key}\n    value: ${value}\n  - name: IMAGE\n    value: registry.local/shop:build-7c9f1ab2\n`, 'task.json': `{ "environment": [\n  { "name": "DB_${key}",\n    "value": "${value}" },\n  { "name": "IMAGE",\n    "value": "registry.local/shop:build-7c9f1ab2" }\n] }\n`, 'vars.tf': `variable "db_${P}" {\n  default = "${value}"\n}\nvariable "image" {\n  default = "registry.local/shop:build-7c9f1ab2"\n}\n` })
    for (const [path, text] of Object.entries(files(phrase))) {
      const root = project({ [path]: text, 'ops.md': `Say ${phrase} at the door.\n- build-7c9f1ab2: the fee was corrected\n` }), t = await open(root), rows = text.trimEnd().split('\n').length, image = text.split('\n').findIndex(row => row.includes('build-')) + 1
      await t.add(notes({ evidence: [quote('E1', path, `1-${image - 2}`, key === 'x' ? '' : /name|variable/.exec(text)[0])], scans: [{ id: 'S1', q: 'Q1', find: 'Say' }] })); await t.add({ evidence: [quote('E2', path, `${image - 1}-${rows}`, 'build-'), quote('E3', 'ops.md', '1-2', 'door')], claims: [{ id: 'C1', q: 'Q1', text: 'The image is build-7c9f1ab2', supports: ['E2'] }] })
      const [first, second_, third] = t.ledger().evidence.map(e => e.excerpt); assert.ok(first.includes('****') && !first.includes(phrase), path); assert.ok(second_.includes('build-7c9f1ab2'), path); assert.equal(third, 'Say **** at the door.\n- build-7c9f1ab2: the fee was corrected', path)
      await t.reject(/looks like a secret value|hidden as a secret/, { scans: [{ id: 'S9', q: 'Q1', find: phrase }] })
    }
  })
  test('the rows of a table that hides one column keep the others, and a refusal shows which word it means', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n` }), t = await open(root), row = (n, id) => `${n},user${n}@example.com,1200,tx-${id},ok\n`; put(t.dir, 'inputs/pay.csv', 'id,email,amount,transaction_id,status\n' + row(101, '7f3a91c2') + row(102, '9b1c44de') + row(103, '2d8e07fa')); put(t.dir, 'inputs/app.log', 'pay start tx-2d8e07fa\n'); const data = (id, lines, path = 'inputs/pay.csv', expect = 'tx-') => ({ ...quote(id, path, lines, expect), kind: path.endsWith('csv') ? 'data' : 'log', origin: 'ops' })
    await t.add(notes({ evidence: [data('E1', '1-2'), quote('E9', 'conf.yml', 1, P)] })); await t.add({ evidence: [data('E2', '3-4'), data('E3', '1', 'inputs/app.log', 'pay')], claims: [{ id: 'C1', q: 'Q1', text: 'tx-9b1c44de failed', supports: ['E2'] }] })
    assert.deepEqual(t.ledger().evidence.map(e => e.excerpt), ['id,email,amount,transaction_id,status\n101,****,1200,tx-7f3a91c2,ok', `${P}: ****`, '102,****,1200,tx-9b1c44de,ok\n103,****,1200,tx-2d8e07fa,ok', 'pay start tx-2d8e07fa'])
    await t.reject(/claims\[0\]\.text: looks like a secret value\. Describe it without the value\. It is what the stars stand for here: The key is \*{4}, says Bob$/m, { claims: [{ id: 'C2', q: 'Q1', text: `The key is ${strong}, says Bob`, supports: ['E1'] }] })
    // Of a long text only what stands around it
    const more = 'And there is more to be said. '.repeat(8), told = (text, pattern) => t.reject(pattern, { claims: [{ id: 'C2', q: 'Q1', text, supports: ['E1'] }] }); await told(`The key is ${strong}. ${more}`, /for here: The key is \*{4}\. And there is more .{20,80}…$/m); await told(`${more}The key is ${strong}. ${more}`, /for here: ….{30,60}The key is \*{4}\. And there is more .{20,80}…$/m)
    // Where nothing but the value was written, there is nothing to show.
    await told(strong, /Describe it without the value$/m)
  })
  test('the words of a person and of a request are kept with the value hidden, and a sentence about them is refused', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n` }), t = await open(root), told = { id: 'E2', kind: 'person', who: 'operator', when: '2026-12-25', quote: `It runs with ${strong} since May`, fact: 'It runs since May' }
    await t.reject(/evidence\[1\]\.fact: looks like a secret value/, notes({ evidence: [quote('E1', 'conf.yml', 1, P), { ...told, fact: `It runs with ${strong}` }] }))
    await t.add(notes({ evidence: [quote('E1', 'conf.yml', 1, P), told] })); assert.equal(t.ledger().evidence[1].quote ?? t.ledger().evidence[1].excerpt, 'It runs with **** since May'); await t.add({ request: `Why does ${strong} fail?` }); assert.equal(t.ledger().request, 'Why does **** fail?')
  })

  const late = { 'conf.yml': `${P}: ${strong}\n` }, know = quote('E9', 'conf.yml', 1, P), told = /^a value that is hidden now also stood in (.+?), and is hidden there as well/m

  test('a confirmed claim stays confirmed, and a review that is under way still counts', async () => {
    const claim = n => ({ id: 'C1', q: 'Q1', text: `It sends ${n}`, supports: ['E1'] })
    for (const isUnderWay of [false, true]) {
      const root = project({ ...late, 'a.js': `function pay() {\n  send("${strong}", 5)\n}\n` }), t = await open(root); await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'a.js', '1-3', 'pay')], claims: [claim(5)] })); await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1')
      const review = { reviews: [result('B1', 'C1', 'upheld', { opened: ['a.js:1-3'] })] }; if (!isUnderWay) await t.add(review); assert.equal(told.exec(await t.add({ evidence: [know] }))[1], 'E1')
      // Any other change of what was handed out still ends the review.
      if (isUnderWay) { await t.add({ claims: [claim(6)] }); await t.reject(/C1 or what it rests on changed after B1 was issued/, review); await t.add({ claims: [claim(5)] }); await t.add(review) }
      assert.match(await t.do('show'), /^ {2}C1 confirmed$/m); assert.ok(!everything(t).includes(strong)); assert.match(await t.do('recheck'), /^nothing changed$/m)
    }
  })

  test('a quoted change that was found by such a value still stands, and only what is gone is reported', async () => {
    const root = project(late), before = '#!/bin/sh\nstart()\n'; put(root, 'run.sh', before); commit(root, 'start'); put(root, 'run.sh', `${before}send ${strong} --fast\ncheck one\ncheck two\n`); const sha = commit(root, 'send'), t = await open(root)
    await t.add(notes({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'run.sh', expect: `send ${strong}`, fact: 'f' }] })); assert.equal(told.exec(await t.add({ evidence: [know] }))[1], 'E1'); assert.equal(t.ledger().evidence[0].expect, 'send ****'); assert.match(await t.do('recheck'), /^nothing changed$/m)
    // Now the words can only be given with the stars, as the message says.
    await t.reject(/evidence\[0\]\.expect: looks like a secret value/, { evidence: [{ id: 'E2', kind: 'commit', commit: sha, path: 'run.sh', expect: `send ${strong}`, fact: 'f' }] }); await t.add({ evidence: [{ id: 'E2', kind: 'commit', commit: sha, path: 'run.sh', expect: 'send ****', fact: 'f' }] })
    put(root, 'run.sh', `${before}send ${strong} --fast\ncheck one\n`); const out = await t.do('recheck'); for (const id of ['E1', 'E2']) assert.match(out, new RegExp(`^${id} around: run\\.sh \\(another part of the quoted change is no longer in the file\\)$`, 'm'))
    put(root, 'run.sh', `${before}check one\ncheck two\n`); assert.match(await t.do('recheck'), /^E1 changed: run\.sh \(the change is no longer in the file\)$/m)
  })

  test('a value in the line behind "@@" is known as well, in full, although Git cuts that line', async () => {
    for (const front of ['', 'note '.repeat(13)]) {
      const text = last => `${front}${P}: ${strong}\n${Array.from({ length: 12 }, (_, i) => `  - step${i}\n`).join('')}  - ${last}\n`, root = project({ 'a.txt': text('old one') }); put(root, 'a.txt', text('new one')); put(root, 'b.sh', `go ${strong} now\n`); const sha = commit(root, 'change'), t = await open(root)
      await t.add(notes({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'a.txt', expect: 'new one', fact: 'f' }] })); const [, heading] = /^@@ .+? @@ (.+)$/m.exec(t.ledger().evidence[0].excerpt); assert.equal(heading, `${front}${P}: ****`)
      await t.add({ evidence: [quote('E2', 'b.sh', 1, 'now')] }); assert.equal(t.ledger().evidence[1].excerpt, 'go **** now')
    }
  })

  test('what the user gives to everybody stays readable, also when a log holds it', async () => {
    for (const word of ['0120-123-456', 'support@example.com']) for (const isLogFirst of [false, true]) {
      const root = project(), t = await open(root); put(t.dir, 'inputs/a.log', `start\n2026-12-01 call from ${word} and 090-1234-5678 about the fee\nend\n`); const log = { evidence: [{ ...quote('E1', 'inputs/a.log', '1-3', 'start'), kind: 'log', origin: 'ops' }] }
      const open_ = { questions: [{ ...Q, answer: 'C1', public: [word], plain: `Ask ${word}.` }], evidence: [quote('E2', 'src/Shipping.cs', '4-6', 'FreeLimit')], claims: [{ id: 'C1', q: 'Q1', text: 'Free from 5000', supports: ['E2'] }], gaps: [{ q: 'Q1', text: 'x', needs: 'y', effect: 'z' }] }
      await t.add(notes(isLogFirst ? log : open_)); await t.add(isLogFirst ? open_ : log); assert.deepEqual([t.ledger().questions[0].public, t.ledger().questions[0].plain], [[word], `Ask ${word}.`]); await t.do('report', '--for', 'external'); assert.ok(t.read('report-external.md').includes(`Ask ${word}.`))
      // Nobody declared the other number.
      await t.reject(/claims\[0\]\.text: looks like a secret value/, { claims: [{ id: 'C2', q: 'Q1', text: 'It is 090-1234-5678', supports: ['E2'] }] })
    }
  })

  test('nothing that is written or printed keeps it, not even a part at the end of a long line', async () => {
    for (const gap of [150, 185, 191, 196]) {
      const root = project({ ...late, 'a.txt': `go ${'x'.repeat(gap)} ${strong} ${'y '.repeat(120)}\n` }), t = await open(root); await t.add(notes({ scans: [{ id: 'S1', q: 'Q1', find: 'go ' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'l' }], next: [{ text: `Ask who uses ${strong}` }], claims: [{ id: 'C1', q: 'Q1', text: `${'x'.repeat(gap - 60)} ${strong} there`, supports: ['S1'] }] }))
      if (gap % 2) put(root, env, `API_KEY=${strong}\n`); else await t.add({ evidence: [know] })
      const out = await t.do('show') + await t.do('show', '--q', 'Q1', '--state', 'in') + await t.do('report'); put(root, 'a.txt', 'other\n'); const all = out + await t.do('recheck') + ['report.md', 'progress.md'].map(t.read).join('\n') + (gap % 2 ? '' : everything(t)); assert.ok(!all.includes(strong.slice(0, 4)), `${gap} ${all.match(new RegExp('.{30}' + strong.slice(0, 4) + '.{30}'))}`)
    }
    // A report writes some signs in another way. The value is looked for before that.
    const odd = ['Zk4|m', 'Q8<tR2wXc'].join(''), root = project(), t = await open(root); await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'docs/spec.md', 1, 'free')], claims: [{ id: 'C1', q: 'Q1', text: `It uses ${odd} there`, supports: ['E1'] }] })); put(root, env, `API_KEY=${odd}\n`); await t.do('report'); assert.ok(!/Q8.{0,5}tR2/.test(t.read('report.md')))
  })

  test('the ledger does not keep it either, whatever operation notices it first', async () => {
    for (const operation of [['show'], ['recheck'], ['report'], ['history', '--path', 'a.sh'], ['brief', '--for', 'claim-refuter', '--targets', 'C1']]) {
      const root = project({ 'a.sh': `run ${strong}\n` }), t = await open(root); await t.add(notes({ title: `Why ${strong}`, questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'a.sh', 1, 'run')], scans: [{ id: 'S1', q: 'Q1', find: 'run' }], claims: [{ id: 'C1', q: 'Q1', text: 'It runs', supports: ['E1'] }] })); assert.ok(everything(t).includes(strong)); put(root, env, `API_KEY=${strong}\n`)
      const out = await t.do(...operation); assert.match(out, told, operation[0]); assert.ok(!everything(t).includes(strong), operation[0]); assert.ok(!/investigation\.json|hits-/.test(out)); if (operation[0] === 'recheck') assert.match(out, /^Apart from what is hidden in it now, the old ledger was not changed$/m)
      // It is told once. From then on it is known without the settings.
      rmSync(join(root, env)); assert.doesNotMatch(await t.do('show'), told); assert.match(await t.do('history', '--commit', 'HEAD', '--path', 'a.sh'), /^\+run \*{4}$/m)
    }
    const root = project({ 'a.sh': `run ${strong}\n` }), t = await open(root); await t.add(notes({ title: `Why ${strong}` })); put(root, env, `API_KEY=${strong}\n`); assert.match(await run(root, 'list').then(({ out }) => out), /\| Why \*{4} \|/)
    const out = await t.add({ next: [{ text: 'Ask' }] }); assert.equal(out.match(/hidden now/g).length, 1)
  })

  test('a word that is also the name of a folder, a file or a plain setting stays readable everywhere but beside its name', async () => {
    const word = ['shop', 'admin', 'web'].join('-'), other = ['shop', 'main', 'data'].join('_'), root = project({ '.gitignore': `/.agent/.local/\n/${env}\n`, [`services/${word}/fee.js`]: 'fee(5000)\n', 'compose.yml': `db:\n  name: ${other}\n  ${P}: ${word}\n`, 'b.sh': `deploy ${word} ${other}\n` }); put(root, env, `DB_DATABASE=${other}\nDB_${P.toUpperCase()}=${other}\nADMIN_${P.toUpperCase()}=${word}\n`); const t = await open(root)
    await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', `services/${word}/fee.js`, 1, 'fee'), quote('E2', 'compose.yml', '1-3', 'name'), quote('E3', 'b.sh', 1, 'deploy')], scans: [{ id: 'S1', q: 'Q1', find: 'fee', in: [`services/${word}/**`] }], sort: [{ q: 'Q1', match: `services/${word}/**`, as: 'in', label: word }], claims: [{ id: 'C1', q: 'Q1', text: `The service ${word} uses ${other}`, supports: ['E1'] }] }))
    assert.deepEqual(t.ledger().evidence.map(e => e.excerpt), ['fee(5000)', `db:\n  name: ${other}\n  ${P}: ****`, `deploy ${word} ${other}`]); await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1'); assert.ok(t.read('workspace/brief-B1.md').includes(`services/${word}/fee.js`)); assert.match(await t.do('recheck'), /^nothing changed$/m)
  })

  test('the files that still show it are named, and whoever hands them over knows which ones', async () => {
    const root = project({ ...late, 'b.sh': `run ${strong}\n` }), t = await open(root); await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'b.sh', 1, 'run')], claims: [{ id: 'C1', q: 'Q1', text: `It runs with ${strong}`, supports: ['E1'] }] })); await t.do('report'); assert.ok(t.read('report.md').includes(strong)); for (const [path, bytes] of [['workspace/notes.txt', `kept ${strong}\n`], ['workspace/connector/issue.json', `{"a":"${strong}"}`], ['evidence/run1.log', Buffer.from(`\ufeffrun ${strong}\n`, 'utf16le')], ['inputs/given.txt', strong], ['workspace/repos/x/a.txt', strong]]) put(t.dir, path, bytes)
    assert.match(await t.add({ evidence: [know] }), /^a value that is hidden now also stood in C1, E1, and is hidden there as well\. It still stands in evidence\/run1\.log, report\.md, workspace\/connector\/issue\.json, workspace\/n\d+\.json, workspace\/notes\.txt\. Make a report again, and take it out of the other files$/m); await t.do('report'); assert.ok(!t.read('report.md').includes(strong))
  })
})

describe('without the fingerprints', { concurrency }, () => {
  const missed = /^what this ledger has hidden is remembered only where it was recorded \(\.agent\/\.local\/work\/\.fingerprints\/ there\)\./m

  test('every operation that shows or records something says that they are missing, and so does a follow-up', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n`, 'b.sh': `go ${strong} now\n` }), t = await open(root); await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'conf.yml', 1, P)], claims: [{ id: 'C1', q: 'Q1', text: 'It has one', supports: ['E1'] }] }))
    const operations = [['show'], ['recheck'], ['brief', '--for', 'claim-refuter', '--targets', 'C1'], ['report'], ['history', '--path', 'b.sh'], ['history', '--commit', 'HEAD', '--path', 'b.sh'], ['history', '--since', 'E1']]
    for (const operation of operations) assert.doesNotMatch(await t.do(...operation), missed, operation.join(' ')); handOn(t); for (const operation of operations) assert.match(await t.do(...operation), missed, operation.join(' ')); assert.match(await t.add({ next: [{ text: 'a' }] }), missed)
    const later = await open(root, '--previous', t.task); assert.match(later.out, missed); assert.match(await later.add(notes({ evidence: [quote('E1', 'docs/spec.md', 1, 'free')] })), missed); assert.match(await later.do('show'), missed)
  })

  test('the ledger alone does not tell which value a log held, and the lines around it still tell whether it is the same log', async () => {
    const root = project(), t = await open(root), log = n => `2026-12-01 start\n2026-12-01 order 12 tel=090-1234-567${n}\nfree ${n}\n`; put(t.dir, 'inputs/a.log', log(1)); put(t.dir, 'inputs/b.log', 'start\nend\n')
    await t.add(notes({ evidence: [{ ...quote('E1', 'inputs/a.log', '1-2', 'start'), kind: 'log', origin: 'ops' }, { ...quote('E2', 'inputs/b.log', 1, 'start'), kind: 'log', origin: 'ops' }] })); const [a, b] = t.ledger().evidence.map(e => e.digest); assert.doesNotMatch(a, /^[0-9a-f]{64}$/); assert.match(b, /^[0-9a-f]{64}$/)
    const look = async () => /^E1 (changed|as taken): inputs\/a\.log/m.exec(await t.do('recheck'))[1]; assert.equal(await look(), 'as taken'); put(t.dir, 'inputs/a.log', log(2)); assert.equal(await look(), 'changed')
    handOn(t); assert.equal(await look(), 'as taken'); put(t.dir, 'inputs/a.log', log(1).replace('order 12', 'order 13')); assert.equal(await look(), 'changed')
  })

  test('a ledger of a version that had no fingerprints says so as well', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n` }), t = await open(root); await t.add(notes({ evidence: [quote('E1', 'conf.yml', 1, P)] })); const file = join(t.dir, 'investigation.json'), ledger = t.ledger(); delete ledger.keys; delete ledger.seal
    const write = now => put(t.dir, 'investigation.json', JSON.stringify({ ...now, seal: createHash('sha256').update(JSON.stringify({ ...now, seal: undefined })).digest('hex') }))
    write({ ...ledger, evidence: [{ ...ledger.evidence[0], excerpt: 'nothing' }] }); assert.doesNotMatch(await t.do('show'), missed); write(ledger); assert.match(await t.do('show'), missed); assert.ok(existsSync(file))
    // What is recorded from now on has fingerprints, and the rest still has none. A follow-up knows as little.
    assert.match(await t.add({ evidence: [quote('E2', 'conf.yml', 1, P)] }), missed); assert.equal(t.ledger().keys.length, 2); assert.match(await t.do('show'), missed); assert.match((await open(root, '--previous', t.task)).out, missed)
  })

  test('logs, data and stars that stood in the source are no sign of another machine', async () => {
    const root = project({ 'masked.txt': 'key ****\n' }), t = await open(root), said = []; put(t.dir, 'inputs/a.log', `start\nlogin bob ${P}=${strong} tel=090-1234-5678\n`); put(t.dir, 'inputs/a.csv', `id,${P}\n1,${strong}\n`)
    said.push(await t.add(notes({ questions: [{ ...Q, answer: 'C1' }], evidence: [quote('E1', 'masked.txt', 1, 'key')], claims: [{ id: 'C1', q: 'Q1', text: 'It is masked', supports: ['E1'] }] })))
    said.push(await t.add({ evidence: [{ ...quote('E2', 'inputs/a.log', '1-2', 'login'), kind: 'log', origin: 'ops' }, { ...quote('E3', 'inputs/a.csv', '1-2', 'id,'), kind: 'data', origin: 'ops' }] })); assert.ok(t.ledger().evidence.slice(1).every(e => e.excerpt.includes('****') && !e.excerpt.includes(strong)))
    for (const operation of [['show'], ['recheck'], ['report'], ['brief', '--for', 'claim-refuter', '--targets', 'C1']]) said.push(await t.do(...operation)); said.push((await open(root, '--previous', t.task)).out); assert.doesNotMatch(said.join('\n'), missed)
  })

  test('a search may name an ordinary word, and nothing that is only hidden there', async () => {
    const root = project({ 'conf.yml': `${P}: 482913\n`, 'b.yml': `${P}: sunflower\n`, 'c.txt': 'sunflower 482913\n' }), t = await open(root), search = find => notes({ scans: [{ id: 'S1', q: 'Q1', find }] }); await t.reject(/the search words hold a value that is hidden as a secret \(conf\.yml:1\)/, search('482913')); assert.match(await t.add(search('sunflower')), /^S1 2 hit\(s\)/m)
  })

  test('a new investigation with the number of one that was deleted begins without its fingerprints', async () => {
    const root = project({ 'conf.yml': `${P}: ${strong}\n`, 'b.sh': `go ${strong} now\n`, ...noon().file }), t = await open(root), file = join(t.dir, '..', '.fingerprints', t.task + '.json'); await t.add(notes({ evidence: [quote('E1', 'conf.yml', 1, P)] })); assert.ok(existsSync(file)); rmSync(t.dir, { recursive: true }); const u = await open(root); assert.equal(u.task, t.task); assert.ok(!existsSync(file))
    await u.add(notes({ evidence: [quote('E1', 'b.sh', 1, 'now')] })); assert.equal(u.ledger().evidence[0].excerpt, `go ${strong} now`)
  })

  test('without an earlier version, the seals tell where a hidden value is another one', async () => {
    const root = project(), yml = (a, b, fee = 5000) => `main:\n  ${P}: ${a}\n  fee: ${fee}\nother:\n  ${P}: ${b}\n`, third = ['Hq5T', 'v3Bn8LmW'].join(''); put(root, 'c.yml', yml(strong, second)); const t = await open(root), look = async (...args) => (await t.do('history', '--since', ...args)).trimEnd().split('\n').at(-1)
    await t.add(notes({ evidence: [quote('E1', 'c.yml', '1-3', 'main')], scans: [{ id: 'S1', q: 'Q1', find: 'main:' }, { id: 'S2', q: 'Q1', find: P, in: ['c.yml'] }] })); const same = 'The hidden values in it are the same as then', other = where => `The hidden values ${where} are not the same as then`
    for (const [text, e1, s1, s2] of [[yml(strong, second), same, same, same], [yml(strong, second, 6000), same, same, same], [yml(third, second), other('in the recorded lines'), other('in it'), other('in the recorded lines')], [yml(strong, third), other('outside of the recorded lines'), other('in it'), other('in the recorded lines')]]) {
      put(root, 'c.yml', text); assert.deepEqual([await look('E1'), await look('S1', '--path', 'c.yml'), await look('S2', '--path', 'c.yml')], [e1, s1, s2], text)
    }
    assert.match(await t.do('history', '--since', 'S2', '--path', 'c.yml'), new RegExp(`^ {6}2 {3}${P}: \\*{4}\\n[^]*^ {6}5 {3}${P}: \\*{4} \\(a hidden value in it is new or changed\\)$`, 'm'))
    handOn(t); assert.match(await look('E1'), /^It holds hidden values, and nobody can tell here whether one of them changed$/)
  })
})
