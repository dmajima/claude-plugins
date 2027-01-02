// Requests for a review, verdicts, objections and new wordings.
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, join } from 'node:path'
import { describe, test } from 'node:test'
import { base, commit, concurrency, fee, git, open, project, put, q, result, source } from './helper.mjs'

describe('reviews', { concurrency }, () => {
  test('a review counts only for the claim that was asked about', async () => {
    const t = await open(project())
    await t.add(base)
    await t.reject(/no brief B1 was issued/, { reviews: [result('B1', 'C1', 'upheld')] })
    const out = await t.do('brief', '--for', 'claim-refuter')
    assert.match(out, /^B1 for claim-refuter: C1$/m)
    const request = t.read('workspace/brief-B1.md')
    assert.ok(request.includes('Members always ship free') && request.includes('src/Shipping.cs:4-6'))
    assert.doesNotMatch(request, /members pay nothing|likely|confirmed|有力|確定/)
    await t.reject(/did not ask about C2/, { claims: [{ id: 'C2', q: 'Q1', text: 't', supports: ['E1'] }], reviews: [result('B1', 'C2', 'upheld')] })
    await t.reject(/tried and opened are required/, { reviews: [{ brief: 'B1', target: 'C1', verdict: 'upheld' }] })
    await t.reject(/cannot have a counterexample/, { reviews: [result('B1', 'C1', 'upheld', { counter: [{ path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'f' }] })] })
    await t.reject(/claims\[0\]\.text: cannot be withdrawn after a review/, { claims: [{ id: 'C1', text: 'Everyone ships free' }], reviews: [result('B1', 'C1', 'upheld')] })
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /answered confirmed/)
    await t.reject(/already has a result/, { reviews: [result('B1', 'C1', 'upheld')] })
    await t.refuse(/nothing to review/, 'brief', '--for', 'claim-refuter')
  })

  test('a reviewed claim cannot be reworded, and a counterexample cannot be dropped', async () => {
    const t = await open(project())
    await t.add(base)
    await t.do('brief', '--for', 'claim-refuter')
    const out = await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'non-members pay' }] })] })
    assert.match(out, /^C1 counterexample recorded as E2$/m)
    assert.match(out, /Q1 \[explain\] open refuted/)
    for (const change of [{ text: 'Members ship free in most cases' }, { supports: [] }, { role: 'documented' }]) await t.reject(/cannot be withdrawn after a review\. Write a new claim with "replaces": "C1"/, { claims: [{ id: 'C1', ...change }] })
    await t.reject(/a reviewed claim or an objection already uses this ID/, { evidence: [{ ...fee, lines: 4 }] })
    // The counterexample itself is not to be replaced by something weaker.
    await t.reject(/evidence\[0\]: a reviewed claim or an objection already uses this ID/, { evidence: [{ id: 'E2', path: 'docs/spec.md', lines: 1, expect: 'free', fact: 'f' }] })
    await t.reject(/a counterexample cannot settle itself/, { claims: [{ id: 'C1', settled: [{ against: 'E2', by: ['E2'], why: 'w' }] }] })
    await t.add({ questions: [{ id: 'Q1', answer: 'C2' }], claims: [{ id: 'C2', q: 'Q1', text: 'Only members always ship free', supports: ['E1', 'E2'], replaces: 'C1' }] })
    await t.reject(/already replaced by C2/, { claims: [{ id: 'C3', q: 'Q1', text: 't', supports: ['E1'], replaces: 'C1' }] })
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B2 for claim-refuter: C2$/m)
    assert.match(await t.add({ reviews: [result('B2', 'C2', 'upheld')] }), /answered confirmed/)
    await t.do('report')
    assert.match(t.read('report.md'), /書き直した主張（右が今の文）: C1 → C2。/)
    assert.doesNotMatch(t.read('report.md'), /検討して退けた見方|Members always ship free/)
  })

  test('against, depends and lower can be added but not taken back', async () => {
    const t = await open(project())
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'person', who: 'operator', when: '2026-12', quote: 'it was charged', fact: 'f' }],
      claims: [{ ...base.claims[0], against: ['E2'], depends: ['rank in the DB'], lower: { to: 'likely', why: 'w' }, check: 'ask' }] })
    for (const change of [{ against: [] }, { depends: [] }, { lower: { to: 'likely', why: 'other' }, depends: ['else'] }]) await t.reject(/cannot be withdrawn/, { claims: [{ id: 'C1', ...change }] })
    await t.add({ claims: [{ id: 'C1', lower: { to: 'guess', why: 'less sure' } }] })
    await t.reject(/lower: cannot be withdrawn/, { claims: [{ id: 'C1', lower: { to: 'likely', why: 'surer' } }] })
  })

  test('a deep investigation needs two different views', async () => {
    const t = await open(project(), '--depth', 'deep')
    await t.add(base)
    await t.refuse(/needs two views/, 'brief', '--for', 'claim-refuter')
    await t.do('brief', '--for', 'claim-refuter', '--lens', 'support')
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /needs review by claim-refuter \(1\/2\)/)
    await t.refuse(/nothing to review/, 'brief', '--for', 'claim-refuter', '--lens', 'support')
    await t.do('brief', '--for', 'claim-refuter', '--lens', 'counter')
    assert.match(await t.add({ reviews: [result('B2', 'C1', 'upheld')] }), /answered confirmed/)
    await t.reject(/depth: cannot be lowered/, { depth: 'standard' })
  })

  test('the ledger accepts exactly what each request asks for', async context => {
    const root = mkdtempSync(join(tmpdir(), 'inv-'))
    context.after(() => rmSync(root, { recursive: true, force: true }))
    put(root, 'a.txt', 'x\n')
    const t = await open(root)
    await t.add({ title: 'Compare', request: 'r', questions: [{ id: 'Q1', type: 'compare', text: 'Which one?', matrix: { criteria: [{ id: 'X1', text: 'c', must: true }], options: [{ id: 'O1', text: 'A', official: ['example.com'] }, { id: 'O2', text: 'B' }] } }] })
    const shapes = text => [...text.matchAll(/```json\n([\s\S]*?)\n```/g)].map(m => JSON.parse(m[1].replace(/"verdict": "[^"]+"/, '"verdict": "undecided"')))
    const [found] = shapes(await t.do('brief', '--for', 'source-researcher', '--q', 'Q1'))
    assert.match(await t.add(found), /^E1 https:\/\/example\.com\/page$/m)
    assert.deepEqual([t.ledger().evidence.map(e => e.id), t.ledger().gaps.map(g => g.q)], [['E1'], ['Q1']])
    await t.add({ ...found, claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 'A', supports: ['E1'] }], questions: [{ id: 'Q1', answer: 'C1' }] })
    assert.deepEqual(t.ledger().evidence.map(e => e.id), ['E1', 'E2'])
    const [checked] = shapes(await t.do('brief', '--for', 'source-researcher', '--targets', 'C1'))
    assert.match(await t.add(checked), /^C1 counterexample recorded as E3$/m)
    await t.reject(/every criterion and option needs an id and a text/, { questions: [{ id: 'Q1', matrix: { options: [{ id: 'O3' }] } }] })
    // Outside Git, the name of the folder is private too.
    await t.add({ questions: [{ id: 'Q1', text: 'Does ' + basename(root) + ' need A?' }] })
    await t.refuse(/contains private names: inv-/, 'brief', '--for', 'source-researcher', '--targets', 'C1')
    await t.do('report')
    // What the table does not know is open, and the chapter below it says so.
    const blanks = async (pick, cells) => { await t.add({ questions: [{ id: 'Q1', matrix: { criteria: [{ id: 'X1', text: 'runs here', must: true }, { id: 'X2', text: 'is fast' }], options: [{ id: 'O1', text: 'A' }, { id: 'O2', text: 'B' }], cells, pick } }] }); await t.do('report'); return /^## 分かっていないこと\n\n([^]*?)\n\n## /m.exec(t.read('report.md'))[1].split('\n').filter(row => /比較で不明/.test(row)) }, known = (c, o) => ({ c, o, text: 'yes', by: ['E1'] }), blank = (c, o, unknown) => ({ c, o, unknown })
    assert.deepEqual(await blanks('O1', [known('X1', 'O1'), blank('X1', 'O2', 'not said'), blank('X2', 'O1', 'no numbers'), blank('X2', 'O2', 'no page')]), ['| 比較で不明: runs here（B: not said） | 動かして確かめるか、提供元に聞く | Q1 の推奨が変わる可能性がある |', '| 比較で不明: is fast（A: no numbers、B: no page） | 動かして確かめるか、提供元に聞く | Q1 の推奨が変わる可能性がある |'])
    assert.deepEqual(await blanks('O2', [known('X1', 'O1'), blank('X1', 'O2', 'not said'), known('X2', 'O1'), known('X2', 'O2')]), ['| 比較で不明: runs here（B: not said） | 動かして確かめるか、提供元に聞く | 必須の基準なので、Q1 の推奨を確定できない |'])
    assert.deepEqual(await blanks('O1', [known('X1', 'O1'), known('X1', 'O2'), known('X2', 'O1'), known('X2', 'O2')]), [])
    assert.match(t.read('report.md'), /（書き写し。機械では照合していない）[\s\S]*Webの引用は書き写しで、原本との照合はしていない/)
    const code = await open(project())
    await code.add(base)
    await code.do('brief', '--for', 'claim-refuter')
    const [review] = shapes(code.read('workspace/brief-B1.md'))
    put(code.dir, '../../../../src/other.cs', 'a\n'.repeat(12) + '範囲内にある短い語\n' + 'a\n'.repeat(12))
    assert.match(await code.add(review), /^C1 counterexample recorded as E2$/m)
  })

  test('the rival analyst sees the symptom and not the suspected cause', async () => {
    const t = await open(project())
    await t.add({ ...base, claims: [{ id: 'C1', q: 'Q1', role: 'cause', text: 'The limit is wrong', supports: ['E1'] }] })
    await t.refuse(/record the symptom first/, 'brief', '--for', 'rival-analyst', '--q', 'Q1')
    put(t.dir, 'inputs/a.log', 'fee was 550\n')
    await t.add({ evidence: [{ id: 'E2', kind: 'log', path: 'inputs/a.log', lines: 1, expect: 'fee was', origin: 'operator', fact: 'SUSPICION' }] })
    await t.do('brief', '--for', 'rival-analyst', '--q', 'Q1')
    const text = t.read('workspace/brief-B1.md')
    assert.ok(text.includes('fee was 550'))
    assert.doesNotMatch(text, /The limit is wrong|SUSPICION|Shipping\.cs/)
  })

  test('a reviewer sees no notes of the author, and may point at logs and listed evidence', async () => {
    const t = await open(project())
    put(t.dir, 'inputs/a.log', 'fee was 550\n')
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'log', path: 'inputs/a.log', lines: 1, expect: 'fee was', origin: 'operator', fact: 'AUTHOR NOTE' }, { id: 'E3', path: 'docs/spec.md', lines: 1, expect: 'free', fact: 'AUTHOR NOTE' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3'] }] })
    await t.do('brief', '--for', 'claim-refuter'); await t.do('brief', '--for', 'claim-refuter')
    const request = t.read('workspace/brief-B1.md')
    assert.ok(request.includes(`- E2: ${t.dir.replaceAll('\\', '/')}/inputs/a.log:1`) && request.includes('- E1: src/Shipping.cs:4-6'))
    assert.doesNotMatch(request, /AUTHOR NOTE|investigation\.json|作業フォルダ/)
    const out = await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ evidence: 'E3', fact: 'f' }, { path: join(t.dir, 'inputs/a.log'), lines: 1, expect: '550', fact: 'f' }] })] })
    assert.match(out, /^C1 counterexample recorded as E3, E4$/m)
    assert.deepEqual([t.ledger().evidence[3].kind, t.ledger().evidence[3].origin], ['log', 'operator'])
    await t.reject(/E9 does not exist/, { reviews: [result('B2', 'C1', 'refuted', { counter: [{ evidence: 'E9', fact: 'f' }] })] })
  })

  test('an answered counterexample stays visible to the next reviewer and to the reader', async () => {
    const t = await open(project())
    await t.add(base)
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'non-members pay' }] })] })
    assert.match(await t.add({ evidence: [{ id: 'E3', path: 'src/Shipping.cs', lines: 5, expect: 'member', fact: 'f' }], claims: [{ id: 'C1', settled: [{ against: 'E2', by: ['E3'], why: 'members return earlier' }] }] }), /C1 likely \| needs review by claim-refuter/)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('workspace/brief-B2.md'), /退けた反例と、その理由[\s\S]*src\/Shipping\.cs:6[\s\S]*退けた理由: members return earlier[\s\S]*src\/Shipping\.cs:5/)
    assert.match(await t.add({ reviews: [result('B2', 'C1', 'upheld')] }), /answered confirmed/)
    await t.do('report')
    assert.match(t.read('report.md'), /## 反例と、退けた理由[\s\S]*\| C1 \| E2 \| members return earlier \| E3 \|[\s\S]*### E2\./)
  })

  test('a rewritten part asks for a new combined claim, and the draft for outsiders searches again', async () => {
    const root = project(), t = await open(root)
    await t.add({ ...base, questions: [{ ...q, answer: 'C3', plain: 'Members ship free.' }], claims: [{ id: 'C1', q: 'Q1', text: 'free from 5000', supports: ['E1'] }, { id: 'C3', q: 'Q1', text: 'all in all', supports: ['C1'] }, { id: 'C6', q: 'Q1', text: 'something else on top', supports: ['C1', 'E1'] }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'l' }] })
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'weakened'), result('B1', 'C3', 'upheld')] })
    assert.match(await t.add({ claims: [{ id: 'C2', q: 'Q1', text: 'free from 8000 in app.config', supports: ['E1'], replaces: 'C1' }] }), /C3 guess \| C1 was rewritten as C2\. Write a new claim on C2 with "replaces"/)
    // The new part itself still waits for a review. After that only the combined claim is left, and it cannot be reviewed as it is.
    await t.add({ questions: [{ id: 'Q1', checks: [{ id: 'K1', text: 'k', by: ['C2', 'C6'] }] }] })
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B2 for claim-refuter: C2$/m)
    await t.add({ reviews: [result('B2', 'C2', 'upheld')] })
    assert.doesNotMatch(await t.do('show'), /C3 .*needs review/)
    await t.refuse(/nothing to review for claim-refuter\. C3, C6 still rest on a claim that was rewritten/, 'brief', '--for', 'claim-refuter')
    await t.add({ questions: [{ id: 'Q1', answer: 'C4' }], claims: [{ id: 'C4', q: 'Q1', text: 'all in all, again', supports: ['C2'], replaces: 'C3' }], gaps: [{ q: 'Q1', text: 'g', needs: 'n', effect: 'e' }] })
    await t.do('report', '--for', 'external')
    put(root, 'src/New.cs', 'FreeLimit\n')
    await t.refuse(/the files changed after the searches S1\. Add the same searches again[\s\S]*\+ src\/New\.cs:1/, 'report', '--for', 'external')
  })

  test('an objection survives a rewrite, and nobody can exchange it', async () => {
    const t = await open(project())
    await t.add({ ...base, evidence: [fee, { id: 'E2', path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'non-members pay' }], claims: [{ ...base.claims[0], against: ['E2'] }] })
    await t.reject(/an objection already uses this ID/, { evidence: [{ id: 'E2', kind: 'person', who: 'x', when: 'y', quote: 'fine', fact: 'f' }] })
    const again = { id: 'C2', q: 'Q1', text: 'Members always ship free', supports: ['E1'], replaces: 'C1' }
    await t.reject(/C2: E2 spoke against C1\. Cite it under supports, against or settled/, { claims: [again] })
    await t.add({ claims: [{ ...again, supports: ['C3'] }, { id: 'C3', q: 'Q1', text: 'Others pay 550', supports: ['E2'] }] })
  })

  test('a refuted answer takes its explanation with it, and odd addresses still work', async () => {
    const t = await open(project())
    const web = (id, url) => ({ id, kind: 'web', url, title: 'Doc', quote: 'x', accessed: '2026-12-01', fact: 'f' })
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', plain: 'Everyone ships free', official: ['docs.example.com'], matrix: { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a <img src=x>' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: '![x](http://a.test/x.png)', by: ['E1'] }] } }],
      evidence: [fee, web('E2', 'https://a.example/?q=%91%97%97%BF'), web('E3', 'https://a.example/x%2Fy_(z)')], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3'] }] })
    await t.do('report')
    const text = t.read('report.md')
    assert.ok(text.includes('Everyone ships free') && text.includes('?q=%91%97%97%BF)') && text.includes('/x%2Fy_%28z%29)') && text.includes('公式とみなした場所: `docs.example.com`'))
    assert.doesNotMatch(text, /<img|!\[x\]/)
    await t.add({ evidence: [{ id: 'E4', path: 'src/Shipping.cs', lines: 6, expect: '550', fact: 'f' }], claims: [{ id: 'C1', against: ['E4'] }] })
    await t.do('report')
    assert.doesNotMatch(t.read('report.md'), /Everyone ships free/)
  })

  test('the reviewer is shown what cannot be opened and what was left out', async () => {
    const root = project({ 'jobs.cs': 'class Jobs { void Night() { new LegacyPay(); } }\n' })
    git(root, 'tag', 'v1.0'); put(root, 'src/Shipping.cs', source.replace('550', '800')); commit(root, 'raise')
    const t = await open(root)
    put(t.dir, 'inputs/app.log', 'boom at 10:00\n')
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'cause', text: 'Why does it fail?', answer: 'C1', plain: 'The old version charged 550.' }], evidence: [{ ...fee, at: 'v1.0' }, { id: 'E2', kind: 'log', path: 'inputs/app.log', lines: 1, expect: 'boom', origin: 'operator', fact: 'f' }, { id: 'E3', kind: 'person', who: 'operator', when: 'today', quote: 'it was fine before', fact: 'f' }],
      scans: [{ id: 'S1', q: 'Q1', find: 'NoSuchName' }, { id: 'S2', q: 'Q1', find: 'no_such_name' }, { id: 'S3', q: 'Q1', find: 'LegacyPay' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'call' }],
      claims: [{ id: 'C1', q: 'Q1', role: 'cause', text: 'v1.0 charges 550', supports: ['E1', 'E2'], rivals: ['C2'] }, { id: 'C2', q: 'Q1', role: 'cause', text: 'the network', supports: ['E2'], against: ['E1', 'E3'] }, { id: 'C3', q: 'Q1', role: 'absent', text: 'no old code runs', supports: ['S1', 'S2'] }] })
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1,C3')
    const text = t.read('workspace/brief-B1.md')
    // The file on disk says 800 now, so the old version travels with the request.
    assert.match(text, /- E1: src\/Shipping\.cs:4-6（版 v1\.0 の内容。.*）\n\n```text\n.*FreeLimit[\s\S]*?: 550;\n```/)
    assert.match(text, /別の見方と、それを退けた根拠:[\s\S]*主張 C2: the network\n {2}- E1: [\s\S]*? {2}```text[\s\S]*?it was fine before/)
    for (const part of ['求められていること: 原因を特定する', '### 主張 C1（原因）', '### 主張 C3（不在）', '読む人に最初に見せる説明', 'The old version charged 550.', 'この問いで行い、上の根拠に挙げていない検索:\n\n- 検索 「LegacyPay」（全体、']) assert.ok(text.includes(part), part)
    assert.match(text, /「LegacyPay」（全体、\d+ ファイル）: 1 件（該当 1）/)
    assert.match(t.read('workspace/brief-B1-hits.tsv'), /^in\tjobs\.cs:1\tcall\t/m)
  })

  test('a verdict against the wording asks for a new claim, not for another opinion', async () => {
    const t = await open(project())
    await t.add(base)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [{ ...result('B1', 'C1', 'weakened'), note: 'only on weekdays' }] }), /C1 likely \| overstated according to B1\. Write a narrower claim with "replaces"$/m)
    await t.refuse(/nothing to review for claim-refuter\. C1 did not stand up to the last review/, 'brief', '--for', 'claim-refuter')
    await t.refuse(/C1 was called overstated by B1\. Asking again cannot take that back\. Write a new claim with "replaces": "C1"/, 'brief', '--for', 'claim-refuter', '--targets', 'C1')
    await t.do('report')
    assert.match(t.read('report.md'), /反証の担当が「言い過ぎ」と判定した（B1）/)
    assert.doesNotMatch(t.read('report.md'), /まだ受けていない/)
    assert.match(t.read('report.md'), /- C1（B1、言い過ぎ） — only on weekdays\n {2}- looked for another path/)
    // The old wording is done with. Nothing about it is left to do.
    assert.match(await t.add({ questions: [{ id: 'Q1', answer: 'C2' }], claims: [{ id: 'C2', q: 'Q1', text: 'Members ship free on weekdays', supports: ['E1'], replaces: 'C1' }] }), /^ {2}C1 replaced by C2\n {2}C2 likely \| needs review by claim-refuter \(0\/1\)$/m)
    // "Could not decide" leaves the claim as it is, and somebody may be asked again.
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [{ brief: 'B2', target: 'C2', verdict: 'undecided', note: 'needs the calendar' }] }), /claim-refuter could not decide \(B2\)\. Add what was missing, then ask again/)
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B3 for claim-refuter: C2$/m)
  })

  test('the pages of a comparison are opened once, together with its table', async () => {
    const t = await open(project()), page = (id, path) => ({ id, kind: 'web', url: 'https://docs.example.com/' + path, title: 'Doc ' + path, quote: 'Supported since ' + path, accessed: '2026-12-01', fact: 'f' })
    const matrix = { criteria: [{ id: 'X1', text: 'streams' }], options: [{ id: 'O1', text: 'alpha', official: ['docs.example.com'] }, { id: 'O2', text: 'beta', official: ['docs.example.com'] }], cells: [{ c: 'X1', o: 'O1', text: 'reads in pieces', by: ['E2'] }, { c: 'X1', o: 'O2', text: 'reads at once', by: ['E3'] }], pick: 'O1' }
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'compare', text: 'Which reader?', matrix, answer: 'C1' }], evidence: [page('E2', '2.0'), page('E3', '3.0')], claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 'alpha is the better reader', supports: ['C2'] }, { id: 'C2', q: 'Q1', text: 'alpha reads in pieces', supports: ['E2'] }] })
    const out = await t.do('brief', '--for', 'source-researcher'), choice = out.split('## 主張 C1')[1].split('## 主張 C2')[0]
    assert.match(out, /^B1 for source-researcher: C1, C2$/m)
    assert.match(choice, /公式とみなしている場所（.*）: docs\.example\.com$/m)
    assert.match(choice, /比較表[\s\S]*\| streams \| reads in pieces（E2） \| reads at once（E3） \|[\s\S]*表のマスのページ[\s\S]*- E2: [\s\S]*- E3: /)
    assert.match(out, /全部で 6 ページまで（挙げられた 2 ページと/)
    // What was opened for one claim need not be opened again for the table.
    await t.add({ reviews: [result('B1', 'C2', 'upheld'), { brief: 'B1', target: 'C1', verdict: 'undecided', note: 'could not open' }] })
    const again = await t.do('brief', '--for', 'source-researcher')
    assert.match(again, /^B2 for source-researcher: C1$/m)
    assert.ok(again.includes('- E3: ') && !again.includes('- E2: '))
    assert.match(await t.add({ reviews: [result('B2', 'C1', 'upheld')] }), /C1 likely \| needs review by claim-refuter \(0\/1\)$/m)
  })

  test('a result and the rewriting that it causes may come in one file', async () => {
    const t = await open(project())
    await t.add({ ...base, questions: [{ ...q, answer: 'C1', plain: 'Members ship free.' }] })
    await t.do('brief', '--for', 'claim-refuter')
    // The question already names the next claim, and the author takes the number that the counterexample would have had.
    const out = await t.add({ reviews: [result('B1', 'C1', 'refuted', { counter: [{ path: 'app.config', lines: 1, expect: 'FreeLimit', fact: 'the limit is 8000' }] })], evidence: [{ id: 'E2', path: 'docs/spec.md', lines: 1, expect: 'free', fact: 'f' }],
      questions: [{ id: 'Q1', answer: 'C2', plain: 'Members ship free, others from 8000.' }], claims: [{ id: 'C2', q: 'Q1', text: 'Members ship free, others from 8000', supports: ['E1', 'E3'], replaces: 'C1' }] })
    assert.match(out, /^C1 counterexample recorded as E3$/m)
    assert.match(out, /^ {2}C1 replaced by C2\n {2}C2 likely \| needs review by claim-refuter \(0\/1\)$/m)
    assert.deepEqual([t.ledger().reviews.map(r => r.verdict), t.ledger().evidence.map(e => e.path)], [['refuted'], ['src/Shipping.cs', 'app.config', 'docs/spec.md']])
    // What was changed before the result came is still refused.
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ questions: [{ id: 'Q1', plain: 'Something else.' }] })
    await t.reject(/C2 or what it rests on changed after B2 was issued/, { reviews: [result('B2', 'C2', 'upheld')] })
    // After a result the same file may not touch the words that were judged.
    await t.do('brief', '--for', 'claim-refuter')
    await t.reject(/claims\[0\]\.text: cannot be withdrawn after a review/, { reviews: [result('B3', 'C2', 'weakened')], claims: [{ id: 'C2', text: 'narrower' }] })
  })

  test('a new wording keeps what spoke for caution, or says why it no longer holds', async () => {
    const t = await open(project()), claim = (id, extra) => ({ id, q: 'Q1', text: 'text of ' + id, supports: ['E1'], ...extra })
    await t.add({ ...base, claims: [claim('C1', { depends: ['the rank in the database'], lower: { to: 'likely', why: 'not seen in production' }, rivals: ['C3'] }), claim('C3')] })
    const next = extra => ({ questions: [{ id: 'Q1', answer: 'C2' }], claims: [claim('C2', { replaces: 'C1', ...extra })] })
    await t.reject(/C2: leaves out what C1 said: the rank in the database, lower, C3\. Repeat it, or say under "dropped" why/, next())
    await t.reject(/C2: leaves out what C1 said: lower, C3\./, next({ depends: ['the rank in the database'], dropped: ['C3'] }))
    await t.add(next({ depends: ['the rank in the database'], lower: { to: 'guess', why: 'still' }, dropped: ['C3: it cannot happen, see E1'] }))
    await t.do('report')
    assert.match(t.read('report.md'), /^書き直しで外したことと、その理由:\n\n- C2: C3: it cannot happen, see E1$/m)
    // Whoever judges the new wording sees what was left out and why.
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C2')
    assert.match(t.read('workspace/brief-B1.md'), /前の文から外したことと、その理由（妥当かどうかも確かめる）:\n\n- C3: it cannot happen, see E1\n/)
    // Taking a newer wording of the same rival is not dropping it.
    await t.add({ claims: [claim('C4'), claim('C5', { rivals: ['C4'] }), claim('C6', { replaces: 'C4' }), claim('C7', { replaces: 'C5', rivals: ['C6'], text: 'other' })] })
  })

  test('words that did not stand up do not come back under a new name', async () => {
    const t = await open(project()), claim = (id, text, extra) => ({ id, q: 'Q1', text, supports: ['E1'], ...extra })
    await t.add({ ...base, claims: [claim('C1', '会員は、常に送料が無料。'), claim('C2', 'Guests pay 550')] })
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1,C2')
    await t.add({ reviews: [result('B1', 'C1', 'weakened'), result('B1', 'C2', 'refuted', { counter: [{ path: 'src/Shipping.cs', lines: 5, expect: 'member', fact: 'members pay nothing' }] })] })
    await t.reject(/C3: says the same as C1, which B1 called overstated\. Write what can still be said$/m, { claims: [claim('C3', '会員は常に送料が無料', { replaces: 'C1' })] })
    await t.reject(/C3: says the same as C2, which B1 called wrong\. Write what can still be said, or answer the counterexample under "settled" of C2$/m, { claims: [claim('C3', 'guests pay  550.')] })
    await t.add({ claims: [claim('C3', '会員は、5,000 円未満でも送料が無料', { replaces: 'C1' })] })
    // What was upheld may be said again, for example as a part of another claim.
    await t.do('brief', '--for', 'claim-refuter', '--targets', 'C3'); await t.add({ reviews: [result('B2', 'C3', 'upheld')] })
    await t.add({ claims: [claim('C4', '会員は 5,000 円未満でも送料が無料。')] })
  })

  test('a request names the place where a quotation stands today, and asks about the claims in a table', async () => {
    const root = project(), t = await open(root), matrix = { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: 'x', by: ['C2'] }, { c: 'X1', o: 'O2', text: 'y', by: ['E1'] }], pick: 'O1' }
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'compare', text: 'which?', matrix, answer: 'C1' }], claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 'a', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'a is fast', supports: ['E1'] }] })
    put(root, 'src/Shipping.cs', '// x\n'.repeat(20) + source)
    assert.match(await t.do('brief', '--for', 'claim-refuter'), /^B1 for claim-refuter: C1, C2$/m)
    assert.match(t.read('workspace/brief-B1.md'), /^- E1: src\/Shipping\.cs:24-26$/m)
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld'), result('B1', 'C2', 'weakened')] }), /^ {2}C1 likely \| C2 is likely$/m)
  })
})
