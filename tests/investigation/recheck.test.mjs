// Old investigations against the present state of the repository.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { cpSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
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
    // The report does not repeat an answer that the new lines may have overturned.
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
    // Reading an old ledger does not need the ignore rule. Writing does.
    put(root, '.gitignore', 'node_modules/\n')
    await t.do('recheck'); await t.do('show')
    await t.refuse(/is not ignored/, 'report')
  })

  test('ledgers written by the first published format stay readable', async () => {
    const root = project({ '.gitignore': '/.agent/.local/\nlocal.json\n' }), id = '20260101_01_first-format', dir = join(root, '.agent/.local/work', id)
    cpSync(join(import.meta.dirname, 'fixtures/ledger-v1'), dir, { recursive: true })
    // That format did not name what Git ignores, so an ignored file is no news.
    put(root, 'local.json', '{}\n')
    assert.match(await ok(root, 'show', '--task', id), /Q1 \[explain\] answered confirmed/)
    assert.match(await ok(root, 'recheck', '--task', id), /1 evidence, 1 scan\(s\) compared\nnothing changed\nno claim is affected\nQ1 answered confirmed/)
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
    for (const pattern of [/^E1 moved: src\/Shipping\.cs:4-6 -> src\/Shipping\.cs:6-8$/m, /^E3 missing: src\/Gone\.cs:1-3$/m, /^E4 moved: src\/Folder\/Moved\.cs:1-3 -> src\/Moved\.cs:1-3$/m, /^E5 changed: app\.config:1$/m,
      /^C2 needs another look: E3 missing$/m, /^C3 needs another look: rests on C2$/m, /^C4 needs another look: E5 changed$/m]) assert.match(out, pattern)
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

  test('a commit is judged by the lines it changed', async () => {
    const rest = Array.from({ length: 12 }, (_, i) => `const n${i} = 0\n`).join('')
    const root = project({ 'limit.js': 'let first = 1\n// limit of the shop\n' + rest + 'const limit = 1\nexport const other = 2\n', 'plan.xlsx': Buffer.from([80, 75, 3, 4, 0, 1]) }), t = await open(root)
    put(root, 'limit.js', 'let first = 9\n// limit of the shop\n' + rest + 'const limit = 9\nexport const other = 2\n'); put(root, 'plan.xlsx', Buffer.from([80, 75, 3, 4, 0, 2]))
    const both = commit(root, 'raise'), quote = (id, path, expect) => ({ id, kind: 'commit', commit: both, path, ...(expect && { expect }), fact: 'f' })
    // The word is also in a comment beside another change. The changed line that holds the word counts.
    await t.add({ evidence: [quote('E1', 'limit.js', 'limit'), quote('E2', 'plan.xlsx')] })
    assert.deepEqual(t.ledger().evidence.map(e => [e.nature, e.added, e.places]), [['code', true, 1], ['other', undefined, undefined]])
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
    assert.match(out, /^E2 same: src\/Shipping\.cs:4-6 \(pinned to \w{8}\)$/m)
    assert.doesNotMatch(out, /^E3/m)
    assert.match(out, /^S1 can no longer read 1 file\(s\): data\.sql$/m)
    assert.match(out, /^Q1 needs another look: S1 changed/m)
  })

  test('a search that found too many lines does not hold the answer back', async () => {
    const root = project({ 'big.txt': 'value\n'.repeat(2001), 'src/main.txt': 'the value here\n' }), t = await open(root)
    assert.match(await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'where?' }], claims: [], scans: [{ id: 'S1', q: 'Q1', find: 'value' }] }), /TOO MANY/)
    await t.add({ questions: [{ id: 'Q1', answer: 'C1' }], scans: [{ id: 'S2', q: 'Q1', find: 'value here' }, { id: 'S3', q: 'Q1', find: 'the value' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }],
      claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'only main.txt', supports: ['S2', 'S3'] }] })
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'upheld')] })
    assert.match(await t.do('report'), /^Q1 answered confirmed$/m)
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
    assert.match(out, /^E2 moved: old\/Deep\.cs:1-3 -> src\/Deep\.cs:1-3$/m)
  })

  test('names a commit, a folder or a source that is no longer there', async () => {
    const root = project({ 'web/a.js': 'FreeLimit\n' }), t = await open(root)
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: 'HEAD', fact: 'f' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2'] }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit', in: ['web/**'] }] })
    git(root, 'rm', '-rq', 'web')
    put(root, 'src/Shipping.cs', source.replace('5000)', '6000)'))
    assert.match(await t.do('recheck'), /^E1 changed: [\s\S]*^S1 failed: in\[0\] matches no file: web\/\*\*$/m)
    await t.do('report')
    assert.match(t.read('report.md'), /\*\*記録したあとに内容が変わっている。\*\* 下は記録時の引用。/)
    // The same ledger beside another history: the commit is unknown there.
    const other = project({ 'other.txt': 'x\n' })
    cpSync(join(root, '.agent'), join(other, '.agent'), { recursive: true })
    assert.match(await ok(other, 'recheck', '--task', t.task), /^E2 missing: [0-9a-f]{10}$/m)
  })
})
