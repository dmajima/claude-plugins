// Old investigations against the present state of the repository: quoted changes, versions and files that got another name.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { lineOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/change.mjs'
import { openRepository } from '../../../../distributions/claude-code/investigation/scripts/ledger/git.mjs'
import { base, commit, concurrency, fee, git, handOn, open, project, put, q, source } from './helper.mjs'

describe('recheck of commits', { concurrency }, () => {
  test('a setting that a commit took away is back wherever it stands under its own names', async () => {
    const json = rows => `{\n  "shop": {\n${rows.map(row => '    ' + row).join(',\n')}\n  }\n}\n`, all = ['"limit": 5000', '"rank": "gold"', '"area": "all"'], ini = (a, b) => `[shop]\nrank = gold\n${a}[test]\narea = all\n${b}`, limit = 'limit = 5000\n'
    const list = (a, b) => `{\n  "jobs": [\n${[a, b].map((uses, i) => `    {\n      "id": "j${i}"${uses ? ',\n      "limit": 1' : ''}\n    }`).join(',\n')}\n  ]\n}\n`
    for (const [path, was, without, more] of [['l.json', list(true, false), list(false, false), [[list(false, true), true], [list(true, false), false], [list(true, true), false]]], ['a.json', json(all), json(all.slice(1)), [[json([...all.slice(1), all[0]]), false], [json([all[1], all[0], all[2]]), false], [json(all), false], [json([...all.slice(1), '"limit": 8000']), true]]], ['b.json', json([...all.slice(1), all[0]]), json(all.slice(1)), [[json(all), false]]], ['c.json', '[\n  "shop-a.example.com",\n  "limit-b.example.com"\n]\n', '[\n  "shop-a.example.com"\n]\n', [['[\n  "limit-b.example.com",\n  "shop-a.example.com"\n]\n', false]]], ['d.json', '{\n  "use": [\n    "a",\n    "limit"\n  ]\n}\n', '{\n  "use": [\n    "a"\n  ]\n}\n', [['{\n  "use": [\n    "limit",\n    "a"\n  ]\n}\n', false], ['{\n  "use": [\n    "a"\n  ],\n  "not": [\n    "limit"\n  ]\n}\n', true]]],
      ['a.ini', ini(limit, ''), ini('', ''), [[ini(limit, ''), false], [ini('', limit), true], [ini(limit, limit), false]]], ['a.properties', 'a=1\n' + limit + 'b=2\n', 'a=1\nb=2\n', [['a=1\nb=2\n' + limit, false], ['a=1\nb=2\nc=3\n', true]]]]) {
      const root = project({ [path]: was }); put(root, path, without); const sha = commit(root, 'take it away'), t = await open(root); await t.add({ title: 't', request: 'r', questions: [q], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path, expect: 'limit', fact: 'f' }] })
      // The same setting in another entry says nothing about the one that lost it.
      for (const [now, stands] of more) { put(root, path, now); assert.equal(!/^E1 changed: .+ \(the change is no longer in the file\)$/m.test(await t.do('recheck')), stands, `${path}\n${now}`) }
    }
  })

  test('a commit counts while its change is in the file', async () => {
    const root = project(), first = git(root, 'rev-parse', 'HEAD')
    put(root, 'src/Shipping.cs', source.replace('5000);', '6000);'))
    const raised = commit(root, 'raise'), t = await open(root), quote = (id, sha, expect) => ({ id, kind: 'commit', commit: sha, path: 'src/Shipping.cs', expect, fact: 'f' })
    put(root, 'src/Shipping.cs', source.replace('5000);', '6000);').replace('    if (member) return 0;\n', ''))
    const removed = commit(root, 'members pay')
    const out = await t.add({ ...base, evidence: [quote('E1', raised, '6000'), quote('E2', first, '5000);'), quote('E3', removed, 'member) return 0'), { id: 'E4', kind: 'commit', commit: raised, fact: 'f' }] })
    assert.match(out, /^E2 src\/Shipping\.cs \(the change is no longer in the file, indirect\)/m)
    assert.match(out, /^E4 \w{10} \(date and subject only, indirect\. Add "path" and "expect"/m)
    assert.deepEqual(t.ledger().evidence.map(e => e.stands), [true, false, true, undefined])
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    // The report says it to the reader as well, and so does the request to the reviewer.
    await t.add({ claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1', 'E2'] }] }); await t.do('report'); assert.match(t.read('report.md'), /E2\. コミット .*（この変更は、今のファイルには残っていない）/)
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1'); assert.match(t.read('workspace/brief-B1.md'), /- E2: コミット .*（この変更は、今のファイルには残っていない）/)
    put(root, 'src/Shipping.cs', source)
    commit(root, 'revert both')
    assert.match(await t.do('recheck'), /^E1 changed: src\/Shipping\.cs \(the change is no longer in the file\)\nE2 around: src\/Shipping\.cs \(the change had been taken back, and is in the file again\)\nE3 changed: /m)
    // It is there again, and nobody says any more that it is not.
    await t.add({ evidence: [{ ...fee, id: 'E5' }] }); rmSync(join(t.dir, 'report.md')); await t.do('report'); assert.match(t.read('report.md'), /E2\. コミット [^\n]*(?<!）)\n[^#]*そのまわりが変わっている/); await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1'); for (const text of [t.read('report.md'), t.read('workspace/brief-B2.md')]) assert.ok(!text.includes('今のファイルには残っていない'))
  })

  test('a commit counts as long as nothing around its change decides something else', async () => {
    const body = rows => `class Confirm {\n  int Fee(Order o) {\n    var tax = Tax(o.Total);\n    Audit(tax);\n    Log(tax);\n    Notify(tax);\n${rows}  }\n  int Tax(int t) {\n    return t;\n  }\n}\n`, last = '    return tax >= 5000 ? 0 : 550;\n'
    const root = project({ 'src/Confirm.cs': body('    return 550;\n') }); put(root, 'src/Confirm.cs', body(last)); const id = commit(root, 'free from 5000')
    // The method went on after the commit. What counts is what stood there when it was quoted.
    put(root, 'src/Confirm.cs', body(last).replace('Audit(tax);', 'Audit(tax, o);')); commit(root, 'audit more')
    const t = await open(root); await t.add({ ...base, evidence: [{ id: 'E1', kind: 'commit', commit: id, path: 'src/Confirm.cs', expect: 'tax >= 5000', fact: 'f' }] })
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    // An older version of the plugin did not record what stands around a change. Nobody may say that it is the same.
    const file = join(t.dir, 'investigation.json'), plain = readFileSync(file, 'utf8'), older = JSON.parse(plain); delete older.evidence[0].near; delete older.evidence[0].seen
    writeFileSync(file, JSON.stringify({ ...older, seal: createHash('sha256').update(JSON.stringify({ ...older, seal: undefined })).digest('hex') }, null, 2) + '\n')
    // As long as the file is the one that it was when the work began, it is the same all the same.
    const kept = body(last).replace('Audit(tax);', 'Audit(tax, o);'); assert.match(await t.do('recheck'), /^nothing changed\nno claim is affected$/m); put(root, 'src/Confirm.cs', kept.replace('return t;', 'return t + 2;'))
    assert.match(await t.do('recheck'), /^E1 same: src\/Confirm\.cs \(an older version of the plugin recorded it, so the lines around it cannot be compared\)\nnot compared: C1 \(E1\)/m); put(root, 'src/Confirm.cs', kept); writeFileSync(file, plain)
    for (const text of [body('    if (Campaign.Closed) return 550;\n' + last), body(last).replace('Tax(o.Total)', 'Tax(o.Total) * 0')]) { put(root, 'src/Confirm.cs', text); assert.match(await t.do('recheck'), /^E1 around: src\/Confirm\.cs \(something around the change is different now\)\nC1 needs another look: E1 stands in changed surroundings$/m) }
    put(root, 'src/Confirm.cs', body(last).replace('Audit(tax);', 'Audit(tax, o);').replace('return t;', 'return t + 1;')); assert.match(await t.do('recheck'), /^src\/Confirm\.cs changed outside the function or section around E1\nno claim is affected, as far as/m)
    // Where words were taken away, others may bring back what they did.
    const free = '    if (o.Member) return 0;\n', gone = await open(root); put(root, 'src/Confirm.cs', body(free + last)); commit(root, 'members'); put(root, 'src/Confirm.cs', body(last)); const removed = commit(root, 'members pay')
    await gone.add({ ...base, evidence: [{ id: 'E1', kind: 'commit', commit: removed, path: 'src/Confirm.cs', expect: 'if (o.Member) return 0', fact: 'f' }] }); assert.match(await gone.do('recheck'), /^nothing changed$/m)
    put(root, 'src/Confirm.cs', body('    if (o.Member == true) { return 0; }\n' + last)); assert.match(await gone.do('recheck'), /^E1 around: src\/Confirm\.cs \(something around the change is different now\)$/m)
    rmSync(join(root, 'src/Confirm.cs')); assert.match(await gone.do('recheck'), /^E1 around: src\/Confirm\.cs/m)
  })

  test('a commit that took lines away is watched at the place where they stood, however short its neighbours are', async () => {
    const root = project({ 'a.yml': 'a: 1\nfee: 550\nb: 2\n', 'one.txt': 'fee 550\n', 'dead.js': 'export const fee = 550\n', 'open.js': 'log(550)\nrun()\n' }); put(root, 'open.js', 'run()\n'); put(root, 'a.yml', 'a: 1\nb: 2\n'); put(root, 'one.txt', ''); rmSync(join(root, 'dead.js')); const sha = commit(root, 'no fee'), t = await open(root), quote = (id, path) => ({ id, kind: 'commit', commit: sha, path, expect: '550', fact: 'f' })
    // One of the files is not committed as it is. As long as it hides nothing, that is nobody's concern.
    put(root, 'open.js', 'run()\nlog(1)\n'); await t.add({ ...base, evidence: [quote('E1', 'a.yml'), quote('E2', 'one.txt'), quote('E3', 'dead.js'), quote('E4', 'open.js')] }); assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'a.yml', 'a: 3\nb: 4\n'); assert.match(await t.do('recheck'), /^E1 around: a\.yml/m)
    put(root, 'a.yml', 'a: 3\nb: 2\n'); put(root, 'dead.js', 'export const other = 1\n'); const out = await t.do('recheck'); assert.match(out, /^E1 around: a\.yml/m); assert.doesNotMatch(out, /^E[23] (?:around|changed)/m)
  })

  test('of a change the line in question counts, and the whole file tells its encoding', async () => {
    const root = project({ 'src/a.cs': 'class A {\n  // old words\n  int x = 1;\n}\n' }), sjis = kana => Buffer.concat([Buffer.from('a = 1\nb = 2\nn = "'), Buffer.from(kana), Buffer.from('"\nc = 3\nd = 4\n\n# '), Buffer.from([0x91, 0x97, 0x97, 0xbf, 0x82, 0xcc, 0x8c, 0x76, 0x8e, 0x5a]), Buffer.from('\n')])
    writeFileSync(join(root, 'conf.py'), sjis([0xb3, 0xb4])); commit(root, 'kana')
    put(root, 'src/a.cs', 'class A {\n  // new words\n  int x = 2;\n}\n'); writeFileSync(join(root, 'conf.py'), sjis([0xb1, 0xb2])); const id = commit(root, 'both')
    const t = await open(root), quote = (id, commit, path, expect) => ({ id, kind: 'commit', commit, path, expect, fact: 'f' })
    const out = await t.add({ ...base, evidence: [quote('E1', id, 'src/a.cs', 'new words'), quote('E2', id, 'src/a.cs', 'int x = 2'), quote('E3', id, 'conf.py', 'ｱｲ')] })
    assert.match(out, /^E1 src\/a\.cs \(comment, indirect\)/m); assert.deepEqual(t.ledger().evidence.map(e => e.nature), ['comment', 'code', 'code'])
  })

  test('a commit is judged by the lines it changed', async () => {
    const rest = Array.from({ length: 12 }, (_, i) => `const n${i} = 0\n`).join('')
    const root = project({ 'limit.js': 'let first = 1\n// limit of the shop\n' + rest + 'const limit = 1\nexport const other = 2\n', 'plan.xlsx': Buffer.from([80, 75, 3, 4, 0, 1]) }), t = await open(root)
    put(root, 'limit.js', 'let first = 9\n// limit of the shop\n' + rest + 'const limit = 9\nexport const other = 2\n'); put(root, 'plan.xlsx', Buffer.from([80, 75, 3, 4, 0, 2]))
    const both = commit(root, 'raise'), quote = (id, path, expect) => ({ id, kind: 'commit', commit: both, path, ...(expect && { expect }), fact: 'f' })
    // The word is also in a comment beside another change. The changed line that holds the word counts.
    await t.add({ evidence: [quote('E1', 'limit.js', 'limit'), quote('E2', 'plan.xlsx')] })
    assert.deepEqual(t.ledger().evidence.map(e => [e.nature, e.stands]), [['code', true], ['other', false]])
    put(root, 'limit.js', 'let first = 9\n// limit of the shop\n' + rest + '/*\nconst limit = 9\n*/\nexport const other = 2\n')
    assert.match(await t.do('recheck'), /^E1 changed: limit\.js \(the change is no longer in the file\)$/m)
  })

  test('a branch goes on, a file changes its encoding, and a file becomes unreadable', async () => {
    const root = project({ 'sjis.txt.cs': Buffer.from([0x2f, 0x2f, 0x20, 0x91, 0x97, 0x97, 0xbf, 0x0a, 0x61, 0x3b, 0x0a]) })
    git(root, 'tag', 'v1')
    const t = await open(root)
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'used?' }], evidence: [{ ...fee, at: 'main' }, { ...fee, id: 'E2', at: 'v1' }, { id: 'E3', path: 'sjis.txt.cs', lines: '1-2', expect: '送料', fact: 'f' }], claims: [], scans: [{ id: 'S1', q: 'Q1', find: 'legacyFlag' }] })
    put(root, 'src/Shipping.cs', source.replace('5000);', '7000);'))
    put(root, 'sjis.txt.cs', '// 送料\na;\n')
    put(root, 'data.sql', 'x'.repeat(5 * 1024 * 1024 + 1))
    commit(root, 'later')
    const out = await t.do('recheck')
    assert.match(out, /^E1 changed: src\/Shipping\.cs:4-6 \("main" is \w{8} now\)$/m)
    assert.match(out, /^E2 as taken: src\/Shipping\.cs:4-6 \(pinned to \w{8}, and the current files differ from it\)$/m)
    assert.doesNotMatch(out, /^E3/m)
    assert.match(out, /^S1 cannot read 1 more file\(s\): data\.sql \(too large\)$/m)
    assert.match(out, /^Q1 needs another look: S1 changed/m)
  })

  const shop = (fee, extra = '') => `class Shop {\n  decimal Fee(Order o) {\n    var total = o.Total;\n    if (o.IsMember) return 0;\n    total += 1;\n    total += 2;\n    total += 3;\n    total += 4;\n    return ${fee};\n  }\n${extra}}\n`
  const twice = (first, second) => `class Pay {\n  void Card(User u) {\n${first ? '    if (u == null) return;\n' : ''}    Charge(u);\n  }\n  void Bank(User u) {\n${second ? '    if (u == null) return;\n' : ''}    Transfer(u);\n  }\n}\n`

  test('of a changed line the new wording is quoted, and what only stood beside it comes last', () => {
    const change = (...rows) => ({ lines: rows, signs: rows.map(row => /^[+-]/.test(row) ? row[0] : '') })
    assert.deepEqual([lineOf(change('-  limit = 5000', '+  limit = 8000'), 'limit'), lineOf(change('   limit = 1', '-  limit = 5000'), 'limit'), lineOf(change('   limit = 1', '+  other'), 'limit'), lineOf(change('+  a'), 'b'), lineOf(change('+  a'), undefined)], [1, 1, 0, -1, 0])
  })

  test('a commit is followed in every line that its quotation shows', async () => {
    const root = project({ 'pay.cs': twice(true, true) }), change = (id, sha, path, expect) => ({ id, kind: 'commit', commit: sha, path, expect, fact: 'f' })
    put(root, 'shop.cs', shop(550)); const added = commit(root, 'add fee')
    // The check stands in both methods, and one of them loses it.
    put(root, 'pay.cs', twice(false, true)); const removed = commit(root, 'drop the check')
    const t = await open(root)
    await t.add({ ...base, evidence: [change('E1', added, 'shop.cs', 'decimal Fee'), change('E2', removed, 'pay.cs', 'if (u == null)'), change('E3', added, 'shop.cs', 'return 550')], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3'] }] })
    assert.deepEqual(t.ledger().evidence.map(e => e.stands), [true, true, true])
    assert.ok(t.ledger().evidence[0].excerpt.includes('return 550'))
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    // Another use of the same words elsewhere brings nothing back.
    put(root, 'pay.cs', twice(false, true).replace('  void Bank', '  void Cash(User u) {\n  }\n  void Bank')); commit(root, 'cash')
    assert.match(await t.do('recheck'), /^pay\.cs changed outside the function or section around E2\nno claim is affected, as far as/m)
    put(root, 'shop.cs', shop(800)); put(root, 'pay.cs', twice(true, true)); commit(root, 'raise and restore')
    // The line that was asked for is still there in E1. What the quotation shows below it is not.
    assert.match(await t.do('recheck'), /^E1 around: shop\.cs \(another part of the quoted change is no longer in the file\)\nE2 changed: pay\.cs \(.*\nE3 changed: /m)
    // Who quotes the commit now gets only what is still true, and says nothing about the fee.
    await t.add({ evidence: [change('E4', added, 'shop.cs', 'decimal Fee'), change('E5', added, 'shop.cs', 'return 550')] })
    const [first, second] = t.ledger().evidence.slice(3)
    assert.deepEqual([first.stands, first.excerpt.includes('IsMember'), first.excerpt.includes('return 550'), second.stands], [true, true, false, false])
    // One removed line that came back on its own is enough, when it is the line in question.
    put(root, 'pay.cs', twice(false, true).replace('    Charge(u);\n', '')); const both = commit(root, 'drop two')
    await t.add({ evidence: [change('E6', both, 'pay.cs', 'if (u == null)')] })
    put(root, 'pay.cs', twice(true, true).replace('    Charge(u);\n', '    Log(u);\n'))
    assert.match(await t.do('recheck'), /^E6 changed: pay\.cs/m)
    // Everything around it reads differently, but the check that was taken out is in the file once more.
    put(root, 'pay.cs', twice(false, true).replace('  void Card(User u) {\n    Charge(u);\n', '  int Pay(User u) {\n    Start();\n    if (u == null) return;\n    Stop();\n'))
    assert.match(await t.do('recheck'), /^E2 changed: pay\.cs/m)
  })

  test('a commit looks the same on a machine with other settings', async () => {
    const lines = Array.from({ length: 24 }, (_, i) => `line ${i}\n`), root = project({ 'a.js': lines.join('') }), t = await open(root)
    put(root, 'a.js', lines.with(3, 'three\n').with(14, 'fourteen\n').with(20, 'twenty\n').join('')); const sha = commit(root, 'three places')
    await t.add({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'a.js', expect: 'twenty', fact: 'f' }] })
    const before = t.ledger().evidence[0]
    for (const [key, value] of [['diff.interHunkContext', '30'], ['diff.algorithm', 'patience'], ['diff.noprefix', 'true'], ['diff.suppressBlankEmpty', 'true']]) git(root, 'config', key, value)
    await t.add({ evidence: [{ id: 'E2', kind: 'commit', commit: sha, path: 'a.js', expect: 'twenty', fact: 'f' }] })
    const after = t.ledger().evidence[1]
    assert.deepEqual([after.rows, after.excerpt], [before.rows, before.excerpt])
    assert.match(await t.do('recheck'), /nothing changed/)
  })

  test('a commit that only changed the indentation takes nothing away', async () => {
    const root = project({ 'tabs.cs': source.replaceAll('  ', '\t') }), t = await open(root)
    put(root, 'tabs.cs', source); const sha = commit(root, 'spaces')
    await t.add({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'tabs.cs', expect: 'return total', fact: 'f' }] })
    assert.equal(t.ledger().evidence[0].stands, true)
  })

  test('a commit whose file went to another folder is read again', async () => {
    const root = project(), file = 'src/active/Fee.cs'; put(root, file, source); commit(root, 'add'); put(root, file, source.replace('0 : 550', '0 : 800')); const id = commit(root, 'raise'), t = await open(root)
    await t.add({ ...base, evidence: [{ id: 'E1', kind: 'commit', commit: id, path: file, expect: '0 : 800', fact: 'raised' }] }); assert.match(await t.do('recheck'), /^nothing changed$/m)
    mkdirSync(join(root, 'src/obsolete')); git(root, 'mv', file, 'src/obsolete/Fee.cs'); commit(root, 'move'); assert.match(await t.do('recheck'), /^E1 around: .+ \(something around the change is different now\)$/m)
  })

  test('a commit is followed into a file that got another name', async () => {
    const root = project(), t = await open(root), quote = { id: 'E1', kind: 'commit', commit: git(root, 'rev-parse', 'HEAD'), path: 'src/Shipping.cs', expect: '5000);', fact: 'f' }
    git(root, 'mv', 'src/Shipping.cs', 'src/Fee.cs'); commit(root, 'rename')
    await t.add({ ...base, evidence: [quote], claims: [{ ...base.claims[0], supports: ['E1'] }] })
    assert.equal(t.ledger().evidence[0].stands, true)
    put(root, 'src/Fee.cs', source.replace('5000);', '6000);'))
    assert.match(await t.do('recheck'), /^E1 changed: src\/Shipping\.cs/m)
  })

  test('the same words under other lines are something else', async () => {
    const line = '    return configuration.GetDecimal("Shipping.FreeLimit", 5000m);\n', method = (name, body) => `  decimal ${name}()\n  {\n${body}  }\n`, file = (...methods) => `class Limits\n{\n${methods.join('')}}\n`
    const root = project({ 'wrap.cs': file(method('Member', line)), 'copy.cs': file(method('Member', line), method('Guest', '    return 0m;\n')), 'beside.cs': file(method('Member', '    var a = 1;\n' + line)), 'cart.vue': '<script>\nconst limit = 5000\n</script>\n', 'cart.tsx': 'return <div>\n  <Fee limit={5000} />\n</div>\n' })
    const t = await open(root), at = (id, path, lines, expect) => ({ id, path, lines, expect, fact: 'f' })
    await t.add({ ...base, evidence: [fee, at('E2', 'wrap.cs', 5, 'FreeLimit'), at('E3', 'copy.cs', 5, 'FreeLimit'), at('E4', 'beside.cs', 6, 'FreeLimit'), at('E5', 'cart.vue', 2, '5000'), at('E6', 'cart.tsx', 2, '5000')] })
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'wrap.cs', file(method('Member', '    if (enabled)\n    {\n  ' + line + '    }\n')))
    // The old line now stands in another method, and the quoted place holds another value.
    put(root, 'copy.cs', file(method('Member', line.replace('5000m', '8000m')), method('Guest', line)))
    put(root, 'beside.cs', file(method('Member', '    if (closed) return 0m;\n' + line)))
    put(root, 'cart.vue', '<script>\n/*\nconst limit = 5000\n*/\n</script>\n'); put(root, 'cart.tsx', 'return <div>\n  {/*\n  <Fee limit={5000} />\n  */}\n</div>\n')
    const out = await t.do('recheck')
    for (const pattern of [/^E2 around: wrap\.cs:5 -> wrap\.cs:7 \(it stands under other lines now/m, /^E3 changed: copy\.cs:5$/m, /^E4 around: beside\.cs:6 \(something else in the same function or section changed\)$/m, /^E5 changed: cart\.vue:2 \(it is inside a comment now\)$/m, /^E6 changed: cart\.tsx:2 \(it is inside a comment now\)$/m]) assert.match(out, pattern)
  })

  test('a change that was taken over as one commit is known by its lines, and a date alone is not', async () => {
    const root = project(); git(root, 'checkout', '-qb', 'side'); put(root, 'src/Shipping.cs', source.replace('550', '600')); const sha = commit(root, 'raise'), t = await open(root)
    await t.add({ ...base, evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'src/Shipping.cs', expect: '600', fact: 'raised' }, { id: 'E2', kind: 'commit', commit: sha, fact: 'raised' }] })
    git(root, 'checkout', '-q', 'main'); git(root, 'merge', '-q', '--squash', 'side'); commit(root, 'raise the fee'); let out = await t.do('recheck'); assert.match(out, /^E1 same: src\/Shipping\.cs \(its commit is not in the current history, but the change is in the file\)$/m); assert.match(out, /^E2 same: \w{10} \(not in the current history\)$/m); assert.match(out, /^no claim is affected$/m)
    put(root, 'src/Shipping.cs', source); assert.match(await t.do('recheck'), /^E1 changed: src\/Shipping\.cs \(the change is no longer in the file\)$/m)
  })

  test('many files of one version are read at once, and each is the one of that version', async () => {
    const files = { 'a.js': 'a\n', 'empty.js': '', '送料.md': '送料\n', 'crlf.txt': 'a\r\nb\r\n', 'bin.dat': Buffer.from([0, 10, 32, 98, 108, 111, 98, 32, 51, 10, 255]), 'with space.md': 'x\n', ...Object.fromEntries(Array.from({ length: 20 }, (_, i) => [`many/f${i}.js`, `f${i}\n`.repeat(i)])) }, root = project(files), paths = Object.keys(files), head = git(root, 'rev-parse', 'HEAD'); for (const path of paths) put(root, path, 'later\n'); commit(root, 'later')
    // A link is no text, and neither is a folder.
    git(root, 'update-index', '--add', '--cacheinfo', `120000,${git(root, 'rev-parse', `${head}:a.js`)},link.js`); git(root, 'commit', '-qm', 'link'); const linked = git(root, 'rev-parse', 'HEAD'), last = openRepository(root); last.gather(linked, ['link.js', 'a.js', 'b', 'c', 'd']); assert.deepEqual([last.blob(linked, 'link.js'), openRepository(root).blob(linked, 'link.js')], [null, null])
    const repo = openRepository(root); repo.gather(head, [...paths, 'none.js', 'many']); rmSync(join(root, '.git/objects'), { recursive: true, force: true, maxRetries: 10 })
    for (const path of paths) assert.deepEqual(repo.blob(head, path), Buffer.from(files[path]), path); assert.deepEqual([repo.blob(head, 'none.js'), repo.blob(head, 'many')], [null, null])
  })

  test('a commit that is gone from the history can no longer tell, and another repository is named', async () => {
    const value = ['s3cr', 'etValue'].join(''), files = { 'conf.js': `const conf = {\n  apiKey: "${value}"\n}\nfunction fee() {\n  return 550\n}\n` }, root = project(files), other = project(files), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], repos: [{ name: 'api', root: other }], evidence: [{ id: 'E1', path: 'conf.js', lines: 5, expect: '550', fact: 'f' }, { id: 'E2', repo: 'api', path: 'conf.js', lines: 5, expect: '550', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    git(root, 'commit', '-q', '--amend', '-m', 'again'); git(root, 'reflog', 'expire', '--expire=now', '--all'); git(root, 'gc', '-q', '--prune=now'); put(other, 'conf.js', files['conf.js'] + 'log(1)\n')
    // Only a copy can be taken again.
    assert.match(await t.do('history', '--since', 'E1'), /^conf\.js: the version that E1 saw \(\w{10}\) is not here any more\nrecorded in E1:\n {6}5 {3}return 550\nthe file as it is now:\n@@ line 1\n[^]*\n {6}2 {3}apiKey: "\*{4}"\n/)
    assert.doesNotMatch(await t.do('recheck'), /^conf\.js|^S1/m); handOn(t); const out = await t.do('recheck'); assert.match(out, /^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m); assert.match(out, /^S1 finds lines in 1 file\(s\) with hidden values, and nobody can tell/m); assert.match(out, /^api conf\.js changed outside the function or section around E2$/m)
  })

  test('a removed line stands together with what took its place', async () => {
    const root = project(), file = 'src/Shipping.cs', at = n => source.replace('5000);', n + ');')
    put(root, file, at(6000)); const first = commit(root, 'raise'); put(root, file, at(8000)); const second = commit(root, 'raise again'), t = await open(root), quote = (id, sha, expect) => ({ id, kind: 'commit', commit: sha, path: file, expect, fact: 'f' })
    const out = await t.add({ ...base, evidence: [fee, quote('E2', first, 'FreeLimit'), quote('E3', first, '5000'), quote('E4', second, '6000'), quote('E5', second, 'FreeLimit')] })
    for (const id of ['E2', 'E3']) assert.match(out, new RegExp(`^${id} .*the change is no longer in the file, indirect`, 'm'))
    for (const id of ['E4', 'E5']) assert.doesNotMatch(out, new RegExp(`^${id} .*indirect`, 'm'))
  })

  test('a submodule and a mode have nothing to quote', async () => {
    const root = project(), inner = project({ 'x.txt': 'x\n' })
    git(root, '-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', inner, 'lib'); commit(root, 'add lib'); put(inner, 'x.txt', 'y\n'); commit(inner, 'next')
    git(join(root, 'lib'), '-c', 'protocol.file.allow=always', 'pull', '-q'); const sha = commit(root, 'raise lib'), t = await open(root)
    assert.match(await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: sha, path: 'lib', expect: 'Subproject', fact: 'f' }] }), /^E2 lib \(this change has no text to compare, indirect\)/m)
    assert.match(await t.do('recheck'), /nothing changed/)
  })
})
