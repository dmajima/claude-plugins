// Old investigations against the present state of the repository.
import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { chmodSync, cpSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { lineOf } from '../../plugins/investigation/references/scripts/ledger/change.mjs'
import { openRepository } from '../../plugins/investigation/references/scripts/ledger/git.mjs'
import { READING } from '../../plugins/investigation/references/scripts/ledger/outline.mjs'
import { base, commit, fails, fee, git, handOn, ok, open, project, put, q, result, source } from './helper.mjs'

// Give the hits of a ledger the form that an older version of the plugin wrote: digests of another reading, and none of the program alone.
const sum = text => createHash('sha256').update(text).digest('hex')
function age(t, reading) {
  const rows = readFileSync(join(t.dir, t.ledger().hits), 'utf8').replace(new RegExp(`"(scope|file)":"${READING}:`, 'g'), `"$1":"${reading}:`).replace(/,"code":"[^"]*"/g, ''), hits = `hits-${sum(rows).slice(0, 12)}.jsonl`
  writeFileSync(join(t.dir, hits), rows); rewrite(t, ledger => { ledger.hits = hits })
}
function rewrite(t, change) {
  const next = t.ledger(); change(next); writeFileSync(join(t.dir, 'investigation.json'), JSON.stringify({ ...next, seal: sum(JSON.stringify({ ...next, seal: undefined })) }, null, 2) + '\n')
}

describe('recheck', { concurrency: 8 }, () => {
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

  test('hiding rules, environment files and missing repositories do not look like changes', async () => {
    const value = ['s3cr', 'etValue'].join(''), root = project({ 'conf.cs': `Connect("${value}", FreeLimit);\nnext();\n` })
    put(root, '.env', `API_KEY=${value}\n`)
    const other = project({ 'api/b.cs': 'FreeLimit in api\n' }), t = await open(root)
    await t.add({ ...base, questions: [...base.questions, { id: 'Q2', type: 'explain', text: 'And there?', answer: 'C2' }], claims: [...base.claims, { id: 'C2', q: 'Q2', text: 'the api has a limit', supports: ['E3', 'S2'] }], repos: [{ name: 'api', root: other }], evidence: [fee, { id: 'E2', path: 'conf.cs', lines: 1, expect: 'Connect', fact: 'f' }, { id: 'E3', repo: 'api', path: 'api/b.cs', lines: 1, expect: 'in api', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }, { id: 'S2', q: 'Q2', repo: 'api', find: 'in api' }], sort: [{ q: 'Q2', repo: 'api', match: '**', as: 'in', label: 'use' }] })
    await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C2', 'upheld')] }), /^ {2}C2 confirmed$/m)
    assert.ok(t.ledger().evidence[1].excerpt.includes('****'))
    rmSync(join(root, '.env'))
    assert.match(await t.do('recheck'), /3 evidence, 2 scan\(s\) compared\nnothing changed/)
    rmSync(other, { recursive: true, force: true })
    // What is not here did not change. Nobody can tell, and whatever rests on it is no longer certain. A text for somebody outside does not leave it out silently.
    await t.refuse(/E3, S2 speak\(s\) of a repository that is not here, so nobody can tell whether the answer still holds\. Give its place under "repos" with "add", and make the draft again/, 'report', '--for', 'external')
    const away = await t.do('recheck')
    assert.match(away, /^E3 not compared: \[api\] api\/b\.cs:1 \(repository "api" is not available here\)$[\s\S]*^S2 not compared: repository "api" is not available here$/m); assert.match(away, /^not compared: C2 \(E3, S2\)\. .+, or on a repository that is not here\. .+\nno claim is affected by the files\n[^]*\nQ2 answered likely against the current files\n {2}C2: the api has a limit\n {2}rests on E3 \[api\] api\/b\.cs:1 \(not compared\), S2 search for "in api"$/m)
    assert.match(await t.do('show'), /^ {2}C2 likely \| the repository of E3 is not available here, so nothing was compared\. Give that folder a name under "repos" again$/m)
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
    assert.match(out, /^S1 cannot read 1 more file\(s\): data\.sql \(too large\)$/m)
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
    // The words are the same everywhere. One left its comment, one went to a method that is called, and one got a condition.
    put(root, 'a.cs', file('    OldFee.Run(2);\n', '', '//', '//')); put(root, 'b.cs', 'class B {\n  void Use(int more) {\n    if (more > 0) {\n      OldFee.Run(3);\n    }\n  }\n}\n')
    const out = await t.do('recheck')
    assert.match(out, /^S1 3 -> 3 hit\(s\)\n {2}~ a\.cs:3 OldFee\.Run\(2\); \(in another function, section or entry now\)\n {2}~ a\.cs:8 OldFee\.Run\(1\); \(no longer in a comment\)\n {2}~ b\.cs:4 OldFee\.Run\(3\); \(under other lines now, such as a new condition\)$/m)
    assert.match(out, /^Q1 needs another look: S1 changed/m)
    assert.match(await t.add({ scans }), /^S1 3 hit\(s\), \d+ file\(s\) searched, 3 new/m)
    // From now on the condition belongs to its place, whatever somebody decides about it.
    await t.add({ sort: [{ q: 'Q1', match: 'b.cs', as: 'in', label: 'call' }] }); assert.doesNotMatch(await t.do('recheck'), /~ b\.cs/)
    assert.match(await t.do('show', '--q', 'Q1'), /^ {2}8: OldFee\.Run\(1\);$/m)
    // In a method of another name it is another use, also for a line that belongs to the question.
    put(root, 'b.cs', 'class B {\n  void Other(int more) {\n    if (more > 0) {\n      OldFee.Run(3);\n    }\n  }\n}\n'); assert.match(await t.do('recheck'), /^ {2}~ b\.cs:4 OldFee\.Run\(3\); \(in another function, section or entry now\)$/m)
    assert.match(await t.add({ scans }), /^S1 3 hit\(s\), \d+ file\(s\) searched, 1 new/m); assert.match(await t.do('show', '--q', 'Q1', '--state', 'in'), /Q1 in: 0 hit\(s\)/)
  })

  test('a search tells that the files of its lines changed, that a long line did, and what an older version did not record', async () => {
    const long = 'const sql = "SELECT id FROM orders WHERE free_limit <= total ' + Array.from({ length: 40 }, (_, i) => `AND c${i} = ${i}`).join(' ') + ' AND member = 1"\n', old = 'function old() {\n  if (false) {\n    use(free_limit)\n  }\n}\n'
    const root = project({ 'src/a.js': long, 'src/b.js': old, 'src/c.js': 'use(free_limit)\nrun(1)\n' }), t = await open(root), scans = [{ id: 'S1', q: 'Q1', find: 'free_limit' }, { id: 'S2', q: 'Q1', find: 'freeLimit' }]
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?', answer: 'C1' }], scans, sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }, { q: 'Q1', match: 'src/b.js', as: 'out', reason: 'never runs' }], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'two places', supports: ['S1', 'S2'] }] })
    await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^ {2}C1 confirmed$/m); assert.match(await t.do('show'), /\(the searches were not run again\. recheck and report do that\)$/m)
    put(root, 'src/c.js', '// a\nuse(free_limit)\nrun(2)\n'); let out = await t.do('recheck')
    assert.match(out, /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: src\/c\.js$/m); assert.match(out, /^no claim is affected, as far as the lines around the quotations tell\nTo see what changed: history --since E1, or history --since S1 --path <file>\. Whether an answer rests on what changed elsewhere cannot be told here$/m)
    // The list of the report names the lines where they are now.
    await t.do('report'); assert.match(t.read('report.md'), /\| `src\/c\.js:2` \|/)
    // One blank line at the end of a file is told, and it is no other value and no other program.
    put(root, 'src/c.js', 'use(free_limit)\nrun(1)\n\n'); assert.match(await t.do('recheck'), /^S1 finds its lines unchanged in 1 file\(s\) with other remarks, blanks or looks than before, as far as anybody can tell: src\/c\.js$/m); put(root, 'src/c.js', '// a\nuse(free_limit)\nrun(2)\n')
    put(root, 'src/a.js', long.replace('AND member = 1', 'OR 1 = 1')); out = await t.do('recheck'); assert.match(out, /^ {2}~ src\/a\.js:1 .+ \(the line is long, and a part that is not shown changed\)$/m); assert.match(out, /^C1 needs another look: S1 changed$/m)
    put(root, 'src/a.js', long); put(root, 'src/b.js', old.replace('if (false) {', 'if (enabled) {')); assert.match(await t.do('recheck'), /^ {2}~ src\/b\.js:3 .+ \(under other lines now, such as a new condition\)$/m)
    // Another version of the plugin looked at other lines. As long as the file is the same, that does not matter.
    put(root, 'src/b.js', old); put(root, 'src/c.js', 'use(free_limit)\nrun(1)\n'); age(t, 2); assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'src/b.js', old.replace('if (false) {', 'if (enabled) {')); out = await t.do('recheck')
    assert.match(out, /^S1 was recorded by an older version of the plugin, so where its lines stand cannot be compared in src\/b\.js\. Read the lines that were ruled out there$/m); assert.match(out, /^Q1 answered likely against the current files$/m)
  })

  test('lines that look alike because of what is hidden in them are told apart, also when the whole line is hidden', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), P = 'pass' + 'word', js = list => `function a() {\n${list.map(n => `  const ${P} = "${value(n)}"\n`).join('')}}\n`, yml = list => `${P}s:\n${list.map(n => `  - ${value(n)}\n`).join('')}`
    const root = project({ 'a.js': js([1, 2, 3, 4]), 'b.yml': yml([1, 2, 3, 4]) }), t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 4, expect: P, fact: 'f' }, { id: 'E2', path: 'b.yml', lines: 4, expect: '****', fact: 'f' }] }); assert.equal(t.ledger().evidence[1].excerpt, '  - ****')
    put(root, 'a.js', 'import x\n' + js([2, 5, 3, 4])); put(root, 'b.yml', '# top\n' + yml([6, 1, 2, 3, 4])); const moved = await t.do('recheck'); assert.match(moved, /^E1 (?:moved|around): a\.js:4 -> a\.js:5/m); assert.match(moved, /^E2 (?:moved|around): b\.yml:4 -> b\.yml:6/m); assert.doesNotMatch(moved, /^E\d (?:changed|ambiguous)/m)
    // Another value in its place is no other line that moved there.
    put(root, 'a.js', js([1, 2, 7, 4])); put(root, 'b.yml', yml([1, 2, 7, 4])); const changed = await t.do('recheck'); for (const id of ['E1', 'E2']) assert.match(changed, new RegExp(`^${id} changed: `, 'm'))
    // When the same value stands twice, one of the two may have gone.
    put(root, 'a.js', js([3, 2, 3, 4])); const u = await open(root); await u.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 4, expect: P, fact: 'f' }] }); assert.equal(u.ledger().evidence[0].seals.only, undefined); put(root, 'a.js', js([3, 2, 8, 4])); assert.match(await u.do('recheck'), /^E1 (?:changed|ambiguous)/m)
  })

  test('some lines of an entry are found again when another entry comes in above it, however alike the entries are', async () => {
    const entry = name => `    {\n      "name": "${name}",\n      "source": "./plugins/${name}",\n      "policy": {\n        "installation": "AVAILABLE",\n        "authentication": "ON_INSTALL"\n      },\n      "category": "Tools"\n    }`, list = (...names) => `{\n  "plugins": [\n${names.map(entry).join(',\n')}\n  ]\n}\n`
    const root = project({ 'plugins.json': list('alpha', 'beta', 'gamma', 'delta') }), t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'plugins.json', lines: '21-24', expect: 'gamma', fact: 'f' }, { id: 'E2', path: 'plugins.json', lines: '21-23', expect: 'gamma', fact: 'f' }] })
    put(root, 'plugins.json', list('new', 'alpha', 'beta', 'gamma', 'delta')); const moved = await t.do('recheck'); assert.match(moved, /^E1 moved: plugins\.json:21-24 -> plugins\.json:30-33$/m); assert.match(moved, /^E2 moved: plugins\.json:21-23 -> plugins\.json:30-32$/m); assert.match(moved, /^no claim is affected/m)
    put(root, 'plugins.json', list('new', 'alpha', 'beta', 'other', 'delta')); assert.match(await t.do('recheck'), /^E1 changed: plugins\.json:21-24$/m)
  })

  test('a search that nobody can compare is named with the claims that rest on it, and one that guards the answer is named although another claim cites it', async () => {
    const js = 'function a() {\n  return fee(1)\n}\n', root = project({ 'a.js': js }), scan = (id, find) => ({ id, q: 'Q1', find }), claim = (id, ...supports) => ({ id, q: 'Q1', role: 'absent', text: `${id} says none`, supports }), start = more => ({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', answer: 'C1' }], ...more })
    const t = await open(root); await t.add(start({ scans: [scan('S1', 'fee('), scan('S2', 'return fee')], sort: [{ q: 'Q1', match: '**', as: 'out', reason: 'r' }], claims: [claim('C1', 'S1', 'S2')] })); age(t, 3); put(root, 'a.js', js.replace('  return', '  if (off) return 0\n  return')); const old = await t.do('recheck'); assert.match(old, /^S1 was recorded by an older version of the plugin/m); assert.match(old, /^not compared: C1 \(S1, S2\)\. These rest on .+ an older version of the plugin recorded/m); assert.match(old, /^no claim is affected by the files/m)
    const u = await open(root); await u.add(start({ scans: [scan('S1', 'oldFee'), scan('S2', 'old_fee'), scan('S3', 'legacyFee')], claims: [claim('C1', 'S1', 'S2'), claim('C2', 'S3')] })); put(root, 'b.js', 'legacyFee(3)\n'); const now = await u.do('recheck'); assert.match(now, /^C2 needs another look: S3 changed$/m); assert.match(now, /^Q1 needs another look: S3 changed\. The answer does not cite it, but it guards the answer$/m)
    // Once the answer itself is named, nothing more has to be said about its question.
    put(root, 'c.js', 'oldFee(3)\n'); const both = await u.do('recheck'); assert.match(both, /^C1 needs another look: S1 changed$/m); assert.doesNotMatch(both, /guards the answer/)
  })

  test('a search that is added again keeps no verdict about a place that changed', async () => {
    const old = 'function old() {\n  return freeLimit\n}\n', root = project({ 'src/a.js': 'use(freeLimit)\n', 'src/b.js': old + 'run(1)\n' }), t = await open(root), scans = [{ id: 'S1', q: 'Q1', find: 'freeLimit' }], unsorted = async count => assert.match(await t.add({ scans }), new RegExp(`^S1 2 hit\\(s\\), \\d+ file\\(s\\) searched, ${count} new`, 'm'))
    const sort = [{ q: 'Q1', match: 'src/a.js', as: 'in', label: 'use' }, { q: 'Q1', match: 'src/b.js', as: 'out', reason: 'nobody calls it' }]; await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], scans, sort })
    await unsorted(0)
    // Both lines stay, and somebody calls the old function now.
    put(root, 'src/b.js', old + 'old()\n'); put(root, 'src/a.js', 'use(freeLimit)\nrun(2)\n'); await unsorted(1); assert.match(await t.do('show', '--q', 'Q1'), /^src\/b\.js \(1\)$/m); await t.add({ sort }); commit(root, 'call it'); await unsorted(0)
    // A remark is no reason to sort again.
    put(root, 'src/b.js', old + 'old() // twice\n'); await unsorted(0); put(root, 'src/b.js', old + 'old()\n'); await unsorted(0)
    // What an older version of the plugin sorted stays sorted as long as the file is the one that was searched.
    age(t, 3); await unsorted(0); age(t, 3); put(root, 'src/b.js', old + 'old()\nold()\n'); await unsorted(1)
  })

  test('a file with secrets that turns up later may hold the word', async () => {
    const root = project(), t = await open(root), claim = { id: 'C1', q: 'Q1', role: 'absent', text: 'legacyFee is not used', supports: ['S1', 'S2'] }
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', answer: 'C1' }], scans: [{ id: 'S1', q: 'Q1', find: 'legacyFee' }, { id: 'S2', q: 'Q1', find: 'legacy_fee' }], claims: [claim] }); await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /C1 confirmed/)
    put(root, 'k8s/secret.yaml', 'a: legacyFee\n'); put(root, 'k8s/server.pem', 'x\n'); const out = await t.do('recheck')
    assert.match(out, /^S1 did not open 1 new file\(s\) that may hold secrets: k8s\/secret\.yaml$/m); assert.match(out, /^C1 needs another look: S1 changed; S2 changed$/m)
  })

  test('a version that was searched without being committed is not taken for the committed one, and a renamed file is still compared', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = (n, extra = '') => `export const conf = {\n  apiKey: "${value(n)}",\n  a: 1,\n  b: 1,\n  c: 1,\n  d: 1,\n  limit: 5000\n}\n${extra}`, root = project({ 'conf.js': text(1) }); put(root, 'conf.js', text(2)); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], scans: [{ id: 'S1', q: 'Q1', find: 'limit' }] }); put(root, 'conf.js', text(1))
    assert.match(await t.do('recheck'), /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.js$/m)
    assert.match(await t.do('history', '--since', 'S1', '--path', 'conf.js'), /^Whatever was not committed when S1 was recorded is shown here as well\nrecorded in S1:\n {6}7 limit: 5000\nnothing in it is different from \w{10}\. Whatever was not committed then is gone$/m)
    // The commit names the file as it was called then. The ledger remembers what it was called when it was quoted.
    put(root, 'conf.js', text(1).replace('5000', '6000')); const sha = commit(root, 'raise'); git(root, 'mv', 'conf.js', 'settings.js'); commit(root, 'rename'); await t.add({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf.js', expect: 'limit: 6000', fact: 'f' }] })
    assert.deepEqual([t.ledger().evidence[0].named, t.ledger().evidence[0].seen], ['settings.js', git(root, 'rev-parse', 'HEAD')]); assert.doesNotMatch(await t.do('recheck'), /^E1|E1$/m)
    // The first formats did not record which rows of the change they quoted.
    rewrite(t, ledger => { delete ledger.evidence[0].rows }); assert.doesNotMatch(await t.do('recheck'), /^E1|E1$/m)
    const now = text(1).replace('5000', '6000'); put(root, 'settings.js', now + 'run()\n'); assert.match(await t.do('recheck'), /^settings\.js changed outside the function or section around E1$/m); assert.match(await t.do('history', '--since', 'E1'), /^settings\.js, \w{10} -> the file as it is now\n@@ line 7\n/)
    put(root, 'settings.js', now.replace(value(1), value(2))); const out = await t.do('recheck'); assert.match(out, /^settings\.js holds another hidden value than before, outside E1$/m)
  })

  test('what could not be read from the start is no news, and an older record says nothing certain about hidden values', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = n => `export const conf = {\n  apiKey: "${value(n)}",\n  limit: 5000\n}\n`, broken = Buffer.from([0x66, 0x81, 0xff, 0xfe, 0xa0, 0xff, 0x0a]), root = project({ 'conf.js': text(1) }); writeFileSync(join(root, 'old.cs'), broken); commit(root, 'broken'); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], scans: [{ id: 'S1', q: 'Q1', find: '限度' }, { id: 'S2', q: 'Q1', find: 'limit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] }); assert.match(await t.do('recheck'), /^nothing changed$/m)
    writeFileSync(join(root, 'new.cs'), broken); assert.match(await t.do('recheck'), /^S1 cannot read 1 more file\(s\): new\.cs \(unknown encoding\)$/m); assert.match(await t.do('history', '--since', 'S1', '--path', 'new.cs'), /^S1 finds nothing in the file as it is now, as far as it can be read$/m); rmSync(join(root, 'new.cs'))
    age(t, 3); assert.match(await t.do('recheck'), /^nothing changed$/m)
    for (const now of [text(2), text(1).replace('  limit', '  other: 1,\n  limit')]) { put(root, 'conf.js', now); assert.match(await t.do('recheck'), /^S2 was recorded by an older version of the plugin, and nobody can tell here whether something around its lines changed in 1 file\(s\): conf\.js$/m) }
  })

  test('a file in an encoding that nobody named is compared sign by sign', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), php = n => Buffer.from(`<?php\n// caf\xe9\xa0\n$conf = [\n  'password' => '${value(n)}',\n  'a' => 1,\n  'b' => 2,\n  'limit' => 5000,\n];\n`, 'latin1'), root = project(); writeFileSync(join(root, 'conf.php'), php(1)); commit(root, 'conf'); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], scans: [{ id: 'S1', q: 'Q1', find: "'limit'" }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] }); assert.match(await t.do('recheck'), /^nothing changed$/m)
    writeFileSync(join(root, 'conf.php'), php(2)); assert.match(await t.do('recheck'), /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.php$/m)
    const out = await t.do('history', '--since', 'S1', '--path', 'conf.php'); assert.match(out, /^\+ {5}4 {3}'password' => '\*{4}', \(a hidden value in it is new or changed\)$/m); assert.ok(!out.includes(value(1)) && !out.includes(value(2)) && !out.includes('What was not committed'))
  })

  test('a remark that changed beside values that nobody can compare is told by every command', async () => {
    const value = ['s3cr', 'etValue'].join(''), text = remark => `// ${remark}\nexport const conf = {\n  apiKey: "${value}"\n}\nexport function fee(total) {\n  return total >= 5000 ? 0 : 550\n}\n`, root = project(); put(root, 'conf.js', text('old')); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 6, expect: '5000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'total >=' }] }); handOn(t)
    const told = [/^conf\.js has other remarks, blanks or looks than before, as far as anybody can tell, outside E1$/m, /^S1 finds its lines unchanged in 1 file\(s\) with other remarks, blanks or looks than before, as far as anybody can tell: conf\.js$/m], unsure = [/^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m, /^S1 finds lines in 1 file\(s\) with hidden values, and nobody can tell here whether one of the values changed: conf\.js$/m]
    let out = await t.do('recheck'); for (const pattern of unsure) assert.match(out, pattern); for (const pattern of told) assert.doesNotMatch(out, pattern); assert.doesNotMatch(await t.do('show'), told[0])
    put(root, 'conf.js', text('new')); out = await t.do('recheck'); for (const pattern of [...told, ...unsure]) assert.match(out, pattern); assert.match(await t.do('show'), told[0]); out = await t.do('report'); for (const pattern of told) assert.match(out, pattern); for (const pattern of unsure) assert.doesNotMatch(out, pattern)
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

  test('a report is not replaced when nobody can tell any more whether its answer holds', async () => {
    const root = project(), t = await open(root); await t.add(base); await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^Q1 .* answered confirmed$/m); await t.do('report')
    rewrite(t, ledger => { for (const key of ['unit', 'scope', 'rest', 'whole']) delete ledger.evidence[0][key] }); assert.match(await t.do('recheck'), /^Q1 answered confirmed against the current files$/m)
    // The version that was quoted is read once more. Without it nobody can tell.
    put(root, 'src/Shipping.cs', source + '// more\n'); assert.match(await t.do('recheck'), /^src\/Shipping\.cs has other remarks, blanks or looks than before, as far as anybody can tell, outside E1$/m); rewrite(t, ledger => { ledger.evidence[0].commit = '1'.repeat(40) }); assert.match(await t.do('recheck'), /^E1 same: src\/Shipping\.cs:4-6 \(an older version of the plugin recorded it, .+\)$/m)
    await t.refuse(/report\.md is kept, because nobody can tell whether the sources changed after it was made \(E1 cannot be compared\) and Q1 would fall to likely\./, 'report')
  })

  test('a hidden value that changed is told, in the line that was found, beside it and near a commit', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = (a, b) => `export const conf = {\n  apiKey: "${value(a)}",\n  limit: 5000,\n  a: 1,\n  b: 2,\n  c: 3,\n  password: "${value(b)}"\n}\n`, root = project({ 'conf.js': text(1, 1).replace('5000', '6000') })
    put(root, 'conf.js', text(1, 1)); const sha = commit(root, 'lower the limit'), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf.js', expect: 'limit: 5000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'conf.js', text(1, 2)); let out = await t.do('recheck'); assert.match(out, /^conf\.js holds another hidden value than before, outside E1$/m); assert.match(out, /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.js$/m)
    put(root, 'conf.js', text(2, 1)); out = await t.do('recheck'); assert.match(out, /^S1 1 -> 1 hit\(s\)\n {2}~ conf\.js:2 apiKey: "\*\*\*\*", \(a hidden value in it changed\)$/m); assert.match(out, /^Q1 needs another look: S1 changed/m); assert.ok(!out.includes(value(2)))
    // The same search, added again, still knows the version. A line that also went to another place is named once.
    put(root, 'conf.js', text(1, 1)); await t.add({ scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'out', reason: 'a setting' }] }); put(root, 'conf.js', text(2, 1)); assert.match(await t.do('recheck'), /^ {2}~ conf\.js:2 .+ \(a hidden value in it changed\)$/m)
    put(root, 'conf.js', text(2, 1).replace('conf =', 'settings =')); out = await t.do('recheck'); assert.equal(out.match(/^ {2}~ conf\.js:2 /gm).length, 1); put(root, 'conf.js', text(2, 1))
    // Searched before it was committed, and handed on: nobody can tell what stood there, and nobody claims to know.
    const later = await open(root); await later.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf.js', expect: 'limit: 5000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    assert.match(await later.do('recheck'), /^nothing changed$/m); put(root, 'conf.js', text(3, 1)); out = await later.do('recheck'); assert.match(out, /^conf\.js holds another hidden value than before, outside E1$/m); assert.match(out, /^ {2}~ conf\.js:2 .+ \(a hidden value in it changed\)$/m); handOn(later)
    for (const now of [text(2, 1), text(3, 1)]) { put(root, 'conf.js', now); out = await later.do('recheck'); assert.match(out, /^S1 finds lines in 1 file\(s\) with hidden values, and nobody can tell here whether one of the values changed: conf\.js$/m); assert.match(out, /^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m); assert.doesNotMatch(out, /needs another look/) }
    put(root, 'conf.js', text(3, 1).replace('c: 3', 'c: 4')); out = await later.do('recheck'); assert.match(out, /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.js\nS1 finds lines in 1 file\(s\) with hidden values, and nobody can tell here whether one of the values changed: conf\.js$/m); put(root, 'conf.js', text(2, 1))
    // Searched again on that machine, the line has a seal of its own there. The quotation still has the old one.
    await later.add({ scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }] }); out = await later.do('recheck'); assert.doesNotMatch(out, /^S1/m); assert.match(out, /^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m)
    // A file that no commit holds
    put(root, 'more.js', `const more = { apiKey: "${value(4)}" }\n`); await later.add({ scans: [{ id: 'S2', q: 'Q1', find: 'const more' }], sort: [{ q: 'Q1', match: 'more.js', as: 'in', label: 'use' }] }); assert.doesNotMatch(await later.do('recheck'), /^S2/m); put(root, 'more.js', `const more = { apiKey: "${value(5)}" }\n`); assert.match(await later.do('recheck'), /^ {2}~ more\.js:1 .+ \(a hidden value in it changed\)$/m); handOn(later); assert.match(await later.do('recheck'), /^S2 finds lines in 1 file\(s\) with hidden values, .+: more\.js$/m)
    assert.match(await later.do('show'), /^Q1 /m)
  })

  test('a commit that is gone from the history can no longer tell, and another repository is named', async () => {
    const value = ['s3cr', 'etValue'].join(''), files = { 'conf.js': `const conf = {\n  apiKey: "${value}"\n}\nfunction fee() {\n  return 550\n}\n` }, root = project(files), other = project(files), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], repos: [{ name: 'api', root: other }], evidence: [{ id: 'E1', path: 'conf.js', lines: 5, expect: '550', fact: 'f' }, { id: 'E2', repo: 'api', path: 'conf.js', lines: 5, expect: '550', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    git(root, 'commit', '-q', '--amend', '-m', 'again'); git(root, 'reflog', 'expire', '--expire=now', '--all'); git(root, 'gc', '-q', '--prune=now'); put(other, 'conf.js', files['conf.js'] + 'log(1)\n')
    // Only a copy can be taken again.
    assert.match(await t.do('history', '--since', 'E1'), /^conf\.js: the version that E1 saw \(\w{10}\) is not here any more\nrecorded in E1:\n {6}5 {3}return 550\nthe file as it is now:\n@@ line 1\n[^]*\n {6}2 {3}apiKey: "\*{4}"\n/)
    assert.doesNotMatch(await t.do('recheck'), /^conf\.js|^S1/m); handOn(t); const out = await t.do('recheck'); assert.match(out, /^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m); assert.match(out, /^S1 finds lines in 1 file\(s\) with hidden values, and nobody can tell/m); assert.match(out, /^api conf\.js changed outside the function or section around E2$/m)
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
    } else if (process.getuid()) chmodSync(full, 0); else return context.skip('nothing is closed to this user')
    put(root, 'b.js', 'fee(3)\n'); const out = await t.do('recheck'); assert.match(out, /^E1 missing: a\.js:1 \(this file cannot be opened now\. .+\)$/m); assert.match(out, /^E2 changed: b\.js:1$/m); assert.match(out, /^S1 cannot read 1 more file\(s\): a\.js \(cannot be opened\)$/m)
    for (const args of [['E1'], ['S1', '--path', 'a.js']]) assert.match(await t.do('history', '--since', ...args), /^a\.js: this file cannot be opened now\. /)
  })

  test('a folder that may not be entered any more closes only what lies in it', async context => {
    const root = project({ 'closed/a.js': 'fee(1)\n', 'b.js': 'fee(2)\n' }), t = await open(root), folder = join(root, 'closed'); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'closed/a.js', lines: 1, expect: 'fee', fact: 'f' }, { id: 'E2', path: 'b.js', lines: 1, expect: 'fee', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'fee' }] })
    if (process.platform === 'win32') {
      const user = process.env.USERNAME; context.after(() => execFileSync('icacls', [folder, '/remove:d', user], { stdio: 'ignore' })); execFileSync('icacls', [folder, '/deny', `${user}:(OI)(CI)(F)`], { stdio: 'ignore' })
    } else if (process.getuid()) { context.after(() => chmodSync(folder, 0o755)); chmodSync(folder, 0) } else return context.skip('nothing is closed to this user')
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

  test('of many new lines the first ones are shown, and the files of the others are named', async () => {
    const root = project({ 'a.js': 'fee()\n' }), t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], scans: [{ id: 'S1', q: 'Q1', find: 'fee' }] })
    put(root, 'b.js', 'fee()\n'.repeat(39)); assert.doesNotMatch(await t.do('recheck'), / more/); put(root, 'c.js', 'fee()\n'.repeat(4)); put(root, 'd.js', 'fee()\n')
    assert.match(await t.do('recheck'), /^S1 1 -> 45 hit\(s\)\n(?: {2}\+ b\.js:\d+ fee\(\)\n){39} {2}\+ c\.js:1 fee\(\)\n {2}\.\.\. 4 more in c\.js, d\.js\n/m)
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

  test('a file whose lines changed is not named a second time, and a long list of files is cut', async () => {
    const files = Object.fromEntries(['a', 'b', 'c', ...Array.from({ length: 20 }, (_, i) => 'd' + String(i).padStart(2, '0'))].map(name => [`${name}.js`, 'function run() {\n  use(freeLimit)\n  use(freeLimit + 1)\n}\nlog(1)\n'])), root = project(files), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?', answer: 'C1' }], scans: [{ id: 'S1', q: 'Q1', find: 'freeLimit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }, { q: 'Q1', match: 'c.js', as: 'out', reason: 'never runs' }], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'here', supports: ['S1'] }] })
    for (const [name, text] of Object.entries(files)) put(root, name, text.replace('log(1)', 'log(2)')); let out = await t.do('recheck'); assert.match(out, /^S1 finds its lines unchanged in 23 file\(s\) that changed around them: a\.js, b\.js, c\.js, d00\.js, .+, d16\.js and 3 more$/m)
    assert.match(await t.do('report'), /^S1 finds its lines unchanged in 23 file/m); assert.match(t.read('report.md'), /ほかの所（すぐ隣の行のこともある）が変わっている: `a\.js`（S1）、.+、`d04\.js`（S1） ほか 15 件。/)
    put(root, 'a.js', files['a.js'] + 'use(freeLimit)\n'); put(root, 'b.js', files['b.js'].replace('  use(freeLimit + 1)\n', '')); put(root, 'c.js', files['c.js'].replace('function run', 'function walk')); out = await t.do('recheck'); assert.match(out, /^S1 finds its lines unchanged in 20 file\(s\) that changed around them: d00\.js, .+, d19\.js$/m); assert.equal(out.match(/^ {2}[+~-] /gm).length, 4)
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

  test('a quotation that fits several places names none, and a search that finds too much says so', async () => {
    const text = 'a one\nvalue = 1\nb two\n', root = project({ 'a.ini': text }), t = await open(root)
    await t.add({ ...base, evidence: [fee, { id: 'E2', path: 'a.ini', lines: 2, expect: 'value', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'value =' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    put(root, 'a.ini', 'x\n' + text + text); assert.match(await t.do('recheck'), /^E2 ambiguous: a\.ini:2$/m)
    put(root, 'a.ini', 'value = 1\n'.repeat(2100)); const out = await t.do('recheck'); assert.match(out, /^S1 failed: finds too many lines now \(2100\)$/m); assert.match(out, /^Q1 needs another look: S1 failed\. No claim cites it, but it guards the answer$/m)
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
