// Old investigations against the present state of the repository.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { cpSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { base, fails, fee, git, ok, open, project, put, q, result, source } from './helper.mjs'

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
    const root = project(), id = '20260101_01_first-format', dir = join(root, '.agent/.local/work', id)
    cpSync(join(import.meta.dirname, 'fixtures/ledger-v1'), dir, { recursive: true })
    assert.match(await ok(root, 'show', '--task', id), /Q1 \[explain\] answered confirmed/)
    assert.match(await ok(root, 'recheck', '--task', id), /1 evidence, 1 scan\(s\) compared\nnothing changed\nno claim is affected\nQ1 answered confirmed/)
    const next = await ok(root, 'start', '--previous', id)
    assert.match(next, /^task \d{8}_01_first-format$/m)
    assert.match(await ok(root, 'list'), /\| continued in \d{8}_01_first-format$/m)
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
