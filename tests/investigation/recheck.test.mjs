// Old investigations against the present state of the repository.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { lineOf } from '../../plugins/investigation/references/scripts/ledger/change.mjs'
import { base, commit, fails, fee, git, ok, open, project, put, q, result, source } from './helper.mjs'

describe('recheck', { concurrency: 8 }, () => {
  test('a changed answer to an objection, a changed cell and new hits all call for another look', async () => {
    const root = project({ 'a.cs': 'counter line\n', 'b.cs': 'answer line\n', 'c.cs': 'cell line\n' })
    const t = await open(root)
    const at = (id, path, expect) => ({ id, path, lines: 1, expect, fact: 'f' })
    const matrix = { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: 'x', by: ['E4'] }, { c: 'X1', o: 'O2', unknown: 'u' }], pick: 'O1' }
    await t.add({ ...base, questions: [{ ...q, answer: 'C1' }, { id: 'Q2', type: 'compare', text: 'Which?', matrix, answer: 'C2' }, { id: 'Q3', type: 'explain', text: 'Limit?', answer: 'C3' }], evidence: [fee, at('E2', 'a.cs', 'counter'), at('E3', 'b.cs', 'answer'), at('E4', 'c.cs', 'cell')],
      claims: [{ ...base.claims[0], against: ['E2'], settled: [{ against: 'E2', by: ['E3'], why: 'w' }] }, { id: 'C2', q: 'Q2', role: 'choice', text: 'a', supports: ['E1'] }, { id: 'C3', q: 'Q3', text: 'l', supports: ['E1'] }], scans: [{ id: 'S1', q: 'Q3', find: 'FreeLimit' }], sort: [{ q: 'Q3', match: '**', as: 'in' }] })
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: ['C1', 'C2', 'C3'].map(c => result('B1', c, 'upheld')) }), /^Q1 .* answered confirmed\n[\s\S]*^Q2 .* answered confirmed\n[\s\S]*^Q3 .* answered confirmed/m)
    assert.match(await t.do('recheck'), /nothing changed\nno claim is affected\nQ1 answered confirmed against/)
    assert.match(await t.do('report'), /^Q3 answered confirmed$/m)
    put(root, 'b.cs', 'something else\n'); put(root, 'c.cs', 'something else\n'); put(root, 'app.Release.config', '<add key="FreeLimit" value="9000" />\n')
    const out = await t.do('recheck')
    for (const pattern of [/^C1 needs another look: E3 changed$/m, /^C2 needs another look: E4 changed$/m, /^Q3 needs another look: S1 changed\. Open the added and removed lines$/m, /^Q1 open refuted against/m, /^Q2 answered likely against/m, /^Q3 partial likely against/m]) assert.match(out, pattern)
    assert.doesNotMatch(out, /no claim is affected/)
    // A finished report says what was true at the time. It is not replaced by one without an answer.
    const finished = t.read('report.md')
    await t.refuse(/report\.md is kept, because the sources changed after it was made \(E3 changed, E4 changed, S1 changed\) and Q1 would fall to refuted, Q2 would fall to likely, Q3 would fall to likely\. [\s\S]*--previous [\s\S]*\+ app\.Release\.config:1/, 'report')
    assert.equal(t.read('report.md'), finished)
    // Without one, the report does not repeat an answer that the new lines may have overturned.
    rmSync(join(t.dir, 'report.md'))
    assert.match(await t.do('report'), /^S1 2 -> 3 hit\(s\)$[\s\S]*Add the same searches again[\s\S]*^Q3 partial likely$/m)
    assert.match(t.read('report.md'), /検索 S1 の結果が、記録したときと変わっている/)
  })

  test('hiding rules, environment files and missing repositories do not look like changes', async () => {
    const value = ['s3cr', 'etValue'].join(''), root = project({ 'conf.cs': `Connect("${value}", FreeLimit);\nnext();\n` })
    put(root, '.env', `API_KEY=${value}\n`)
    const other = project({ 'api/b.cs': 'FreeLimit in api\n' }), t = await open(root)
    await t.add({ ...base, repos: [{ name: 'api', root: other }], evidence: [fee, { id: 'E2', path: 'conf.cs', lines: 1, expect: 'Connect', fact: 'f' }, { id: 'E3', repo: 'api', path: 'api/b.cs', lines: 1, expect: 'in api', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }, { id: 'S2', q: 'Q1', repo: 'api', find: 'in api' }] })
    assert.ok(t.ledger().evidence[1].excerpt.includes('****'))
    rmSync(join(root, '.env'))
    assert.match(await t.do('recheck'), /3 evidence, 2 scan\(s\) compared\nnothing changed/)
    rmSync(other, { recursive: true, force: true })
    assert.match(await t.do('recheck'), /^E3 missing: api\/b\.cs:1 \(repository "api" is not available here\)$[\s\S]*^S2 failed: repository "api" is not available here$/m)
    // Reading an old ledger writes nothing, not even the rule that keeps it out of Git. Writing sees to it.
    put(root, '.gitignore', 'node_modules/\n')
    await t.do('recheck'); await t.do('show'); assert.match(git(root, 'status', '--porcelain'), /\.agent/)
    await t.do('report'); assert.doesNotMatch(git(root, 'status', '--porcelain'), /\.agent/)
  })

  test('ledgers written by the first published format stay readable', async () => {
    const root = project({ '.gitignore': '/.agent/.local/\nlocal.json\n' }), id = '20260101_01_first-format', dir = join(root, '.agent/.local/work', id)
    cpSync(join(import.meta.dirname, 'fixtures/ledger-v1'), dir, { recursive: true })
    // That format did not name what Git ignores, so an ignored file is no news.
    put(root, 'local.json', '{}\n')
    // Nor did it record what stands around a line, so nobody says that nothing there changed, and the level says so too.
    assert.match(await ok(root, 'show', '--task', id), /Q1 \[explain\] answered likely\n {2}C1 likely \| an older version of the plugin recorded E1, so nobody can tell whether what stands around it changed\. Read it, then record it again under a new ID\n/)
    assert.match(await ok(root, 'recheck', '--task', id), /1 evidence, 1 scan\(s\) compared\nE1 same: src\/Shipping\.cs:4-6 \(an older version of the plugin recorded it, so the lines around it cannot be compared\)\nnot compared: C1 \(E1\)\. .+ older version .+\nno claim is affected by the files\nQ1 answered likely against the current files\n/)
    const next = await ok(root, 'start', '--previous', id)
    assert.match(next, /^task \d{8}_01_first-format$/m)
    assert.match(await ok(root, 'list'), /\| continued in \d{8}_01_first-format$/m)
    // A task that was only started has nothing to show.
    await ok(root, 'start', '--topic', 'only-started')
    assert.doesNotMatch(await ok(root, 'list'), /only-started/)
    const file = join(dir, 'investigation.json'), ledger = JSON.parse(readFileSync(file, 'utf8'))
    const reseal = change => { const next = { ...ledger, ...change }; writeFileSync(file, JSON.stringify({ ...next, seal: createHash('sha256').update(JSON.stringify({ ...next, seal: undefined })).digest('hex') }, null, 2) + '\n') }
    reseal({ rules: 0 })
    assert.match(await ok(root, 'show', '--task', id), /recorded under level rules 0\. Levels are worked out again/)
    reseal({ format: 99 })
    await fails(/newer version of the plugin/, root, 'show', '--task', id)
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
    for (const pattern of [/^E1 moved: src\/Shipping\.cs:4-6 -> src\/Shipping\.cs:6-8$/m, /^E3 missing: src\/Gone\.cs:1-3$/m, /^E4 around: src\/Folder\/Moved\.cs:1-3 -> src\/Moved\.cs:1-3 \(the file was moved or renamed\)$/m, /^E5 changed: app\.config:1$/m,
      /^C2 needs another look: E3 missing$/m, /^C3 needs another look: rests on C2; E4 stands in changed surroundings$/m, /^C4 needs another look: E5 changed$/m]) assert.match(out, pattern)
    assert.doesNotMatch(out, /^E2|^C1 needs/m)
    assert.equal(t.read('investigation.json'), before)
  })

  test('text that reads the same but means something else is noticed', async () => {
    const files = { 'fee.py': 'def fee(total):\n    if total > 5000:\n        rate = 0\n    return 550\n', 'fee.js': 'function fee(member) {\n  if (member) return 0\n  return 550\n}\n', 'app.yml': 'db:\n  password: old-value-1\nlimit: 5\n',
      'api.js': "fetch(url, { credentials: 'include' })\n", 'note.cs': 'const string Mask = "****";\n' }
    const root = project(files), t = await open(root)
    const quoted = { E1: ['fee.py', '2-3', 'rate'], E2: ['fee.js', 2, 'member'], E3: ['app.yml', 2, 'password'], E4: ['api.js', 1, 'credentials'], E5: ['note.cs', 1, 'Mask'] }
    await t.add({ evidence: Object.entries(quoted).map(([id, [path, lines, expect]]) => ({ id, path, lines, expect, fact: 'f' })) })
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'fee.py', files['fee.py'].replace('        rate', '    rate'))
    put(root, 'fee.js', '/*\n' + files['fee.js'] + '*/\n')
    put(root, 'app.yml', files['app.yml'].replace('old-value-1', 'new-value-2'))
    put(root, 'api.js', files['api.js'].replace('include', 'omit'))
    put(root, 'note.cs', files['note.cs'].replace('****', '#'))
    const out = await t.do('recheck')
    for (const line of [/^E1 changed: fee\.py:2-3 \(the indentation changed\)$/m, /^E2 changed: fee\.js:2 \(it is inside a comment now\)$/m, /^E3 changed: app\.yml:2 \(a hidden value changed\)$/m, /^E4 changed: api\.js:1$/m, /^E5 changed: note\.cs:1 \(a hidden value changed\)$/m]) assert.match(out, line)
    // Without a recorded version there is nothing to compare a hidden value with, and the result says so.
    put(root, 'local.yml', 'password: local-value-1\n')
    await t.add({ evidence: [{ id: 'E6', path: 'local.yml', lines: 1, expect: 'password', fact: 'f' }] })
    assert.match(await t.do('recheck'), /^E6 same: local\.yml:1 \(its hidden part cannot be compared\)$/m)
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
    put(root, 'src/Shipping.cs', source)
    commit(root, 'revert both')
    assert.match(await t.do('recheck'), /^E1 changed: src\/Shipping\.cs \(the change is no longer in the file\)\nE3 changed: /m)
    // The report says it to the reader as well, and so does the request to the reviewer.
    await t.add({ claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1', 'E2'] }], evidence: [{ ...fee, id: 'E5' }] })
    await t.do('report')
    assert.match(t.read('report.md'), /E2\. コミット .*（この変更は、今のファイルには残っていない）/)
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1')
    assert.match(t.read('workspace/brief-B1.md'), /- E2: コミット .*（この変更は、今のファイルには残っていない）/)
  })

  test('a commit counts as long as nothing around its change decides something else', async () => {
    const body = rows => `class Confirm {\n  int Fee(Order o) {\n    var tax = Tax(o.Total);\n    Audit(tax);\n    Log(tax);\n    Notify(tax);\n${rows}  }\n  int Tax(int t) {\n    return t;\n  }\n}\n`, last = '    return tax >= 5000 ? 0 : 550;\n'
    const root = project({ 'src/Confirm.cs': body('    return 550;\n') }); put(root, 'src/Confirm.cs', body(last)); const id = commit(root, 'free from 5000')
    // The method went on after the commit. What counts is what stood there when it was quoted.
    put(root, 'src/Confirm.cs', body(last).replace('Audit(tax);', 'Audit(tax, o);')); commit(root, 'audit more')
    const t = await open(root); await t.add({ ...base, evidence: [{ id: 'E1', kind: 'commit', commit: id, path: 'src/Confirm.cs', expect: 'tax >= 5000', fact: 'f' }] })
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    // An older version of the plugin did not record what stands around a change. Nobody may say that it is the same.
    const file = join(t.dir, 'investigation.json'), plain = readFileSync(file, 'utf8'), older = JSON.parse(plain); delete older.evidence[0].near
    writeFileSync(file, JSON.stringify({ ...older, seal: createHash('sha256').update(JSON.stringify({ ...older, seal: undefined })).digest('hex') }, null, 2) + '\n')
    assert.match(await t.do('recheck'), /^E1 same: src\/Confirm\.cs \(an older version of the plugin recorded it, so the lines around it cannot be compared\)\nnot compared: C1 \(E1\)/m); writeFileSync(file, plain)
    for (const text of [body('    if (Campaign.Closed) return 550;\n' + last), body(last).replace('Tax(o.Total)', 'Tax(o.Total) * 0')]) { put(root, 'src/Confirm.cs', text); assert.match(await t.do('recheck'), /^E1 around: src\/Confirm\.cs \(something around the change is different now\)\nC1 needs another look: E1 stands in changed surroundings$/m) }
    put(root, 'src/Confirm.cs', body(last).replace('Audit(tax);', 'Audit(tax, o);').replace('return t;', 'return t + 1;')); assert.match(await t.do('recheck'), /^nothing changed$/m)
  })

  test('of a change the line in question counts, and the whole file tells its encoding', async () => {
    const root = project({ 'src/a.cs': 'class A {\n  // old words\n  int x = 1;\n}\n' }), sjis = kana => Buffer.concat([Buffer.from('a = 1\nb = 2\nn = "'), Buffer.from(kana), Buffer.from('"\nc = 3\nd = 4\n\n# '), Buffer.from([0x91, 0x97, 0x97, 0xbf, 0x82, 0xcc, 0x8c, 0x76, 0x8e, 0x5a]), Buffer.from('\n')])
    writeFileSync(join(root, 'conf.py'), sjis([0xb3, 0xb4])); commit(root, 'kana')
    put(root, 'src/a.cs', 'class A {\n  // new words\n  int x = 2;\n}\n'); writeFileSync(join(root, 'conf.py'), sjis([0xb1, 0xb2])); const id = commit(root, 'both')
    const t = await open(root), quote = (id, commit, path, expect) => ({ id, kind: 'commit', commit, path, expect, fact: 'f' })
    const out = await t.add({ ...base, evidence: [quote('E1', id, 'src/a.cs', 'new words'), quote('E2', id, 'src/a.cs', 'int x = 2'), quote('E3', id, 'conf.py', 'ｱｲ')] })
    assert.match(out, /^E1 src\/a\.cs \(comment, indirect\)/m); assert.deepEqual(t.ledger().evidence.map(e => e.nature), ['comment', 'code', 'code'])
  })

  test('a search whose files went somewhere else has no answer any more', async () => {
    const files = Object.fromEntries(Array.from({ length: 6 }, (_, i) => [`src/order/f${i}.js`, `export const a${i} = 1\n`])), root = project(files), t = await open(root)
    await t.add({ ...base, questions: [{ ...q, type: 'impact', answer: 'C1' }], claims: [{ id: 'C1', q: 'Q1', role: 'absent', text: 'Nothing uses legacyFee', supports: ['S1', 'S2'] }], scans: [{ id: 'S1', q: 'Q1', find: 'legacyFee', in: ['src/order'] }, { id: 'S2', q: 'Q1', find: 'legacy_fee', in: ['src/**/*.js', 'docs'] }, { id: 'S3', q: 'Q1', find: 'legacy-fee', in: ['src'] }] })
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    git(root, 'mv', 'src/order', 'app'); commit(root, 'another folder')
    const out = await t.do('recheck')
    assert.match(out, /^S1 finds no file any more in src\/order\. The folder or the ending may have another name now\. Search again where the files are$/m); assert.match(out, /^S2 finds no file any more in src\/\*\*\/\*\.js\./m)
    // One file is still there, so the folder is, but most of them are not.
    assert.match(out, /^S3 searches 1 file\(s\) now, 7 when it was recorded\. They may have moved out of its range$/m); assert.match(out, /^C1 needs another look: S1 changed; S2 changed$/m)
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
    assert.match(out, /^S1 can no longer read 1 file\(s\): data\.sql$/m)
    assert.match(out, /^Q1 needs another look: S1 changed/m)
  })

  test('a search that found too many lines holds the answer back until a narrower one takes its place', async () => {
    const root = project({ 'big.txt': 'value\n'.repeat(2001), 'src/main.txt': 'the value here\n' }), t = await open(root)
    assert.match(await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'where?' }], claims: [], scans: [{ id: 'S1', q: 'Q1', find: 'value' }] }), /TOO MANY/)
    await t.add({ questions: [{ id: 'Q1', answer: 'C1' }], scans: [{ id: 'S2', q: 'Q1', find: 'value here' }, { id: 'S3', q: 'Q1', find: 'the value' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }],
      claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'only main.txt', supports: ['S2', 'S3'] }] })
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'upheld')] })
    assert.match(await t.do('show'), /^ {2}C1 likely \| S1 read no file or found too many hits\. Search with narrower words under a new ID with "replaces": "S1"$/m)
    await t.reject(/S2\.replaces: S9 does not exist/, { scans: [{ id: 'S2', replaces: 'S9' }] })
    assert.match(await t.add({ scans: [{ id: 'S2', replaces: 'S1' }] }), /^ {2}C1 confirmed$/m)
    await t.reject(/S2.*different search|different search/, { scans: [{ id: 'S2', replaces: 'S3' }] })
    assert.match(await t.do('report'), /^Q1 answered confirmed$/m)
    assert.match(t.read('report.md'), /^\| S2（S1 を絞り直した） \|/m)
    // Such a search supports nothing.
    assert.match(await t.add({ claims: [{ id: 'C2', q: 'Q1', role: 'absent', text: 'no other use', supports: ['S1', 'S2'] }] }), /S1 read no file or found too many hits/)
  })

  test('a deleted file does not move to a neighbour that was always there', async () => {
    const limit = '<add key="FreeLimit" value="5000" />\n', root = project({ 'app1/web.config': limit, 'app2/web.config': limit, 'old/Deep.cs': 'alpha beta\ngamma delta\nepsilon zeta\n' })
    const t = await open(root)
    await t.add({ ...base, evidence: [{ id: 'E1', path: 'app1/web.config', lines: 1, expect: 'FreeLimit', fact: 'f' }, { id: 'E2', path: 'old/Deep.cs', lines: '1-3', expect: 'gamma', fact: 'f' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2'] }] })
    rmSync(join(root, 'app1'), { recursive: true })
    git(root, 'mv', 'old/Deep.cs', 'src/Deep.cs')
    const out = await t.do('recheck')
    assert.match(out, /^E1 missing: app1\/web\.config:1 \(the same text is in app2\/web\.config\)$/m)
    assert.match(out, /^E2 around: old\/Deep\.cs:1-3 -> src\/Deep\.cs:1-3 \(the file was moved or renamed\)$/m)
  })

  test('names a commit, a folder or a source that is no longer there', async () => {
    const root = project({ 'web/a.js': 'FreeLimit\n' }), t = await open(root)
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: 'HEAD', fact: 'f' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2'] }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit', in: ['web/**'] }] })
    git(root, 'rm', '-rq', 'web')
    put(root, 'src/Shipping.cs', source.replace('5000)', '6000)'))
    assert.match(await t.do('recheck'), /^E1 changed: [\s\S]*^S1 1 -> 0 hit\(s\)\n {2}- web\/a\.js:1 FreeLimit$/m)
    // The same search can be recorded again, although its folder is gone.
    assert.match(await t.add({ scans: [{ id: 'S1' }] }), /^S1 0 hit\(s\), 0 file\(s\) searched, 0 new$/m)
    await t.do('report')
    assert.match(t.read('report.md'), /\*\*記録したあとに内容が変わっている。\*\* 下は記録時の引用。/)
    // The same ledger beside another history: the commit is unknown there.
    const other = project({ 'other.txt': 'x\n' })
    cpSync(join(root, '.agent'), join(other, '.agent'), { recursive: true })
    assert.match(await ok(other, 'recheck', '--task', t.task), /^E2 missing: [0-9a-f]{10}$/m)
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
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'shop.cs', shop(800)); put(root, 'pay.cs', twice(true, true)); commit(root, 'raise and restore')
    assert.match(await t.do('recheck'), /^E1 changed: shop\.cs \(the change is no longer in the file\)\nE2 changed: pay\.cs \(.*\nE3 changed: /m)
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

  test('a quotation is followed into a file that got another name', async () => {
    const root = project(), t = await open(root)
    await t.add(base)
    git(root, 'mv', 'src/Shipping.cs', 'src/Fee.cs'); commit(root, 'rename')
    assert.match(await t.do('recheck'), /^E1 around: src\/Shipping\.cs:4-6 -> src\/Fee\.cs:4-6 \(the file was moved or renamed\)$/m)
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

  test('a line that was ruled out because of its place is news once it moves', async () => {
    const file = (live, dead, open = '/*', close = '*/') => `class A {\n  void Live() {\n${live}  }\n  void Dead() {\n${dead}  }\n  ${open}\n  OldFee.Run(1);\n  ${close}\n}\n`
    const root = project({ 'a.cs': file('', '    OldFee.Run(2);\n'), 'b.cs': 'class B {\n  void Use() {\n    OldFee.Run(3);\n  }\n}\n' }), t = await open(root)
    const scans = [{ id: 'S1', q: 'Q1', find: 'OldFee' }]
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'used?' }], claims: [], scans, sort: [{ q: 'Q1', match: 'a.cs', as: 'out', reason: 'dead code' }, { q: 'Q1', match: 'b.cs', as: 'in', label: 'call' }] })
    assert.match(await t.do('show', '--q', 'Q1', '--state', 'out'), /^ {2}5: OldFee\.Run\(2\);\n {2}8: OldFee\.Run\(1\); \(comment\)$/m)
    assert.match(await t.do('recheck'), /nothing changed/)
    // The words are the same everywhere. One left its comment, one went to a method that is called, and one stays in the list wherever it stands.
    put(root, 'a.cs', file('    OldFee.Run(2);\n', '', '//', '//')); put(root, 'b.cs', 'class B {\n  void Other() {\n    OldFee.Run(3);\n  }\n}\n')
    const out = await t.do('recheck')
    assert.match(out, /^S1 3 -> 3 hit\(s\)\n {2}~ a\.cs:3 OldFee\.Run\(2\); \(under other lines now, such as another method\)\n {2}~ a\.cs:8 OldFee\.Run\(1\); \(no longer in a comment\)$/m)
    assert.match(out, /^Q1 needs another look: S1 changed/m)
    assert.match(await t.add({ scans }), /^S1 3 hit\(s\), \d+ file\(s\) searched, 2 new/m)
    assert.match(await t.do('show', '--q', 'Q1', '--state', 'in'), /Q1 in: 1 hit\(s\)/)
    assert.match(await t.do('show', '--q', 'Q1'), /^ {2}8: OldFee\.Run\(1\);$/m)
  })

  test('a search tells that the files of its lines changed, that a long line did, and what an older version did not record', async () => {
    const long = 'const sql = "SELECT id FROM orders WHERE free_limit <= total ' + Array.from({ length: 40 }, (_, i) => `AND c${i} = ${i}`).join(' ') + ' AND member = 1"\n', old = 'function old() {\n  if (false) {\n    use(free_limit)\n  }\n}\n'
    const root = project({ 'src/a.js': long, 'src/b.js': old, 'src/c.js': 'use(free_limit)\nrun(1)\n' }), t = await open(root), scans = [{ id: 'S1', q: 'Q1', find: 'free_limit' }, { id: 'S2', q: 'Q1', find: 'freeLimit' }]
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?', answer: 'C1' }], scans, sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }, { q: 'Q1', match: 'src/b.js', as: 'out', reason: 'never runs' }], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'two places', supports: ['S1', 'S2'] }] })
    await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^ {2}C1 confirmed$/m); assert.match(await t.do('show'), /\(the searches were not run again\. recheck and report do that\)$/m)
    put(root, 'src/c.js', '// a\nuse(free_limit)\nrun(2)\n'); let out = await t.do('recheck')
    assert.match(out, /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: src\/c\.js$/m); assert.match(out, /^no claim is affected, as far as the lines around the quotations tell\nLook at the changes named above/m)
    // The list of the report names the lines where they are now.
    await t.do('report'); assert.match(t.read('report.md'), /\| `src\/c\.js:2` \|/)
    put(root, 'src/a.js', long.replace('AND member = 1', 'OR 1 = 1')); out = await t.do('recheck'); assert.match(out, /^ {2}~ src\/a\.js:1 .+ \(the line is long, and a part that is not shown changed\)$/m); assert.match(out, /^C1 needs another look: S1 changed$/m)
    put(root, 'src/a.js', long); put(root, 'src/b.js', old.replace('if (false) {', 'if (enabled) {')); assert.match(await t.do('recheck'), /^ {2}~ src\/b\.js:3 .+ \(under other lines now, such as another method\)$/m)
    // Another version of the plugin looked at other lines. As long as the file is the same, that does not matter.
    put(root, 'src/b.js', old); put(root, 'src/c.js', 'use(free_limit)\nrun(1)\n'); const file = join(t.dir, 'investigation.json'), ledger = JSON.parse(readFileSync(file, 'utf8')), sum = text => createHash('sha256').update(text).digest('hex')
    const rows = readFileSync(join(t.dir, ledger.hits), 'utf8').replace(/"scope":"3:/g, '"scope":"2:').replace(/"file":"3:/g, '"file":"2:'), name = `hits-${sum(rows).slice(0, 12)}.jsonl`, next = { ...ledger, hits: name }
    writeFileSync(join(t.dir, name), rows); writeFileSync(file, JSON.stringify({ ...next, seal: sum(JSON.stringify({ ...next, seal: undefined })) }, null, 2) + '\n'); assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'src/b.js', old.replace('if (false) {', 'if (enabled) {')); out = await t.do('recheck')
    assert.match(out, /^S1 was recorded by an older version of the plugin, so where its lines stand cannot be compared in src\/b\.js\. Read the lines that were ruled out there$/m); assert.match(out, /^Q1 answered likely against the current files$/m)
  })

  test('a ledger that came from elsewhere opens no other folder', async () => {
    const root = project(), other = project({ 'private.txt': 'private line with FreeLimit\n' }), t = await open(root)
    await t.add({ ...base, repos: [{ name: 'other', root: other }], evidence: [fee, { id: 'E2', repo: 'other', path: 'private.txt', lines: 1, expect: 'FreeLimit', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', repo: 'other', find: 'private line' }] })
    assert.match(await t.do('recheck'), /nothing changed/)
    put(other, 'private.txt', 'private line with FreeLimit\nprivate line, new\n')
    assert.match(await t.do('recheck'), /private line, new/)
    // The same ledger in a clone, and the same folder once Git tracks the ledger.
    const clone = project()
    cpSync(join(root, '.agent'), join(clone, '.agent'), { recursive: true })
    git(root, 'add', '-f', '.agent')
    for (const place of [clone, root]) {
      const out = await ok(place, 'recheck', '--task', t.task)
      assert.match(out, /not recorded in this folder, so the other folders it names are not opened: other\. Register them again under "repos"/)
      assert.doesNotMatch(out, /private line/)
    }
    // Registering the folder again on this machine is a decision, and then it is read.
    put(clone, `.agent/.local/work/${t.task}/workspace/again.json`, JSON.stringify({ repos: [{ name: 'other', root: other }] }))
    await ok(clone, 'add', '--task', t.task, '--notes', 'workspace/again.json')
    assert.match(await ok(clone, 'recheck', '--task', t.task), /private line, new/)
  })

  test('a result, a value from a database and a tagged version show only what was true when they were taken', async () => {
    const root = project()
    git(root, 'tag', 'v1.0')
    for (const [evidence, file, line] of [[{ kind: 'data', path: 'inputs/a.csv', lines: 2, expect: 'FreeLimit', origin: 'operator' }, ['inputs/a.csv', 'key,value\nFreeLimit,5000\n'], /^E1 as taken: inputs\/a\.csv:2 \(data, operator\)$/m],
      [{ kind: 'run', path: 'evidence/a.txt', lines: 1, expect: 'Fee', command: 'dotnet run', where: 'a copy', approved: 'user' }, ['evidence/a.txt', 'Fee(5000) = 0\n'], /^E1 as taken: evidence\/a\.txt:1 \(run, a copy\)$/m], [{ ...fee, at: 'v1.0' }, null, /^E1 as taken: src\/Shipping\.cs:4-6 \(pinned to \w{8}, and the current files differ from it\)$/m]]) {
      put(root, 'src/Shipping.cs', source)
      const t = await open(root)
      if (file) put(t.dir, ...file)
      await t.add({ ...base, evidence: [{ id: 'E1', fact: 'f', ...evidence }] })
      put(root, 'src/Shipping.cs', source.replace('5000);', '12000);'))
      const out = await t.do('recheck')
      assert.match(out, line)
      assert.match(out, /^not compared: C1 \(E1\)\. These rest on[^\n]*\nno claim is affected by the files\nQ1 answered likely when it was recorded\. Not compared with today: E1$/m)
      assert.doesNotMatch(out, /nothing changed|against the current files/)
    }
  })

  test('changed surroundings are told, and changes elsewhere in the file are at least mentioned', async () => {
    const root = project(), t = await open(root)
    await t.add(base)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^ {2}C1 confirmed$/m)
    await t.do('report')
    put(root, 'src/Shipping.cs', source + '\nclass Other { }\n')
    assert.match(await t.do('recheck'), /^src\/Shipping\.cs changed outside the function or section around E1\nno claim is affected, as far as the lines around the quotations tell\nLook at the changes named above in the difference .+\nQ1 answered confirmed against the current files$/m)
    put(root, 'src/Shipping.cs', source.replace('    var limit', '    if (closed) return 0;\n    var limit'))
    const out = await t.do('recheck')
    assert.match(out, /^E1 around: src\/Shipping\.cs:4-6 -> src\/Shipping\.cs:5-7 \(something else in the same function or section changed\)$/m)
    assert.match(out, /^C1 needs another look: E1 stands in changed surroundings$/m)
    assert.match(out, /^Q1 answered likely against the current files$/m)
    // The finished report says what was true at the time.
    await t.refuse(/report\.md is kept/, 'report')
    rmSync(join(t.dir, 'report.md'))
    await t.do('report')
    assert.match(t.read('report.md'), /\*\*引用した行は同じだが、そのまわりが変わっている。\*\* 読み直しが要る。/)
    assert.match(t.read('report.md'), /根拠 E1 のまわり（囲む条件、同じ関数や節、置き場所のどれか）が、記録したあとに変わった/)
  })

  test('a removed line stands together with what took its place', async () => {
    const root = project(), file = 'src/Shipping.cs', at = n => source.replace('5000);', n + ');')
    put(root, file, at(6000)); const first = commit(root, 'raise'); put(root, file, at(8000)); const second = commit(root, 'raise again'), t = await open(root), quote = (id, sha, expect) => ({ id, kind: 'commit', commit: sha, path: file, expect, fact: 'f' })
    const out = await t.add({ ...base, evidence: [fee, quote('E2', first, 'FreeLimit'), quote('E3', first, '5000'), quote('E4', second, '6000'), quote('E5', second, 'FreeLimit')] })
    for (const id of ['E2', 'E3']) assert.match(out, new RegExp(`^${id} .*the change is no longer in the file, indirect`, 'm'))
    for (const id of ['E4', 'E5']) assert.doesNotMatch(out, new RegExp(`^${id} .*indirect`, 'm'))
  })

  test('a file that nobody can read any more does not close the ledger', async () => {
    // Shift_JIS, and later a line of UTF-8 in it.
    const jp = Buffer.from([0x2f, 0x2f, 0x20, 0x91, 0x97, 0x97, 0xbf, 0x0a]), root = project({ 'a.cs': Buffer.concat([jp, Buffer.from('int limit = 5000;\n')]) })
    put(root, 'a.cs', Buffer.concat([jp, Buffer.from('int limit = 8000;\n')])); const sha = commit(root, 'raise'), t = await open(root)
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: sha, path: 'a.cs', expect: '8000', fact: 'f' }] })
    put(root, 'a.cs', Buffer.concat([Buffer.from('// 値引きの対応を追加した\n'), ...Array(12).fill(jp), Buffer.from('int limit = 8000;\n')]))
    assert.match(await t.do('recheck'), /^E2 missing: a\.cs \(cannot decode this file/m)
    await t.do('show'); await t.do('report')
  })

  test('a submodule and a mode have nothing to quote', async () => {
    const root = project(), inner = project({ 'x.txt': 'x\n' })
    git(root, '-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', inner, 'lib'); commit(root, 'add lib'); put(inner, 'x.txt', 'y\n'); commit(inner, 'next')
    git(join(root, 'lib'), '-c', 'protocol.file.allow=always', 'pull', '-q'); const sha = commit(root, 'raise lib'), t = await open(root)
    assert.match(await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: sha, path: 'lib', expect: 'Subproject', fact: 'f' }] }), /^E2 lib \(this change has no text to compare, indirect\)/m)
    assert.match(await t.do('recheck'), /nothing changed/)
  })

  test('pages and statements are named as not compared', async () => {
    const t = await open(project()), web = { id: 'E2', kind: 'web', url: 'https://docs.example.com/a', title: 'Doc', quote: 'Supported since 2.0', accessed: '2026-12-01', fact: 'f' }
    await t.add({ ...base, questions: [{ ...q, official: ['docs.example.com'], answer: 'C2' }], evidence: [fee, web], claims: [base.claims[0], { id: 'C2', q: 'Q1', text: 'A supports it', supports: ['E2'] }] })
    assert.match(await t.do('recheck'), /^not compared: C2 \(E2\)\. These rest on pages, statements[^\n]*\nno claim is affected by the files\nQ1 answered likely when it was recorded\. Not compared with today: E2$/m)
  })
})
