// Old investigations against the present state of the repository.
import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { chmodSync, cpSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { READING } from '../../../../distributions/claude-code/investigation/scripts/ledger/outline.mjs'
import { base, canRead, commit, concurrency, fails, fee, git, handOn, ok, open, project, put, q, result, source } from './helper.mjs'

// Give the hits of a ledger the form that an older version of the plugin wrote: digests of another reading, and none of the program alone.
const sum = text => createHash('sha256').update(text).digest('hex')
function age(t, reading) {
  const rows = readFileSync(join(t.dir, t.ledger().hits), 'utf8').replace(new RegExp(`"(scope|file)":"${READING}:`, 'g'), `"$1":"${reading}:`).replace(/,"code":"[^"]*"/g, ''), hits = `hits-${sum(rows).slice(0, 12)}.jsonl`
  writeFileSync(join(t.dir, hits), rows); rewrite(t, ledger => { ledger.hits = hits })
}
function rewrite(t, change) {
  const next = t.ledger(); change(next); writeFileSync(join(t.dir, 'investigation.json'), JSON.stringify({ ...next, seal: sum(JSON.stringify({ ...next, seal: undefined })) }, null, 2) + '\n')
}

describe('recheck', { concurrency }, () => {
  test('a log that goes on, and a setting that another entry takes over, change nothing in what was quoted', async () => {
    const yml = (shop, more = '') => `services:\n  shop:\n    image: registry.example/shipping:${shop}\n    restart: always\n${more}`, root = project({ 'compose.yml': yml('1.4') }); put(root, 'compose.yml', yml('1.5')); const sha = commit(root, 'raise it'), t = await open(root), log = 'start\norder 12 failed\nend\n'; put(t.dir, 'inputs/a.log', log)
    await t.add({ title: 't', request: 'r', questions: [q], evidence: [{ id: 'E1', kind: 'log', path: 'inputs/a.log', lines: 2, expect: 'order', fact: 'f', origin: 'ops' }, { id: 'E2', kind: 'commit', commit: sha, path: 'compose.yml', expect: 'shipping:1.5', fact: 'f' }] }); const look = async () => (await t.do('recheck')).split('\n').filter(row => /^E\d/.test(row))
    assert.deepEqual(await look(), ['E1 as taken: inputs/a.log:2 (log, ops)']); put(t.dir, 'inputs/a.log', log + 'start again\n'); assert.deepEqual(await look(), ['E1 as taken: inputs/a.log:2 (the quoted lines are the same, and something else in the file changed)']); put(t.dir, 'inputs/a.log', 'boot\nload\n' + log); assert.deepEqual(await look(), ['E1 as taken: inputs/a.log:2 (the quoted lines are the same and stand at 4 now, because something else in the file changed)'])
    await t.add({ evidence: [{ id: 'E3', kind: 'log', path: 'inputs/a.log', lines: '3-4', expect: 'order', fact: 'f', origin: 'ops' }] }); put(t.dir, 'inputs/a.log', 'boot\n' + log); assert.equal((await look()).at(-1), 'E3 as taken: inputs/a.log:3-4 (the quoted lines are the same and stand at 2-3 now, because something else in the file changed)')
    // Two lines that read the same tell nobody which of them was meant.
    put(t.dir, 'inputs/a.log', 'boot\nload\n' + log + log); assert.deepEqual(await look(), ['E1 changed: inputs/a.log:2', 'E3 as taken: inputs/a.log:3-4 (the quoted lines are the same, and something else in the file changed)']); put(t.dir, 'inputs/a.log', log.replace('12', '13')); assert.equal((await look())[0], 'E1 changed: inputs/a.log:2'); put(t.dir, 'inputs/a.log', 'boot\nload\n' + log)
    // The words that the commit took away stand below another name now. Below their own name they would take the change back.
    put(root, 'compose.yml', yml('1.5', '  legacy:\n    image: registry.example/shipping:1.4\n    restart: always\n')); assert.ok(!(await look()).some(row => row.startsWith('E2'))); put(root, 'compose.yml', yml('1.4')); assert.match((await look())[1], /^E2 changed: compose\.yml/)
  })

  test('a report names the quotations that changed, and no draft tells an outsider the old state', async () => {
    const code = more => `function fee(total) {\n${more}  if (total >= limit) return 0\n  return 550\n}\n`, root = project({ 'src/fee.js': code(''), 'limit.conf': 'limit = 8000\n', 'other.conf': 'color = red\n', 'rank.conf': 'rank = gold\n', 'area.conf': 'area = all\n' }), t = await open(root), draft = () => t.do('report', '--for', 'external'), stops = pattern => t.refuse(pattern, 'report', '--for', 'external')
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'When is it free?', plain: 'From 8,000 yen on', answer: 'C1', checks: [{ id: 'K1', text: 'the rank', by: ['C2'] }, { id: 'K2', text: 'the shop' }] }, { id: 'Q2', type: 'explain', text: 'And abroad?', checks: [{ id: 'K1', text: 'the fee', by: ['C4'] }] }], gaps: [{ id: 'G1', q: 'Q1', text: 'the screen', needs: 'ask', effect: 'The screen may hold another value' }, { id: 'G2', q: 'Q1', text: 'the area', needs: 'look', by: ['C3'] }],
      claims: [{ id: 'C1', q: 'Q1', text: 'It is free from 8000 on', supports: ['E1', 'E2'] }, { id: 'C2', q: 'Q1', text: 'Every rank pays', supports: ['E4'] }, { id: 'C3', q: 'Q1', text: 'It is so everywhere', supports: ['E5'] }, { id: 'C4', q: 'Q2', text: 'It is red there', supports: ['E3'] }],
      evidence: [{ id: 'E1', path: 'src/fee.js', lines: 2, expect: 'limit', fact: 'f' }, { id: 'E2', path: 'limit.conf', lines: 1, expect: '8000', fact: 'f' }, { id: 'E3', path: 'other.conf', lines: 1, expect: 'color', fact: 'f' }, { id: 'E4', path: 'rank.conf', lines: 1, expect: 'gold', fact: 'f' }, { id: 'E5', path: 'area.conf', lines: 1, expect: 'area', fact: 'f' }] })
    assert.match(await draft(), /^draft /m); assert.doesNotMatch(await t.do('report'), /^E\d /m)
    // Nothing in the answer rests on the color. Another question does, but it has no answer yet, so the draft does not speak of it.
    put(root, 'other.conf', 'color = blue\n'); assert.match(await draft(), /^E3 changed: other\.conf:1$/m); assert.match(await t.do('report'), /^E3 changed: other\.conf:1$/m)
    put(root, 'limit.conf', 'limit = 9000\n'); await stops(/so the draft would tell the old state\. Quote these places again, write the answer anew, and make the draft again:\nE2 changed: limit\.conf:1$/m); assert.match(await t.do('report'), /^E2 changed: limit\.conf:1\nE3 changed: other\.conf:1$/m)
    put(root, 'limit.conf', 'limit = 8000\n'); put(root, 'src/fee.js', code('  if (closed) return 990\n')); await stops(/^E1 around: src\/fee\.js:2 -> src\/fee\.js:3 \(/m); assert.match(await t.do('report'), /^E1 around: /m)
    // What the answer does not cite can turn it over as well: a point that was checked, and one that was closed later.
    put(root, 'src/fee.js', code('')); put(root, 'rank.conf', 'rank = none\n'); await stops(/^E4 changed: rank\.conf:1$/m); put(root, 'rank.conf', 'rank = gold\n'); put(root, 'area.conf', 'area = Tokyo\n'); await stops(/^E5 changed: area\.conf:1$/m); put(root, 'area.conf', 'area = all\n')
    // A line that only went to another place says the same.
    put(root, 'src/fee.js', '// 1\n// 2\n' + code('')); assert.match(await draft(), /^draft /m)
  })

  test('an objection that was answered may change, but not what answered it', async () => {
    const root = project({ 'limit.conf': 'limit = 8000\n', 'legacy.conf': 'limit = 5000\n', 'load.js': "load('limit.conf')\n" }), t = await open(root), at = (id, path, expect) => ({ id, path, lines: 1, expect, fact: 'f' })
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'When is it free?', plain: 'From 8,000 yen on', answer: 'C1' }], gaps: [{ id: 'G1', q: 'Q1', text: 'the screen', needs: 'ask', effect: 'The screen may hold another value' }], evidence: [at('E1', 'limit.conf', '8000'), at('E2', 'legacy.conf', '5000'), at('E3', 'load.js', 'load')], claims: [{ id: 'C1', q: 'Q1', text: 'It is free from 8000 on', supports: ['E1'], against: ['E2'], settled: [{ against: 'E2', by: ['E3'], why: 'nobody loads it' }] }] })
    put(root, 'legacy.conf', '# see limit.conf\n'); assert.match(await t.do('report', '--for', 'external'), /^draft .+\nE2 changed: legacy\.conf:1$/m)
    put(root, 'load.js', "load('legacy.conf')\n"); await t.refuse(/so the draft would tell the old state\..+\nE3 changed: load\.js:1$/m, 'report', '--for', 'external')
  })

  test('what was quoted before it was committed may be told to outsiders once it is', async () => {
    const root = project({ 'limit.conf': 'limit = 5000\n' }); put(root, 'limit.conf', 'limit = 8000\n'); const t = await open(root), stops = () => t.refuse(/^Q1 rests on lines that are not committed: E1\. The reader has another version\./m, 'report', '--for', 'external')
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'When is it free?', plain: 'From 8,000 yen on', answer: 'C1' }], gaps: [{ id: 'G1', q: 'Q1', text: 'the screen', needs: 'ask', effect: 'The screen may hold another value' }], claims: [{ id: 'C1', q: 'Q1', text: 'It is free from 8000 on', supports: ['E1'] }], evidence: [{ id: 'E1', path: 'limit.conf', lines: 1, expect: '8000', fact: 'f' }] })
    await stops(); commit(root, 'raise it'); assert.match(await t.do('report', '--for', 'external'), /^draft /m)
    // Somebody works on that file again. The quoted line is the same, and what the reader has is not what lies here.
    put(root, 'limit.conf', 'limit = 8000\nmode = test\n'); await stops()
  })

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
    for (const pattern of [/^C1 needs another look: E3 changed$/m, /^C2 needs another look: E4 changed$/m, /^Q3 needs another look: S1 changed\. No claim cites it, but it guards the answer$/m, /^Q1 open refuted against/m, /^Q2 answered likely against/m, /^Q3 partial likely against/m]) assert.match(out, pattern)
    assert.doesNotMatch(out, /no claim is affected|\b0 (?:new )?file\(s\)/)
    // A finished report says what was true at the time. It is not replaced by one without an answer.
    const finished = t.read('report.md')
    await t.refuse(/report\.md is kept, because the sources changed after it was made \(E3 changed, E4 changed, S1 changed\) and Q1 would fall to refuted, Q2 would fall to likely, Q3 would fall to likely\. [\s\S]*--previous [\s\S]*\+ app\.Release\.config:1/, 'report')
    assert.equal(t.read('report.md'), finished)
    // Without one, the report does not repeat an answer that the new lines may have overturned.
    rmSync(join(t.dir, 'report.md'))
    assert.match(await t.do('report'), /^S1 2 -> 3 hit\(s\)$[\s\S]*Add the same searches again[\s\S]*^Q3 partial likely$/m)
    assert.match(t.read('report.md'), /検索 S1 の結果が、記録したときと変わっている/)
  })

  test('ledgers written by the first published format stay readable', async () => {
    const root = project({ '.gitignore': '/.agent/.local/\nlocal.json\n' }), id = '20260101_01_first-format', dir = join(root, '.agent/.local/work', id)
    cpSync(join(import.meta.dirname, 'fixtures/ledger-v1'), dir, { recursive: true })
    // That format did not name what Git ignores, so an ignored file is no news.
    put(root, 'local.json', '{}\n')
    // Nor did it record what stands around a line, so nobody says that nothing there changed, and the level says so too.
    assert.match(await ok(root, 'show', '--task', id), /Q1 \[explain\] answered likely\n {2}When is shipping free\?\n {2}C1 likely \| an older version of the plugin recorded E1, so nobody can tell whether what stands around it changed\. Read it, then record it again under a new ID\n {4}Members always ship free \[E1 src\/Shipping\.cs:4-6\]\n/)
    assert.match(await ok(root, 'recheck', '--task', id), /1 evidence, 1 scan\(s\) compared\nE1 same: src\/Shipping\.cs:4-6 \(an older version of the plugin recorded it, so the lines around it cannot be compared\)\nS1 was recorded by an older version of the plugin, and nobody can tell here whether something around its lines changed in 2 file\(s\): app\.config, src\/Shipping\.cs\nnot compared: C1 \(E1\)\. .+ older version .+\nno claim is affected by the files, as far as .+\n.+\nQ1 answered likely against the current files\n/)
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
    for (const newer of [{ format: 99 }, { rules: 99 }, { reading: 99 }]) { reseal(newer); for (const command of ['show', 'recheck', 'report']) await fails(/this ledger was written by a newer version of the plugin\. Update the plugin on this machine/, root, command, '--task', id) }
  })

  // Made by fixtures/make.mjs with the version that was published first. Whoever changes what a review is tied to, or how lines are read, hears of it here.
  test('confirmed answers of a published version stay confirmed, until something changes that they rest on', async () => {
    const root = project(), id = '20260102_01_ledger-v2', run = (...args) => ok(root, ...args, '--task', id), kinds = ['explain', 'impact', 'cause']; cpSync(join(import.meta.dirname, 'fixtures/ledger-v2'), join(root, '.agent/.local/work', id), { recursive: true })
    const shown = await run('show'); kinds.forEach((kind, i) => assert.match(shown, new RegExp(`^Q${i + 1} \\[${kind}\\] answered confirmed$`, 'm'))); assert.doesNotMatch(shown, /level rules|older version|todo/)
    const same = await run('recheck'); assert.match(same, /^3 evidence, 2 scan\(s\) compared\nE3 as taken: inputs\/app\.out:2 \(log, the server\)$/m); for (const n of [1, 2]) assert.match(same, new RegExp(`^Q${n} answered confirmed against the current files$`, 'm')); await run('report')
    put(root, 'src/Shipping.cs', source.replace('if (member) return 0;', 'if (member && open) return 0;')); const later = await run('recheck'); assert.match(later, /^E1 changed: src\/Shipping\.cs:4-6$/m); for (const line of [/^Q1 open guess against the current files$/m, /^Q2 answered confirmed against the current files$/m, /^Q3 answered likely as far as it was compared\./m]) assert.match(later, line)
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
    // No commit holds this one. The seal tells whether it changed, and where nobody can read the seal, the result says so.
    put(root, 'local.yml', 'password: local-value-1\n')
    await t.add({ evidence: [{ id: 'E6', path: 'local.yml', lines: 1, expect: 'password', fact: 'f' }] })
    assert.doesNotMatch(await t.do('recheck'), /^E6/m); put(root, 'local.yml', 'password: local-value-2\n'); assert.match(await t.do('recheck'), /^E6 changed: local\.yml:1 \(a hidden value changed\)$/m)
    handOn(t); for (const n of [1, 2]) { put(root, 'local.yml', `password: local-value-${n}\n`); assert.match(await t.do('recheck'), /^E6 same: local\.yml:1 \(its hidden part cannot be compared\)$/m) }
  })

  test('a claim that was written anew is named only in its new words', async () => {
    const root = project(), t = await open(root); await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }], claims: [{ ...base.claims[0], supports: ['E1', 'S1'] }] }); await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'weakened', { note: 'only members' })] }); await t.add({ questions: [{ id: 'Q1', answer: 'C2' }], claims: [{ id: 'C2', q: 'Q1', replaces: 'C1', text: 'Members ship free, others from 5000', supports: ['E1'] }] })
    put(root, 'src/Shipping.cs', source.replace('550', '600')); const out = await t.do('recheck'); assert.match(out, /^C2 needs another look: E1 changed\n {2}C2: Members ship free, others from 5000$/m); assert.doesNotMatch(out, /^C1/m)
    // The search is cited by nobody but the old words, so it guards the answer like any other.
    put(root, 'src/Shipping.cs', source); put(root, 'app.Release.config', '<add key="FreeLimit" value="9000" />\n'); assert.match(await t.do('recheck'), /^Q1 needs another look: S1 changed\. No claim cites it, but it guards the answer$/m)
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

  test('a quotation is followed into a file that got another name', async () => {
    const root = project(), t = await open(root)
    await t.add(base)
    git(root, 'mv', 'src/Shipping.cs', 'src/Fee.cs'); commit(root, 'rename')
    assert.match(await t.do('recheck'), /^E1 around: src\/Shipping\.cs:4-6 -> src\/Fee\.cs:4-6 \(the file was moved or renamed\)$/m)
  })

  test('a report is not replaced when nobody can tell any more whether its answer holds', async () => {
    const root = project(), t = await open(root); await t.add(base); await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^Q1 .* answered confirmed$/m); await t.do('report')
    rewrite(t, ledger => { for (const key of ['unit', 'scope', 'rest', 'whole']) delete ledger.evidence[0][key] }); assert.match(await t.do('recheck'), /^Q1 answered confirmed against the current files$/m)
    // The version that was quoted is read once more. Without it nobody can tell.
    put(root, 'src/Shipping.cs', source + '// more\n'); assert.match(await t.do('recheck'), /^src\/Shipping\.cs has other remarks, blanks or looks than before, as far as anybody can tell, outside E1$/m); rewrite(t, ledger => { ledger.evidence[0].commit = '1'.repeat(40) }); assert.match(await t.do('recheck'), /^E1 same: src\/Shipping\.cs:4-6 \(an older version of the plugin recorded it, .+\)$/m)
    await t.refuse(/report\.md is kept, because nobody can tell whether the sources changed after it was made \(E1 cannot be compared\) and Q1 would fall to likely\./, 'report')
  })

  test('an answer that rests on the earlier wording of a claim is affected as well', async () => {
    const root = project({ 'a.js': 'fee(5000)\nrate(1)\n' }), t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q', answer: 'C3' }], evidence: [{ id: 'E1', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }, { id: 'E2', path: 'a.js', lines: 2, expect: 'rate', fact: 'f' }], claims: [{ id: 'C1', q: 'Q1', text: 'one', supports: ['E1'] }, { id: 'C3', q: 'Q1', text: 'the answer', supports: ['C1', 'E2'] }] })
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1'); await t.add({ reviews: [{ brief: 'B1', target: 'C1', verdict: 'weakened', tried: ['t'], opened: ['a.js:1'], note: 'n' }] }); await t.add({ claims: [{ id: 'C2', q: 'Q1', text: 'one, for guests', supports: ['E1'], replaces: 'C1' }] })
    put(root, 'a.js', 'fee(8000)\nrate(1)\n'); const out = await t.do('recheck'); assert.match(out, /^C3 needs another look: rests on C1, which was written anew \(E1 changed\)$/m); assert.match(out, /^C2 needs another look: E1 changed$/m); assert.doesNotMatch(out, /^C1 needs another look|no claim is affected/m)
  })

  test('a file that another program holds open is named, and the rest is still compared', async context => {
    const root = project({ 'a.js': 'fee(1)\n', 'b.js': 'fee(2)\n' }), t = await open(root), full = join(root, 'a.js'); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 1, expect: 'fee', fact: 'f' }, { id: 'E2', path: 'b.js', lines: 1, expect: 'fee', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'fee' }] })
    if (process.platform === 'win32') {
      const holder = spawn('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', '$f = [IO.File]::Open($env:HELD, "Open", "Read", "None"); "ready"; Start-Sleep 60'], { env: { ...process.env, HELD: full }, stdio: ['ignore', 'pipe', 'ignore'] }); context.after(() => holder.kill()); await once(holder.stdout, 'data')
    } else if (process.getuid()) chmodSync(full, 0)
    if (canRead(full)) return context.skip('nothing is closed to this user')
    put(root, 'b.js', 'fee(3)\n'); const out = await t.do('recheck'); assert.match(out, /^E1 missing: a\.js:1 \(this file cannot be opened now\. .+\)$/m); assert.match(out, /^E2 changed: b\.js:1$/m); assert.match(out, /^S1 cannot read 1 more file\(s\): a\.js \(cannot be opened\)$/m)
    for (const args of [['E1'], ['S1', '--path', 'a.js']]) assert.match(await t.do('history', '--since', ...args), /^a\.js: this file cannot be opened now\. /)
  })

  test('a folder that may not be entered any more closes only what lies in it', async context => {
    const root = project({ 'closed/a.js': 'fee(1)\n', 'b.js': 'fee(2)\n' }), t = await open(root), folder = join(root, 'closed'); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'closed/a.js', lines: 1, expect: 'fee', fact: 'f' }, { id: 'E2', path: 'b.js', lines: 1, expect: 'fee', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'fee' }] })
    if (process.platform === 'win32') {
      const user = process.env.USERNAME; context.after(() => execFileSync('icacls', [folder, '/remove:d', user], { stdio: 'ignore' })); execFileSync('icacls', [folder, '/deny', `${user}:(OI)(CI)(F)`], { stdio: 'ignore' })
    } else if (process.getuid()) { context.after(() => chmodSync(folder, 0o755)); chmodSync(folder, 0) }
    if (canRead(join(folder, 'a.js'))) return context.skip('nothing is closed to this user')
    put(root, 'b.js', 'fee(3)\n'); const out = await t.do('recheck'); assert.match(out, /^E1 missing: closed\/a\.js:1 \(this file cannot be opened now\. .+\)$/m); assert.match(out, /^E2 changed: b\.js:1$/m)
    assert.match(await t.do('history', '--since', 'E1'), /^closed\/a\.js: this file cannot be opened now\. /); assert.match(await t.do('history', '--since', 'E2'), /^\+ +1 fee\(3\)$/m)
  })

  test('a quotation from a version follows a file that only got another name', async () => {
    const text = limit => `function fee(total) {\n  return total >= ${limit} ? 0 : 550\n}\n` + Array.from({ length: 9 }, (_, i) => `step(${i})\n`).join(''), root = project({ 'src/fee.js': text(5000) }); git(root, 'tag', 'v1'); const t = await open(root), quote = (id, at) => ({ id, path: 'src/fee.js', lines: 2, expect: '5000', fact: 'f', ...(at && { at }) })
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [quote('E1', 'v1'), quote('E2', 'main'), quote('E3')] }); git(root, 'mv', 'src/fee.js', 'src/shipping.js'); commit(root, 'rename')
    let out = await t.do('recheck'); assert.match(out, /^E1 as taken: src\/fee\.js:2 \(pinned to \w{8}, and the file is src\/shipping\.js now\)\nE2 around: src\/fee\.js:2 -> src\/shipping\.js:2 \("main" is \w{8} now, the file was moved or renamed\)\nE3 around: src\/fee\.js:2 -> src\/shipping\.js:2 \(the file was moved or renamed\)$/m)
    assert.match(await t.do('history', '--since', 'E1'), /^src\/fee\.js, \w{10} -> src\/shipping\.js\nnothing in it is different$/m); assert.match(await t.do('history', '--since', 'E2'), /^src\/fee\.js, \w{10} -> \w{10} src\/shipping\.js\nnothing in it is different$/m)
    put(root, 'src/shipping.js', text(8000)); commit(root, 'raise'); out = await t.do('recheck'); assert.match(out, /^E1 as taken: .+, and the current files differ from it\)\nE2 changed: src\/fee\.js:2 \("main" is \w{8} now\)$/m); assert.match(await t.do('history', '--since', 'E2'), /^\+ +2 {3}return total >= 8000 \? 0 : 550$/m)
    git(root, 'rm', '-q', 'src/shipping.js'); commit(root, 'gone'); assert.match(await t.do('recheck'), /^E2 missing: src\/fee\.js:2 \("main" is \w{8} now\)$/m); assert.match(await t.do('history', '--since', 'E2'), /^src\/fee\.js: \w{10} has no src\/fee\.js any more$/m)
  })

  test('a folder without Git is searched, quoted and compared as well', async context => {
    const root = realpathSync(mkdtempSync(join(tmpdir(), 'inv-plain-'))); context.after(() => rmSync(root, { recursive: true, force: true, maxRetries: 10 }))
    const value = ['s3cr', 'etValue'].join(''), text = 'const conf = {\n  apiKey: "' + value + '"\n}\nfunction fee(total) {\n  audit(total)\n  return total >= 5000 ? 0 : 550\n}\n'; put(root, 'conf.js', text)
    const t = await open(root), look = async now => { put(root, 'conf.js', now); return t.do('recheck') }; assert.match(t.out, /^base none \(not a Git repository\)$/m)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'Free from?', answer: 'C1' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 6, expect: '5000', fact: 'free from 5000' }], scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'out', reason: 'a setting' }], claims: [{ id: 'C1', q: 'Q1', text: 'Free from 5000', supports: ['E1'] }] })
    // Handed on, and without a version to compare with, nobody can tell whether a hidden value is the same.
    assert.match(await look(text), /^nothing changed$/m); assert.match(await look(text.replace(value, value + 9)), /^conf\.js holds another hidden value than before, outside E1$/m); handOn(t)
    const same = await look(text); assert.match(same, /^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m); assert.match(same, /^S1 finds lines in 1 file\(s\) with hidden values, and nobody can tell here/m); assert.match(same, /^no claim is affected/m)
    const beside = await look(text.replace('apiKey', 'timeout: 1,\n  apiKey')); assert.match(beside, /^conf\.js changed outside the function or section around E1\nconf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1\nS1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.js\nS1 finds lines in 1 file\(s\) with hidden values, and nobody can tell here whether one of the values changed: conf\.js$/m); assert.match(beside, /^To see what changed: history --since E1, .+\. Whether an answer rests on what changed elsewhere cannot be told here$/m)
    const shown = await t.do('history', '--since', 'E1'); assert.match(shown, /^conf\.js: this folder has no history\nrecorded in E1:\n {6}6 {3}return total >= 5000 \? 0 : 550\nthe file as it is now:\n@@ line 1\n {6}1 const conf = \{\n {6}2 {3}timeout: 1,\n {6}3 {3}apiKey: "\*{4}"\n/m); assert.ok(!shown.includes(value))
    assert.match(await look(text.replace('audit(total)', 'total = 0')), /^E1 around: conf\.js:6 /m); assert.match(await look(text.replace('5000', '8000')), /^E1 changed: conf\.js:6$/m)
    // So a line that an older version of the plugin ruled out is judged again, also when the file is the same.
    put(root, 'conf.js', text); age(t, 3); assert.match(await t.add({ scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }] }), /^S1 1 hit\(s\), 1 file\(s\) searched, 1 new/m)
  })

  test('whoever shows, reports or sends an answer hears of a change elsewhere in the quoted file', async () => {
    const root = project(), t = await open(root), told = /^src\/Shipping\.cs changed outside the function or section around E1$/m
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', plain: '会員は送料無料です' }] }); await t.do('brief', '--for', 'claim-refuter'); await t.add({ reviews: [result('B1', 'C1', 'upheld')] }); await t.do('report'); assert.doesNotMatch(await t.do('show'), told); assert.doesNotMatch(t.read('report.md'), /ほかの所（すぐ/); await t.do('report', '--for', 'external'); assert.doesNotMatch(t.read('report-external.md'), /ほかの所/)
    put(root, 'src/Shipping.cs', source.replace('}\n}\n', '}\n  decimal Rate = 2;\n}\n'))
    for (const out of [await t.do('show'), await t.do('report'), await t.do('report', '--for', 'external')]) assert.match(out, told)
    // Whoever sends the draft reads it there, without the name of the file.
    assert.match(t.read('report-external.md'), /^> 調べたあとで、根拠のあるファイルか、検索で見つけた行のあるファイルの、ほかの所が変わっている。/m); assert.doesNotMatch(t.read('report-external.md'), /Shipping/)
    assert.match(t.read('report.md'), /^- 記録したあとに、根拠か検索の行と同じファイルの、ほかの所（すぐ隣の行のこともある）が変わっている: `src\/Shipping\.cs`（E1）。答えに関わるかどうかは、差分を見て確かめる必要がある$/m)
    // The same goes for the lines that a search has found, and one file is named once.
    await t.add({ scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }], evidence: [{ ...fee, id: 'E2' }], claims: [{ id: 'C2', q: 'Q1', text: 'Members always ship free, wherever the limit is read', supports: ['E2', 'S1'] }], questions: [{ id: 'Q1', answer: 'C2' }] })
    put(root, 'src/Shipping.cs', source.replace('}\n}\n', '}\n  decimal Rate = 3;\n}\n')); await t.do('report'); assert.match(t.read('report.md'), /ほかの所（すぐ隣の行のこともある）が変わっている: `src\/Shipping\.cs`（E1, E2, S1）。/)
    // A remark alone does not change an answer, so the report keeps quiet about it.
    put(root, 'src/Shipping.cs', source.replace('}\n}\n', '}\n  decimal Rate = 2;\n}\n').replace('// free from 5000', '// free from there on')); await t.do('report'); assert.doesNotMatch(t.read('report.md'), /ほかの所（すぐ/); const out = await t.do('recheck')
    assert.match(out, /^src\/Shipping\.cs has other remarks, blanks or looks than before, as far as anybody can tell, outside E2$/m); assert.match(out, /^S1 finds its lines unchanged in 1 file\(s\) with other remarks, blanks or looks than before, as far as anybody can tell: src\/Shipping\.cs$/m)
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
      assert.match(out, /^not compared: C1 \(E1\)\. These rest on[^\n]*\nno claim is affected by the files\nQ1 answered likely as far as it was compared\. Not compared with today: E1$/m)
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
    assert.match(await t.do('recheck'), /^src\/Shipping\.cs changed outside the function or section around E1\nno claim is affected, as far as the lines around the quotations tell\nTo see what changed: history --since E1, .+\nQ1 answered confirmed against the current files$/m)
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

  test('a file that nobody can read any more does not close the ledger', async () => {
    // Shift_JIS, and later a line of UTF-8 in it.
    const jp = Buffer.from([0x2f, 0x2f, 0x20, 0x91, 0x97, 0x97, 0xbf, 0x0a]), root = project({ 'a.cs': Buffer.concat([jp, Buffer.from('int limit = 5000;\n')]) })
    put(root, 'a.cs', Buffer.concat([jp, Buffer.from('int limit = 8000;\n')])); const sha = commit(root, 'raise'), t = await open(root)
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: sha, path: 'a.cs', expect: '8000', fact: 'f' }] })
    put(root, 'a.cs', Buffer.concat([Buffer.from('// 値引きの対応を追加した\n'), ...Array(12).fill(jp), Buffer.from('int limit = 8000;\n')]))
    assert.match(await t.do('recheck'), /^E2 missing: a\.cs \(cannot decode this file/m)
    await t.do('show'); await t.do('report')
  })

  test('at the end stand the words of each answer and the places it rests on, with the numbers of today', async () => {
    const root = project(), t = await open(root), long = 'Members pay nothing. '.repeat(12).trim()
    await t.add({ ...base, questions: [{ ...q, answer: 'C2' }, { id: 'Q2', type: 'explain', text: 'And there?' }], evidence: [fee, { id: 'E2', path: 'docs/spec.md', lines: 1, expect: '5000', fact: 'f' }, { id: 'E3', kind: 'person', who: 'Shop owner', when: '2026-12-01', quote: 'yes', fact: 'f' }], claims: [base.claims[0], { id: 'C2', q: 'Q1', text: long, supports: ['C1', 'E2', 'E3'] }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] })
    assert.match(await t.do('recheck'), /^Q1 partial likely as far as it was compared\. Not compared with today: E3\n {2}C2: (?:Members pay nothing\. ){9}Members pay…\n {2}rests on E1 src\/Shipping\.cs:4-6, E2 docs\/spec\.md:1, E3 Shop owner\nQ2 open against the current files\nThe old/m)
    // The line went two lines down, and the other one has other words now. Whoever is affected is told in words as well, once.
    put(root, 'src/Shipping.cs', '// a\n// b\n' + source); put(root, 'docs/spec.md', 'free from 8000\n'); const out = await t.do('recheck')
    assert.match(out, /^C2 needs another look: E2 changed\n {2}C2: Members/m); assert.equal(out.match(/ {2}C2: /g).length, 1); assert.match(out, /^ {2}rests on E1 src\/Shipping\.cs:6-8, E2 docs\/spec\.md:1 \(changed\), E3 Shop owner$/m)
    // So does "show", for every claim that still counts.
    await t.add({ claims: [{ id: 'C3', q: 'Q1', text: 'Members never pay', supports: ['E1'], replaces: 'C1' }] }); assert.match(await t.do('show'), /^Q1 \[explain\] .+\n {2}When is shipping free\?\n {2}C1 replaced by C3\n {2}C2 .+\n {4}(?:Members pay nothing\. ){9}Members pay… \[C1, E2 docs\/spec\.md:1 \(changed\), E3 Shop owner\]\n {2}C3 .+\n {4}Members never pay \[E1 src\/Shipping\.cs:6-8\]\nQ2 /m)
  })

  test('pages and statements are named as not compared', async () => {
    const t = await open(project()), web = { id: 'E2', kind: 'web', url: 'https://docs.example.com/a', title: 'Doc', quote: 'Supported since 2.0', accessed: '2026-12-01', fact: 'f' }
    await t.add({ ...base, questions: [{ ...q, official: ['docs.example.com'], answer: 'C2' }], evidence: [fee, web], claims: [base.claims[0], { id: 'C2', q: 'Q1', text: 'A supports it', supports: ['E2'] }] })
    assert.match(await t.do('recheck'), /^not compared: C2 \(E2\)\. These rest on pages, statements, results, data or a fixed version\. To speak about today, take them again\nno claim is affected by the files\nQ1 answered likely as far as it was compared\. Not compared with today: E2$/m)
    // A claim that was written again is no longer named.
    await t.do('brief', '--for', 'source-researcher', '--targets', 'C2'); await t.add({ reviews: [{ brief: 'B1', target: 'C2', verdict: 'weakened', tried: ['t'], opened: ['https://docs.example.com/a'], note: 'n' }] }); await t.add({ questions: [{ id: 'Q1', answer: 'C3' }], claims: [{ id: 'C3', q: 'Q1', text: 'A supports it since 2.0', supports: ['E2'], replaces: 'C2' }] })
    assert.match(await t.do('recheck'), /^not compared: C3 \(E2\)\. /m)
  })
})
