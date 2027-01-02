// The level of a claim follows from the ledger. Expected values come from a rule table, not from the implementation.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { isOfficial } from '../../../../distributions/claude-code/investigation/scripts/ledger/kinds.mjs'
import { basisOf, evaluate, LEVELS, pinOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/level.mjs'

const code = (id, extra) => ({ id, kind: 'file', nature: 'code', path: 'a.cs', lines: [1, 2], ...extra })
const kinds = {
  code: code('E1'), commit: { id: 'E1', kind: 'commit', path: 'a.cs', nature: 'code' }, run: { id: 'E1', kind: 'run' }, log: { id: 'E1', kind: 'log' }, data: { id: 'E1', kind: 'data' },
  official: { id: 'E1', kind: 'web', url: 'https://docs.example.com/a' }, document: code('E1', { nature: 'document' }), comment: code('E1', { nature: 'comment' }),
  person: { id: 'E1', kind: 'person' }, blog: { id: 'E1', kind: 'web', url: 'https://blog.example.net/a' }
}
const direct = new Set(['code', 'commit', 'run', 'log', 'data', 'official'])
function ledger(parts = {}) {
  return { depth: 'standard', questions: [{ id: 'Q1', type: 'explain', text: 'q', official: ['docs.example.com'] }], claims: [], evidence: [], scans: [], briefs: [], reviews: [], gaps: [], ...parts }
}
const brief = (id, role = 'claim-refuter', lens) => ({ id, for: role, lens, targets: {} })
const review = (id, verdict, extra) => ({ brief: id, target: 'C1', verdict, ...extra })
// Reviewers saw the ledger as it is now, unless a test changes it afterwards.
const issue = (l, hits = []) => { for (const b of l.briefs) b.targets = Object.fromEntries(l.claims.map(c => [c.id, pinOf(c, l, hits)])); return l }
const levelOf = (l, id = 'C1', hits = [], states) => evaluate(issue(l, hits), hits, states).claims.get(id)
const codes = result => result.reasons.map(r => r.code)

test('every combination of support, objection, age, reviews and depth gives one level', () => {
  let cases = 0
  for (const [name, item] of Object.entries(kinds)) {
    for (const age of ['same', 'moved', 'spaces', 'changed', 'missing', 'ambiguous']) {
      for (const depth of ['standard', 'deep']) {
        for (const objection of ['none', 'direct', 'indirect', 'old', 'settled']) {
          for (const reviews of ['none', 'one', 'two', 'twice the same view', 'wrong role', 'undecided', 'weakened', 'disputed', 'counter']) {
            const web = item.kind === 'web'
            const role = web ? 'source-researcher' : 'claim-refuter'
            const other = web ? 'claim-refuter' : 'source-researcher'
            const evidence = [item, code('E2'), { id: 'E3', kind: 'person' }, code('E4'), code('E5'), code('E6')]
            const claim = { id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }
            if (objection === 'direct') claim.against = ['E2']
            if (objection === 'indirect') claim.against = ['E3']
            if (objection === 'old') claim.against = ['E4']
            if (objection === 'settled') Object.assign(claim, { against: ['E2'], settled: [{ against: 'E2', by: ['E5'], why: 'w' }] })
            const sets = {
              none: [], one: [review('B1', 'upheld')], two: [review('B1', 'upheld'), review('B2', 'upheld')], 'twice the same view': [review('B1', 'upheld'), review('B3', 'upheld')],
              'wrong role': [review('B9', 'upheld')], undecided: [review('B1', 'undecided')], weakened: [review('B1', 'upheld'), review('B2', 'upheld'), review('B4', 'weakened')],
              disputed: [review('B1', 'upheld'), review('B2', 'upheld'), review('B4', 'refuted')], counter: [review('B1', 'upheld'), review('B2', 'upheld'), review('B4', 'refuted', { counter: ['E6'] })]
            }
            const l = ledger({ depth, evidence, claims: [claim], reviews: sets[reviews],
              briefs: [brief('B1', role, 'support'), brief('B2', role, 'counter'), brief('B3', role, 'support'), brief('B4', role, 'counter'), brief('B9', other, 'support')] })
            const states = new Map([['E1', age], ['E4', 'changed']])

            const fresh = ['same', 'moved', 'spaces'].includes(age)
            // Only a reviewer who reads the repository can judge how an objection was answered.
            const unseen = web && objection === 'settled'
            const enough = !unseen && { none: 0, one: 1, two: 2, 'twice the same view': 1, 'wrong role': 0, undecided: 0, weakened: 2, disputed: 2, counter: 2 }[reviews] >= (depth === 'deep' && !web ? 2 : 1)
            let expected
            // Editing the place of a counterexample (old) does not answer it.
            if (objection === 'direct' || objection === 'old' || reviews === 'counter') expected = 'refuted'
            else if (!direct.has(name) || !fresh) expected = 'guess'
            else if (objection === 'indirect' || reviews === 'weakened' || reviews === 'disputed' || !enough) expected = 'likely'
            else expected = 'confirmed'
            assert.equal(levelOf(l, 'C1', [], states).level, expected, [name, age, depth, objection, reviews].join(' / '))
            cases++
          }
        }
      }
    }
  }
  assert.equal(cases, 10 * 6 * 2 * 5 * 9)
})

const upheld = (...ids) => ({ briefs: [brief('B1')], reviews: ids.map(target => ({ brief: 'B1', target, verdict: 'upheld' })) })

test('a search answers for all that it left out, and what an older version recorded is not certain', () => {
  const scan = (id, find, extra) => ({ id, q: 'Q1', find, files: 5, total: 0, limit: 2000, ...extra }), claim = extra => ({ id: 'C1', q: 'Q1', text: 'c', ...extra }), judged = (parts, states) => levelOf(ledger({ briefs: [brief('B1')], reviews: [review('B1', 'upheld')], ...parts }), 'C1', [], states)
  const two = [scan('S1', 'a'), scan('S2', 'b')], none = claim({ role: 'absent', supports: ['S1', 'S2'] }), open = scan('S3', 'c', { skipped: { 'too-large': ['big.sql'] } })
  assert.equal(judged({ scans: two, claims: [none] }).level, 'confirmed')
  // Whoever says "none" answers for each search of the question, unless a narrower one has taken its place. A plain fact answers for its own.
  assert.deepEqual([codes(judged({ scans: [...two, open], claims: [none] })), codes(judged({ scans: [...two, open, scan('S4', 'c', { replaces: 'S3' })], claims: [none] }))], [['unread'], []])
  assert.deepEqual(codes(judged({ scans: [scan('S1', 'a', { total: 2 }), open], evidence: [code('E1')], claims: [claim({ supports: ['E1', 'S1'] })] })), [])
  // Nothing found supports a claim only as "there is none".
  assert.deepEqual(codes(judged({ scans: [scan('S1', 'a')], evidence: [code('E1')], claims: [claim({ supports: ['E1', 'S1'] })] })), ['empty-scan'])
  const found = as => [{ q: 'Q1', path: 'a.cs', line: 1, nth: 0, text: 'a', by: ['S1'], as }], sorted = as => codes(levelOf(ledger({ scans: [scan('S1', 'a', { total: 1 })], evidence: [code('E1')], claims: [claim({ supports: ['E1', 'S1'] })], briefs: [brief('B1')], reviews: [review('B1', 'upheld')] }), 'C1', found(as))); assert.deepEqual([sorted('in'), sorted('out')], [[], ['empty-scan']])
  const behind = judged({ scans: [scan('S1', 'a', { skipped: { uncommitted: ['x.json'], ignored: ['y.json'] } }), scan('S2', 'b')], claims: [none] }); assert.deepEqual(behind.reasons.map(r => [r.code, r.text]), [['left-behind', ['x.json']], ['unread', ['y.json']]])
  const plain = { evidence: [code('E1')], claims: [claim({ supports: ['E1'] })] }; assert.deepEqual([judged(plain).level, codes(judged(plain, new Map([['E1', 'blind']])))], ['confirmed', ['blind']])
  // What lies in a repository that is not here neither changed nor stayed the same. A search holds its question back, also when no claim names it.
  for (const state of ['blind', 'away']) {
    const l = issue(ledger({ ...plain, questions: [{ id: 'Q1', type: 'explain', text: 'q', answer: 'C1' }, { id: 'Q2', type: 'explain', text: 'r', answer: 'C1' }], scans: [scan('S1', 'a')], ...upheld('C1') })), at = (...states) => { const { claims, questions } = evaluate(l, [], new Map(states)); return [claims.get('C1').level, ...questions.map(q => [q.level, q.status, q.held.map(h => h.code)])] }
    assert.deepEqual(at(), ['confirmed', ['confirmed', 'answered', []], ['confirmed', 'answered', []]]); assert.deepEqual(at(['S1', state]), ['confirmed', ['likely', 'answered', [state]], ['confirmed', 'answered', []]])
    assert.deepEqual(at(['E1', state]), ['likely', ['likely', 'answered', []], ['likely', 'answered', []]])
    // Without an answer there is no level to hold back.
    l.questions[0].answer = undefined; assert.deepEqual(at(['S1', state])[1], [null, 'open', []])
  }
  for (const [copies, level] of [[{ '': { left: ['a.cs'] } }, 'likely'], [{ '': { left: ['b.cs'] } }, 'confirmed'], [{ other: { left: ['a.cs'] } }, 'confirmed']]) assert.equal(judged({ ...plain, copies }).level, level)
  assert.equal(judged({ ...plain, evidence: [code('E1', { pinned: true })], copies: { '': { left: ['a.cs'] } } }).level, 'confirmed')
})

test('one outdated support is enough to lose "confirmed"', () => {
  const l = ledger({ evidence: [code('E1'), code('E2')], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1', 'E2'] }], ...upheld('C1') })
  assert.equal(levelOf(l).level, 'confirmed')
  assert.equal(levelOf(l, 'C1', [], new Map([['E2', 'changed']])).level, 'likely')
})

test('an objection is settled only by direct, current evidence', () => {
  const evidence = [code('E1'), code('E2'), { id: 'E3', kind: 'person' }, code('E4')]
  const claim = by => ({ id: 'C1', q: 'Q1', text: 't', supports: ['E1'], against: ['E2'], settled: [{ against: 'E2', by, why: 'w' }] })
  assert.equal(levelOf(ledger({ evidence, claims: [claim(['E3'])], ...upheld('C1') })).level, 'refuted')
  assert.equal(levelOf(ledger({ evidence, claims: [claim(['E4'])], ...upheld('C1') })).level, 'confirmed')
  assert.equal(levelOf(ledger({ evidence, claims: [claim(['E4'])], ...upheld('C1') }), 'C1', [], new Map([['E4', 'missing']])).level, 'refuted')
})

test('values outside the repository and voluntary caution hold a claim back', () => {
  const base = { id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }
  assert.equal(levelOf(ledger({ evidence: [code('E1')], claims: [{ ...base, depends: ['DB の会員ランク'] }], ...upheld('C1') })).level, 'likely')
  assert.equal(levelOf(ledger({ evidence: [code('E1')], claims: [{ ...base, lower: { to: 'guess', why: 'w' } }], ...upheld('C1') })).level, 'guess')
})

test('a cause needs a mechanism, an observation and rejected rivals', () => {
  const evidence = [code('E1'), { id: 'E2', kind: 'log' }, code('E3'), code('E4', { nature: 'document' })]
  const cause = (supports, rivals = ['C2']) => ({ id: 'C1', q: 'Q1', role: 'cause', text: 't', supports, rivals })
  const rival = { id: 'C2', q: 'Q1', role: 'cause', text: 'r', supports: ['E1'], against: ['E3'] }
  const level = (claims, states) => levelOf(ledger({ evidence, claims, ...upheld('C1') }), 'C1', [], states)
  assert.equal(level([cause(['E1', 'E2']), rival]).level, 'confirmed')
  assert.deepEqual(level([cause(['E1']), rival]).reasons.map(r => r.code), ['no-observation'])
  assert.deepEqual(level([cause(['E2']), rival]).reasons.map(r => r.code), ['no-mechanism'])
  assert.deepEqual(level([cause(['E2', 'E4']), rival]).reasons.map(r => r.code), ['no-mechanism'])
  assert.deepEqual(level([cause(['E1', 'E2'], [])]).reasons.map(r => r.code), ['no-rival'])
  // The rival comes back when the evidence against it no longer holds.
  assert.deepEqual(level([cause(['E1', 'E2']), rival], new Map([['E3', 'changed']])).reasons.map(r => r.code), ['rival'])
  // Rewriting a rival does not make it disappear.
  assert.deepEqual(level([cause(['E1', 'E2']), rival, { id: 'C3', q: 'Q1', role: 'cause', text: 'r2', supports: ['E1'], replaces: 'C2' }]).reasons.map(r => r.code), ['rival'])
  // Two explanations may name each other as rivals.
  assert.equal(level([cause(['E1', 'E2']), { ...rival, rivals: ['C1'] }]).level, 'confirmed')
  // Two true causes are not rivals unless they are listed as such.
  assert.equal(level([cause(['E1', 'E2']), rival, { id: 'C4', q: 'Q1', role: 'cause', text: 'also', supports: ['E1', 'E2'] }]).level, 'confirmed')
  // Mechanism and observation may come from the parts of a claim.
  const parts = [{ id: 'C5', q: 'Q1', text: 'm', supports: ['E1'] }, { id: 'C6', q: 'Q1', text: 'o', supports: ['E2'] }]
  assert.equal(levelOf(ledger({ evidence, claims: [cause(['C5', 'C6']), rival, ...parts], ...upheld('C1', 'C5', 'C6') })).level, 'confirmed')
})

const scan = (id, find, extra) => ({ id, q: 'Q1', find, files: 10, total: 0, limit: 2000, skipped: {}, ...extra })
test('"not used" needs two different words, readable files and sorted hits', () => {
  const claim = { id: 'C1', q: 'Q1', role: 'absent', text: 't', supports: ['S1', 'S2'] }
  const level = (scans, hits = []) => levelOf(ledger({ scans, claims: [claim], ...upheld('C1') }), 'C1', hits)
  assert.equal(level([scan('S1', 'Foo'), scan('S2', 'foo_code')]).level, 'confirmed')
  assert.deepEqual(level([scan('S1', 'Foo'), scan('S2', 'FOO')]).reasons.map(r => r.code), ['few-scans'])
  assert.deepEqual(level([scan('S1', 'Foo'), scan('S2', 'bar', { files: 0 })]).reasons.map(r => r.code), ['few-scans', 'scan-unusable'])
  assert.deepEqual(level([scan('S1', 'Foo'), scan('S2', 'bar', { total: 2001 })]).reasons.map(r => r.code), ['few-scans', 'scan-unusable'])
  assert.deepEqual(level([scan('S1', 'Foo'), scan('S2', 'bar', { skipped: { unreadable: ['x'] } })]).reasons.map(r => r.code), ['unread'])
  assert.equal(level([scan('S1', 'Foo'), scan('S2', 'bar', { skipped: { secret: ['a.pem'] } })]).level, 'confirmed')
  const hit = as => [{ q: 'Q1', path: 'a', line: 1, by: ['S1'], as }]
  assert.equal(level([scan('S1', 'Foo'), scan('S2', 'bar')], hit('out')).level, 'confirmed')
  assert.deepEqual(level([scan('S1', 'Foo'), scan('S2', 'bar')], hit(null)).reasons.map(r => r.code), ['unsorted'])
  assert.deepEqual(level([scan('S1', 'Foo'), scan('S2', 'bar')], hit('in')).reasons.map(r => r.code), ['found'])
  const l = ledger({ scans: [scan('S1', 'Foo'), scan('S2', 'bar')], claims: [claim], ...upheld('C1') })
  assert.deepEqual(codes(levelOf(l, 'C1', [], new Map([['S2', 'changed']]))), ['scan-changed'])
})

test('a complete list has nothing unsorted or unsure, whichever search found it', () => {
  const claim = { id: 'C1', q: 'Q1', role: 'complete', text: 't', supports: ['S1', 'S2'] }
  const l = ledger({ scans: [scan('S1', 'Foo'), scan('S2', 'bar'), scan('S3', 'baz')], claims: [claim], ...upheld('C1') })
  const hit = (as, by = 'S1') => ({ q: 'Q1', path: 'a', line: 1, by: [by], as })
  assert.equal(levelOf(l, 'C1', [hit('in'), hit('out')]).level, 'confirmed')
  assert.deepEqual(levelOf(l, 'C1', [hit('in'), hit(null, 'S3'), hit('unsure')]).reasons.map(r => r.code), ['unsorted', 'unsure'])
})

test('a statement about a document is supported by the document', () => {
  const claim = role => ({ id: 'C1', q: 'Q1', role, text: 't', supports: ['E1'] })
  assert.equal(levelOf(ledger({ evidence: [kinds.document], claims: [claim('documented')], ...upheld('C1') })).level, 'confirmed')
  assert.equal(levelOf(ledger({ evidence: [kinds.document], claims: [claim('fact')], ...upheld('C1') })).level, 'guess')
})

test('the committed version of a file that was changed in the folder holds a claim back, wherever it is used', () => {
  const copies = { '': { left: ['b.cs'] } }, matrix = { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: 'x', by: ['E2'] }, { c: 'X1', o: 'O2', unknown: 'u' }], pick: 'O1' }
  const held = (claim, { claims = [], ...parts } = {}, as = {}) => codes(levelOf(ledger({ copies, evidence: [code('E1'), code('E2', { path: 'b.cs', ...as }), { id: 'E3', kind: 'log', path: 'inputs/a.log' }], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'], ...claim }, ...claims], briefs: [brief('B1')], reviews: [review('B1', 'upheld')], ...parts })))
  const rival = extra => ({ claims: [{ id: 'C2', q: 'Q1', role: 'cause', text: 'r', supports: ['E1'], ...extra }] }), cause = { role: 'cause', supports: ['E1', 'E3'], rivals: ['C2'] }
  assert.deepEqual([held({}), held({ supports: ['E2'] }), held({ against: ['E1'], settled: [{ against: 'E1', by: ['E2'], why: 'w' }] }), held({ role: 'choice' }, { questions: [{ id: 'Q1', type: 'compare', text: 'q', matrix }] }), held(cause, rival({ against: ['E2'] }))], [[], ['committed-only'], ['committed-only'], ['committed-only'], ['committed-only']])
  // Whoever names a version means that one, and another repository has files of its own.
  assert.deepEqual([held({ supports: ['E2'] }, {}, { pinned: true }), held({ supports: ['E2'] }, {}, { repo: 'lib' }), held({ supports: ['E2'] }, { copies: { lib: { left: ['b.cs'] } } }, { repo: 'lib' })], [[], [], ['committed-only']])
  // Also when the rival was rewritten, and its new wording is what was ruled out.
  assert.deepEqual(held(cause, { claims: [{ id: 'C2', q: 'Q1', role: 'cause', text: 'r', supports: ['E1'], against: ['E1'] }, { id: 'C3', q: 'Q1', role: 'cause', text: 'r2', supports: ['E1'], against: ['E2'], replaces: 'C2' }] }), ['committed-only'])
  // Where it could not be told in time what is not committed, neither a quotation nor a search speaks for the folder.
  const large = { copies: { '': { unchecked: true } } }; assert.deepEqual([held({}, large), held({}, { copies: { lib: { unchecked: true } } }), held({ supports: ['E3'] }, large), held({ supports: ['E2'] }, large, { pinned: true })], [['left-unknown'], [], [], []])
  const scan = id => ({ id, q: 'Q1', find: id, files: 5, total: 0, limit: 2000 }), none = parts => levelOf(ledger({ scans: [scan('S1'), scan('S2')], claims: [{ id: 'C1', q: 'Q1', role: 'absent', text: 't', supports: ['S1', 'S2'] }], briefs: [brief('B1')], reviews: [review('B1', 'upheld')], ...parts }))
  assert.deepEqual([codes(none({})), codes(none({ copies: { '': { unchecked: true } } })), codes(none({ copies: { lib: { unchecked: true } } }))], [[], ['left-unknown', 'left-unknown'], []])
})

test('a choice needs a complete table and known must criteria', () => {
  const matrix = (cells, pick = 'O1') => ({ criteria: [{ id: 'X1', text: 'c', must: true }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells, pick })
  const level = m => levelOf(ledger({ questions: [{ id: 'Q1', type: 'compare', text: 'q', matrix: m }], evidence: [code('E1')], claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 't', supports: ['E1'] }], ...upheld('C1') }))
  assert.equal(level(matrix([{ c: 'X1', o: 'O1', text: 'x', by: ['E1'] }, { c: 'X1', o: 'O2', unknown: 'u' }])).level, 'confirmed')
  assert.deepEqual(level(matrix([{ c: 'X1', o: 'O1', text: 'x', by: ['E1'] }])).reasons.map(r => r.code), ['empty-cells'])
  assert.deepEqual(level(matrix([{ c: 'X1', o: 'O1', unknown: 'u' }, { c: 'X1', o: 'O2', text: 'x', by: ['E1'] }])).reasons.map(r => r.code), ['unknown-must'])
  assert.deepEqual(level(undefined).reasons.map(r => r.code), ['empty-cells'])
  // Without a pick, "must" criteria cannot be checked.
  assert.deepEqual(codes(level(matrix([{ c: 'X1', o: 'O1', unknown: 'u' }, { c: 'X1', o: 'O2', unknown: 'u' }], null))), ['no-pick'])
})

test('a cell of the table needs direct, current evidence', () => {
  const evidence = [code('E1'), { id: 'E2', kind: 'person' }, code('E3')]
  const matrix = by => ({ criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: 'x', by }, { c: 'X1', o: 'O2', unknown: 'u' }], pick: 'O1' })
  const level = (by, states, claims = []) => levelOf(ledger({ questions: [{ id: 'Q1', type: 'compare', text: 'q', matrix: matrix(by) }], evidence, claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 't', supports: ['E1'] }, ...claims], ...upheld('C1') }), 'C1', [], states)
  assert.equal(level(['E1', 'E2']).level, 'confirmed')
  assert.deepEqual(codes(level(['E2'])), ['weak-cells'])
  assert.equal(level(['E3']).level, 'confirmed')
  assert.deepEqual(codes(level(['E3'], new Map([['E3', 'changed']]))), ['weak-cells'])
  const part = { id: 'C2', q: 'Q1', text: 'p', supports: ['E1'] }
  // A recommendation is no surer than the claims in its table.
  assert.deepEqual(codes(level(['C2'], undefined, [part])), ['part'])
  assert.deepEqual(codes(level(['C2'], undefined, [{ ...part, supports: ['E2'] }])), ['weak-cells'])
  // What a document says is not what the product does, one changed piece is enough, and a rewritten part no longer counts.
  assert.deepEqual(codes(level(['C2'], undefined, [{ ...part, role: 'documented' }])), ['weak-cells'])
  assert.deepEqual(codes(level(['E1', 'E3'], new Map([['E3', 'changed']]))), ['weak-cells'])
  assert.deepEqual(codes(level(['C2', 'E1'], undefined, [part, { ...part, id: 'C3', replaces: 'C2' }])), ['weak-cells'])
})

test('hits count for the claim that cites their search, whichever question asked', () => {
  const hit = { q: 'Q2', path: 'a', line: 1, nth: 0, text: 'x', by: ['S1'], as: null }
  for (const role of ['absent', 'complete']) {
    const l = ledger({ scans: [scan('S1', 'Foo'), scan('S2', 'bar')], claims: [{ id: 'C1', q: 'Q1', role, text: 't', supports: ['S1', 'S2'] }], ...upheld('C1') })
    assert.deepEqual(codes(levelOf(l, 'C1', [hit])), ['unsorted'], role)
  }
})

test('a statement about a document does not turn into a fact by being cited', () => {
  const build = role => ledger({ evidence: [kinds.document], claims: [{ id: 'C1', q: 'Q1', role, text: 't', supports: ['C2'] }, { id: 'C2', q: 'Q1', role: 'documented', text: 'd', supports: ['E1'] }], ...upheld('C1', 'C2') })
  assert.deepEqual([levelOf(build('fact')).level, codes(levelOf(build('fact')))], ['guess', ['indirect']])
  assert.equal(levelOf(build('documented')).level, 'confirmed')
})

test('a commit shows behaviour only through the code it changed', () => {
  const level = (item, role) => levelOf(ledger({ evidence: [{ id: 'E1', kind: 'commit', ...item }], claims: [{ id: 'C1', q: 'Q1', role, text: 't', supports: ['E1'] }], ...upheld('C1') })).level
  assert.deepEqual([level({ path: 'a.cs', nature: 'code' }), level({ path: 'a.md', nature: 'document' }), level({ path: 'a.md', nature: 'document' }, 'documented')], ['confirmed', 'guess', 'confirmed'])
  // A date and a subject, a workbook, and a change that was taken back show nothing about the present.
  assert.deepEqual([level({}), level({}, 'documented'), level({ nature: 'code' }), level({ path: 'a.xlsx', nature: 'other' }), level({ path: 'a.cs', nature: 'code', stands: false }), level({ path: 'a.cs', nature: 'code', stands: true })], ['guess', 'confirmed', 'guess', 'guess', 'guess', 'confirmed'])
})

test('support that changed is reported as such', () => {
  const l = ledger({ evidence: [code('E1')], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }], ...upheld('C1') })
  assert.deepEqual(codes(levelOf(l, 'C1', [], new Map([['E1', 'changed']]))), ['stale'])
})

test('whatever was built on a rewritten claim must be rewritten too', () => {
  const claims = [{ id: 'C1', q: 'Q1', text: 'the limit is 8000', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'members pay nothing', supports: ['E1'] },
    { id: 'C3', q: 'Q1', text: 'free from 8000', supports: ['C1', 'C2'] }, { id: 'C4', q: 'Q1', text: 'the limit is 10000', supports: ['E1'], replaces: 'C1' }]
  const approve = l => { l.briefs = [brief('B1')]; l.reviews = l.claims.map(c => ({ brief: 'B1', target: c.id, verdict: 'upheld' })); return issue(l) }
  const l = approve(ledger({ questions: [{ id: 'Q1', type: 'explain', text: 'q', answer: 'C3' }], evidence: [code('E1')], claims }))
  const { claims: levels, questions: [question] } = evaluate(l, [])
  assert.deepEqual([levels.get('C3').level, levels.get('C3').reasons, question.level], ['likely', [{ code: 'part-replaced', ids: ['C1', 'C4'] }], 'likely'])
  // With nothing else to stand on, it is only a guess.
  assert.equal(evaluate(approve(ledger({ evidence: [code('E1')], claims: claims.map(c => c.id === 'C3' ? { ...c, supports: ['C1'] } : c) })), []).claims.get('C3').level, 'guess')
})

test('an assumption added later concerns the answer and not the facts below it', () => {
  const l = issue(ledger({ questions: [{ id: 'Q1', type: 'explain', text: 'q', answer: 'C2' }], evidence: [code('E1')], claims: [{ id: 'C1', q: 'Q1', text: 'a', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'b', supports: ['C1'] }], ...upheld('C1', 'C2') }))
  l.questions[0].assumed = ['"now" means the present version']
  const { claims } = evaluate(l, [])
  assert.deepEqual([claims.get('C1').level, claims.get('C2').level, codes(claims.get('C2'))], ['confirmed', 'likely', ['review-outdated']])
})

test('a guess closes nothing, and a refuted statement keeps its check open', () => {
  const base = { evidence: [code('E1'), code('E2')], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'no idea', supports: [] }, { id: 'C3', q: 'Q1', text: 'wrong', supports: ['E1'], against: ['E2'] }], gaps: [{ id: 'G1', q: 'Q1', text: 'g', needs: 'n', by: ['C2'] }, { id: 'G2', q: 'Q1', text: 'g', needs: 'n', by: ['C1'] }], ...upheld('C1', 'C2', 'C3') }
  const ask = by => { const { questions: [q], gaps } = evaluate(issue(ledger({ ...base, questions: [{ id: 'Q1', type: 'explain', text: 'q', answer: 'C1', checks: [{ id: 'K1', text: 'k', by }] }] })), []); return [q.level, q.status, gaps.map(g => g.id).join()] }
  assert.deepEqual([ask(['C1']), ask(['G2']), ask(['G1']), ask(['C2']), ask(['C1', 'C3'])], [['confirmed', 'answered', 'G1'], ['confirmed', 'answered', 'G1'], ['likely', 'partial', 'G1'], ['likely', 'partial', 'G1'], ['likely', 'partial', 'G1']])
  // Nor does a statement that was rewritten: the new wording may answer something else.
  const l = issue(ledger({ ...base, claims: [...base.claims, { id: 'C4', q: 'Q1', text: 'side', supports: ['E1'] }, { id: 'C5', q: 'Q1', text: 'side again', supports: ['E1'], replaces: 'C4' }], gaps: [{ id: 'G1', q: 'Q1', text: 'g', needs: 'n', by: ['C4'] }], questions: [{ id: 'Q1', type: 'explain', text: 'q', answer: 'C1' }] }))
  assert.deepEqual(evaluate(l, []).gaps.map(g => g.id), ['G1'])
})

test('a page is checked by opening it, but a comparison or an objection needs a reader of the repository', () => {
  const web = { id: 'E1', kind: 'web', url: 'https://docs.example.com/a' }
  const needed = (claim, extra = {}) => evaluate(ledger({ evidence: [web, code('E2'), code('E3')], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'], ...claim }], ...extra }), []).claims.get('C1').reasons.filter(r => r.code === 'review').map(r => r.role).join()
  assert.deepEqual([needed({}), needed({ against: ['E2'], settled: [{ against: 'E2', by: ['E3'], why: 'w' }] }), needed({ role: 'choice' })], ['source-researcher', 'source-researcher,claim-refuter', 'source-researcher,claim-refuter'])
})

test('a combined claim is never stronger than its parts', () => {
  const evidence = [code('E1'), { id: 'E2', kind: 'person' }]
  const claims = [{ id: 'C1', q: 'Q1', text: 't', supports: ['C2', 'C3'] }, { id: 'C2', q: 'Q1', text: 'a', supports: ['E1'] }, { id: 'C3', q: 'Q1', text: 'b', supports: ['E1'] }]
  assert.equal(levelOf(ledger({ evidence, claims, ...upheld('C1', 'C2', 'C3') })).level, 'confirmed')
  assert.equal(levelOf(ledger({ evidence, claims, ...upheld('C1', 'C2') })).level, 'likely')
  claims[2].supports = ['E2']
  assert.equal(levelOf(ledger({ evidence, claims, ...upheld('C1', 'C2', 'C3') })).level, 'guess')
  claims[2].supports = ['C1']
  assert.throws(() => levelOf(ledger({ evidence, claims })), /circle/)
})

test('a question reports the weakest claim it rests on', () => {
  const evidence = [code('E1')]
  const claims = [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'k', supports: ['E1'] }]
  const ask = (question, extra = {}) => evaluate(issue(ledger({ evidence, claims, questions: [{ id: 'Q1', type: 'explain', text: 'q', ...question }], ...upheld('C1', 'C2'), ...extra })), []).questions[0]
  const check = by => [{ id: 'K1', text: 'k', by }]
  assert.deepEqual([ask({}).status, ask({}).level], ['open', null])
  assert.deepEqual([ask({ answer: 'C1' }).status, ask({ answer: 'C1' }).level], ['answered', 'confirmed'])
  assert.equal(ask({ answer: 'C1', checks: check(undefined) }).status, 'partial')
  assert.equal(ask({ answer: 'C1', checks: check(['C2']) }).level, 'confirmed')
  assert.equal(ask({ answer: 'C1', checks: check(['C2']) }, upheld('C1')).level, 'likely')
  const gap = ask({ answer: 'C1', checks: check(['G1']) }, { gaps: [{ id: 'G1', q: 'Q1', text: 'g', needs: 'n' }] })
  assert.deepEqual([gap.status, gap.level], ['partial', 'likely'])
  const against = [{ ...claims[0], against: ['E1'] }]
  assert.equal(ask({ answer: 'C1' }, { claims: against }).status, 'open')
  const rewritten = [...claims, { id: 'C3', q: 'Q1', text: 'n', supports: ['E1'], replaces: 'C1' }]
  assert.deepEqual(ask({ answer: 'C1' }, { claims: rewritten }).todo.map(t => t.code), ['answer-replaced'])
  // A guess or a rewritten claim closes nothing.
  const guess = [...claims, { id: 'C4', q: 'Q1', text: 'g', supports: [] }]
  assert.deepEqual([ask({ answer: 'C1', checks: check(['C4']) }, { claims: guess })].map(r => [r.status, r.level, r.todo.map(t => t.code)]), [['partial', 'likely', ['open-check']]])
  const moved = [...claims, { id: 'C3', q: 'Q1', text: 'n', supports: ['E1'], replaces: 'C2' }]
  assert.deepEqual(ask({ answer: 'C1', checks: check(['C2']) }, { claims: moved }).todo.map(t => t.code), ['open-check'])
  // Closing a check with a claim does not hide the gap named beside it. A filled gap passes its claims on.
  const gaps = by => ({ gaps: [{ id: 'G1', q: 'Q1', text: 'g', needs: 'n', by }] })
  assert.deepEqual([ask({ answer: 'C1', checks: check(['C2', 'G1']) }, gaps()).status, ask({ answer: 'C1', checks: check(['C2', 'G1']) }, gaps()).level], ['partial', 'likely'])
  assert.deepEqual([ask({ answer: 'C1', checks: check(['G1']) }, gaps(['C2'])).status, ask({ answer: 'C1', checks: check(['G1']) }, gaps(['C2'])).level], ['answered', 'confirmed'])
})

test('nothing is confirmed while something about the question is open', () => {
  const evidence = [code('E1')], claims = [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }]
  const ask = (question, extra = {}, hits = [], states) => evaluate(issue(ledger({ evidence, claims, questions: [{ id: 'Q1', type: 'explain', text: 'q', answer: 'C1', ...question }], ...upheld('C1'), ...extra }), hits), hits, states).questions[0]
  assert.deepEqual([ask({}).status, ask({}).level], ['answered', 'confirmed'])
  const row = { q: 'Q1', path: 'a', line: 1, nth: 0, text: 'x', by: ['S1'], as: null }
  for (const [result, expected] of [[ask({ checks: [{ id: 'K1', text: 'k' }] }), 'open-check'], [ask({}, { scans: [scan('S1', 'Foo')] }, [row]), 'unsorted'], [ask({}, { scans: [scan('S1', 'Foo')] }, [], new Map([['S1', 'changed']])), 'scan-changed']]) {
    assert.deepEqual([result.status, result.level, result.todo.map(t => t.code)], ['partial', 'likely', [expected]])
  }
})

test('the answer to a cause, an impact or a comparison names its role', () => {
  const evidence = [code('E1')]
  const ask = (type, role, scans = [scan('S1', 'Foo')]) => evaluate(issue(ledger({ evidence, scans, claims: [{ id: 'C1', q: 'Q1', role, text: 't', supports: ['E1'] }], questions: [{ id: 'Q1', type, text: 'q', answer: 'C1' }], ...upheld('C1') })), []).questions[0]
  for (const [type, role, fits] of [['explain', undefined, true], ['cause', undefined, false], ['cause', 'fact', false], ['cause', 'cause', true], ['impact', undefined, false], ['impact', 'fact', true], ['impact', 'absent', true],
    ['impact', 'complete', true], ['impact', 'cause', false], ['compare', undefined, false], ['compare', 'fact', false], ['compare', 'choice', true]]) {
    const result = ask(type, role)
    assert.equal(result.todo.some(t => t.code === 'role'), !fits, type + ' ' + role)
    if (!fits) assert.notEqual(result.level, 'confirmed', type + ' ' + role)
  }
  assert.deepEqual([ask('impact', 'fact').status, ask('impact', 'fact').level], ['answered', 'confirmed'])
  // Whoever asks where something is used must at least have searched for it.
  for (const scans of [[], [scan('S1', 'Foo', { files: 0 })], [scan('S1', 'Foo', { total: 2001 })], [scan('S1', 'Foo', { q: 'Q2' })]]) assert.deepEqual([ask('impact', 'fact', scans).level, ask('impact', 'fact', scans).todo.map(t => t.code)], ['likely', ['no-scan']])
  assert.equal(ask('explain', 'fact', []).level, 'confirmed')
})

test('leaving out an awkward search does not make something unused', () => {
  const hit = as => [{ q: 'Q1', path: 'a', line: 1, nth: 0, text: 'x', by: ['S3'], as }], scans = [scan('S1', 'Foo'), scan('S2', 'bar'), scan('S3', 'baz')]
  const absent = { id: 'C1', q: 'Q1', role: 'absent', text: 't', supports: ['S1', 'S2'] }, other = { id: 'C2', q: 'Q1', text: 'baz is read in a', supports: ['S3', 'E1'] }
  const build = (answer, ...claims) => ledger({ questions: [{ id: 'Q1', type: 'impact', text: 'q', answer }], evidence: [code('E1')], scans, claims, ...upheld(...claims.map(c => c.id)) })
  const level = (l, hits) => { const { level, reasons } = levelOf(l, 'C1', hits); return [level, ...reasons.map(r => r.code)] }
  // As the answer it speaks for every search of the question, even for one that another claim explains.
  assert.deepEqual([level(build('C1', absent), hit('in')), level(build('C1', absent), hit(null)), level(build('C1', absent, other), hit('in')), level(build('C1', absent), hit('out'))], [['guess', 'found'], ['likely', 'unsorted'], ['guess', 'found'], ['confirmed']])
  assert.equal(evaluate(issue(build('C1', absent), hit('in')), hit('in')).questions[0].status, 'open')
  // What another question looked for says nothing about this one, not even when that search failed.
  const two = build('C1', absent), broken = { ...scan('S9', 'id'), q: 'Q2', total: 9000 }
  two.questions.push({ id: 'Q2', type: 'explain', text: 'other' }); two.scans = [...scans, broken]
  assert.deepEqual(level(two, [...hit('out'), { q: 'Q2', path: 'b', line: 1, nth: 0, text: 'id', by: ['S9'], as: null }]), ['confirmed'])
  assert.deepEqual(level({ ...build('C1', absent), scans: [...scans, { ...broken, q: 'Q1' }] }, hit('out'))[0], 'likely')
  // As a part it answers for the searches that nobody mentions. A claim that was rewritten mentions nothing.
  assert.deepEqual([level(build('C2', absent, other), hit('in')), level(build('C3', absent, { ...other, id: 'C3', supports: ['E1'] }), hit('in')), level(build('C3', absent, other, { id: 'C3', q: 'Q1', text: 'z', supports: ['E1'], replaces: 'C2' }), hit('in'))], [['confirmed'], ['guess', 'found'], ['guess', 'found']])
})

test('every page behind a claim has been opened again, wherever it stands', () => {
  const page = (id, path = id) => ({ id, kind: 'web', url: 'https://docs.example.com/' + path }), evidence = [code('E1'), page('E2'), code('E3'), { id: 'E4', kind: 'log' }]
  const matrix = { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: 'x', by: ['E2'] }, { c: 'X1', o: 'O2', unknown: 'u' }], pick: 'O1' }
  const places = {
    table: [{ role: 'choice', supports: ['E1'] }], objection: [{ supports: ['E1'], against: ['E2'], settled: [{ against: 'E2', by: ['E3'], why: 'w' }] }], answer: [{ supports: ['E1'], against: ['E3'], settled: [{ against: 'E3', by: ['E2'], why: 'w' }] }],
    rival: [{ role: 'cause', supports: ['E1', 'E4'], rivals: ['C3'] }, { id: 'C3', q: 'Q1', role: 'cause', text: 'r', supports: ['E1'], against: ['E2'] }]
  }
  for (const [name, [claim, ...more]] of Object.entries(places)) {
    const build = (...others) => ledger({ questions: [{ id: 'Q1', type: 'explain', text: 'q', official: ['docs.example.com'], matrix }], evidence, claims: [{ id: 'C1', q: 'Q1', text: 't', ...claim }, ...more, ...others], briefs: [brief('B1'), brief('B2', 'source-researcher')], reviews: [review('B1', 'upheld')] })
    const lacking = levelOf(build())
    assert.deepEqual([lacking.level, lacking.reasons.map(r => [r.code, r.role])], ['likely', [['review', 'source-researcher']]], name)
    // One visit counts for every claim that rests on the page, as long as that approval stands.
    const l = build({ id: 'C2', q: 'Q1', text: 'p', supports: ['E2'] })
    l.reviews.push({ brief: 'B2', target: 'C2', verdict: 'upheld' })
    assert.equal(levelOf(l).level, 'confirmed', name)
    issue(l); l.claims.find(c => c.id === 'C2').text = 'something else'
    assert.equal(evaluate(l, []).claims.get('C1').level, 'likely', name)
    l.reviews = [review('B1', 'upheld'), { brief: 'B2', target: 'C2', verdict: 'weakened' }]
    assert.equal(levelOf(l).level, 'likely', name)
  }
})

test('a page is opened for each claim that it supports by itself', () => {
  // Whether the page says what was quoted is one question. Whether that is enough for this claim is another.
  const evidence = [{ id: 'E1', kind: 'web', url: 'https://docs.example.com/a' }], claims = [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'p', supports: ['E1'] }]
  const l = ledger({ evidence, claims, briefs: [brief('B1', 'source-researcher')], reviews: [{ brief: 'B1', target: 'C2', verdict: 'upheld' }] })
  assert.deepEqual([levelOf(l).level, levelOf(l, 'C2').level], ['likely', 'confirmed'])
})

test('the state of the review is told as it is', () => {
  const told = (...reviews) => codes(levelOf(ledger({ evidence: [code('E1')], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }], briefs: [brief('B1'), brief('B2')], reviews })))
  assert.deepEqual([told(), told(review('B1', 'weakened')), told(review('B1', 'refuted')), told(review('B1', 'undecided')), told(review('B1', 'undecided'), review('B2', 'upheld')), told(review('B1', 'weakened'), review('B2', 'upheld'))],
    [['review'], ['weakened'], ['disputed'], ['undecided'], [], ['weakened']])
})

test('an answer that is held down by a check says so', () => {
  const claims = [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'k', supports: ['E1'] }]
  const ask = (...ids) => evaluate(issue(ledger({ evidence: [code('E1')], claims, questions: [{ id: 'Q1', type: 'explain', text: 'q', answer: 'C1', checks: [{ id: 'K1', text: 'k', by: ['C2'] }] }], ...upheld(...ids) })), []).questions[0]
  assert.deepEqual([ask('C1').level, ask('C1').status, ask('C1').held], ['likely', 'answered', [{ code: 'check-level', ids: ['K1', 'C2'], level: 'likely' }]])
  assert.deepEqual([ask('C1', 'C2').held, ask('C2').held], [[], []])
})

// An approval speaks about what the reviewer saw. Each change below was once missed.
test('an approval ends when anything it covered is replaced', () => {
  const matrix = { criteria: [{ id: 'X1', text: 'c' }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells: [{ c: 'X1', o: 'O1', text: 'x', by: ['E1'] }, { c: 'X1', o: 'O2', text: 'y', by: ['E2'] }], pick: 'O1' }
  const rows = () => [{ q: 'Q1', path: 'a', line: 1, nth: 0, text: 'x', by: ['S1'], as: 'in' }, { q: 'Q1', path: 'b', line: 1, nth: 0, text: 'x', by: ['S1'], as: 'out', label: 'test', reason: 'never runs' }]
  const build = (role, extra) => ledger({ questions: [{ id: 'Q1', type: 'explain', text: 'q', matrix: structuredClone(matrix) }], evidence: [code('E1', { excerpt: 'a' }), code('E2', { excerpt: 'b' }), { id: 'E3', kind: 'log', excerpt: 'c' }, code('E4', { excerpt: 'd' })],
    scans: [scan('S1', 'Foo'), scan('S2', 'bar')], claims: [{ id: 'C1', q: 'Q1', role, text: 't', ...extra }, { id: 'C2', q: 'Q1', role: 'cause', text: 'r', supports: ['E1'], against: ['E4'] }, { id: 'C3', q: 'Q1', text: 'p', supports: ['E1'] }], ...upheld('C1', 'C3') })
  const after = (l, change) => { const hits = rows(); assert.equal(evaluate(issue(l, hits), hits).claims.get('C1').level, 'confirmed', 'before the change'); change(l, hits); return codes(evaluate(l, hits).claims.get('C1')) }
  const claim = l => l.claims[0]
  const fact = () => build('fact', { supports: ['E1', 'C3'] }), cause = () => build('cause', { supports: ['E1', 'E3'], rivals: ['C2'] }), list = () => build('complete', { supports: ['S1', 'S2'] }), asked = () => { const l = fact(); Object.assign(l.questions[0], { answer: 'C1', plain: 'p' }); return l }, choice = () => build('choice', { supports: ['E1'] })
  for (const [name, l, change] of [
    ['another quotation under the same ID', fact(), l => { l.evidence[0].excerpt = 'z' }], ['another part under the same ID', fact(), l => { l.claims[2].text = 'z' }], ['more support', fact(), l => { claim(l).supports.push('E2') }], ['another reason against an objection', build('fact', { supports: ['E1'], against: ['E4'], settled: [{ against: 'E4', by: ['E2'], why: 'w' }] }), l => { claim(l).settled[0].why = 'z' }],
    ['another observation', cause(), l => { l.evidence[2].excerpt = 'z' }], ['another reason against the rival is cited', cause(), l => { claim(l).supports.push('E2') }],
    ['a hit sorted out', list(), (l, hits) => { hits[0].as = 'out' }], ['a new hit', list(), (l, hits) => { hits.push({ ...hits[0], path: 'c', as: 'in' }) }], ['another search', list(), l => { l.scans[0].not = ['x/**'] }],
    ['another question', asked(), l => { l.questions[0].text = 'z' }], ['another kind of question', asked(), l => { l.questions[0].type = 'compare' }], ['another explanation', asked(), l => { l.questions[0].plain = 'z' }], ['a line that left its comment', list(), (l, hits) => { hits[1].comment = true }],
    // Whoever gives a reason beside a label has given both to the reviewer.
    ...[['another reason', hit => { hit.reason = 'z' }], ['another label', hit => { hit.label = 'z' }]].map(([name, change]) => [name, Object.assign(list(), { rules: 9 }), (l, hits) => change(hits[1])]),
    ['another pick', choice(), l => { l.questions[0].matrix.pick = 'O2' }], ['another cell', choice(), l => { l.questions[0].matrix.cells[1].text = 'z' }], ['evidence of a cell', choice(), l => { l.evidence[1].excerpt = 'z' }]
  ]) assert.ok(after(l, change).includes('review-outdated'), name)
  // A page weighs more once its place is called official, and nobody has judged that yet. Another place changes nothing.
  const pinned = (rules, official) => { const l = { ...build('fact', { supports: ['E1', 'E5'] }), rules }; l.questions[0].official = official; l.evidence.push({ id: 'E5', kind: 'web', url: 'https://blog.example.net/a', quote: 'q' }); return pinOf(claim(l), l, []) }
  assert.notEqual(pinned(5, ['blog.example.net']), pinned(5, [])); assert.equal(pinned(5, ['docs.example.com']), pinned(5, [])); assert.equal(pinned(4, ['blog.example.net']), pinned(4, []))
  // What the reader is told belongs to the answer only. Ledgers under the earlier rules did not cover it, and their approvals stay as they were.
  assert.deepEqual([after(fact(), l => { l.questions[0].plain = 'z' }), after({ ...asked(), rules: 2 }, l => { l.questions[0].plain = 'z' })], [[], []])
  // Line numbers, labels and the way to verify are not part of the judgement.
  assert.deepEqual(after(list(), (l, hits) => { hits[0].line = 9; hits[0].label = 'read'; claim(l).check = 'ask' }), [])
})

test('an answered counterexample is judged again by someone who saw the answer', () => {
  const l = ledger({ evidence: [code('E1'), code('E2'), code('E3')], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }], briefs: [brief('B1'), brief('B2')], reviews: [review('B1', 'upheld')] })
  const level = () => evaluate(l, []).claims.get('C1')
  issue(l)
  assert.equal(level().level, 'confirmed')
  l.reviews.push(review('B2', 'refuted', { counter: ['E2'] }))
  assert.equal(level().level, 'refuted')
  l.claims[0].settled = [{ against: 'E2', by: ['E3'], why: 'w' }]
  assert.deepEqual([level().level, codes(level())], ['likely', ['review-outdated']])
  l.briefs.push({ ...brief('B3'), targets: { C1: pinOf(l.claims[0], l, []) } })
  l.reviews.push(review('B3', 'upheld'))
  assert.equal(level().level, 'confirmed')
})

test('a deep investigation does not count a review without a view', () => {
  const l = ledger({ depth: 'deep', evidence: [code('E1')], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }], briefs: [brief('B1'), brief('B2', 'claim-refuter', 'support')], reviews: [review('B1', 'upheld'), review('B2', 'upheld')] })
  assert.deepEqual(levelOf(l).reasons.map(r => [r.code, r.count]), [['review', 1]])
})

test('everything a claim stands on is listed in one place', () => {
  const matrix = { cells: [{ c: 'X1', o: 'O1', by: ['E6'] }] }
  const c = { id: 'C1', q: 'Q1', role: 'choice', text: 't', supports: ['E1', 'S1', 'C2'], against: ['E2'], settled: [{ against: 'E3', by: ['E4'], why: 'w' }], rivals: ['C3'] }
  const l = ledger({ questions: [{ id: 'Q1', type: 'compare', text: 'q', matrix }], claims: [c], reviews: [review('B1', 'refuted', { counter: ['E3', 'E5'] })] })
  assert.deepEqual(basisOf(c, l).sort(), ['C2', 'C3', 'E1', 'E2', 'E3', 'E4', 'E5', 'E6', 'S1'])
  assert.throws(() => levelOf(ledger({ evidence: [{ id: 'E1', kind: 'rumour' }], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'] }] })), /unknown kind of evidence: rumour/)
})

test('official places are declared by host and path, not claimed by the page', () => {
  const q = { official: ['github.com/nodejs', 'https://www.example.org/docs'] }
  for (const [url, expected] of [['https://github.com/nodejs/node', true], ['https://raw.githubusercontent.com/nodejs/node/main/README.md', true], ['https://raw.githubusercontent.com/other/node/main/README.md', false], ['https://github.com/nodejs-fake/node', false], ['https://github.com/other', false],
    ['https://example.org/docs/a', true], ['https://example.org/blog', false], ['https://example.org.evil.test/docs/a', false], ['https://sub.example.org/docs/a', true], ['not a url', false]]) {
    assert.equal(isOfficial(url, q), expected, url)
  }
  assert.ok(isOfficial('https://a.test/x', { matrix: { options: [{ official: ['a.test'] }] } }))
  assert.equal(LEVELS.length, 4)
})

test('changed surroundings hold a claim back, wherever the quotation is used', () => {
  const states = new Map([['E2', 'around']]), all = [code('E1'), code('E2'), { id: 'E3', kind: 'log' }]
  const around = (claim, more = {}) => levelOf(ledger({ evidence: all, claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E1'], ...claim }, ...(more.claims ?? [])], briefs: [brief('B1')], reviews: [review('B1', 'upheld')], ...more.ledger }), 'C1', [], states)
  assert.deepEqual([around({ supports: ['E2'] }).level, codes(around({ supports: ['E2'] }))], ['likely', ['around']])
  assert.deepEqual(codes(around({ supports: ['E1', 'E2'] })), ['around'])
  // An objection that was answered with it, and a rival that was ruled out with it.
  assert.deepEqual(codes(around({ against: ['E1'], settled: [{ against: 'E1', by: ['E2'], why: 'w' }] })), ['around'])
  assert.deepEqual(codes(around({ role: 'cause', supports: ['E1', 'E3'], rivals: ['C2'] }, { claims: [{ id: 'C2', q: 'Q1', role: 'cause', text: 'r', supports: ['E1'], against: ['E2'] }] })), ['around'])
  assert.equal(around({}).level, 'confirmed')
})

test('what an author holds against a rival cause was not approved before it was there', () => {
  const l = ledger({ evidence: [code('E1'), { id: 'E2', kind: 'log' }, code('E3')], claims: [{ id: 'C1', q: 'Q1', role: 'cause', text: 't', supports: ['E1', 'E2'], rivals: ['C2'] }, { id: 'C2', q: 'Q1', role: 'cause', text: 'r', supports: ['E2'] }], briefs: [brief('B1')], reviews: [review('B1', 'upheld')] })
  assert.deepEqual(codes(levelOf(l)), ['rival'])
  l.claims[1].against = ['E3']
  assert.deepEqual(codes(evaluate(l, []).claims.get('C1')), ['review-outdated'])
  assert.equal(levelOf(l).level, 'confirmed')
  // A cause that takes the place of its own rival is no rival of itself.
  assert.deepEqual(codes(levelOf(ledger({ ...l, claims: [{ ...l.claims[0], replaces: 'C2' }, l.claims[1]] }))), [])
  // Ledgers of the earlier rules keep the approvals that were given under them.
  const old = { ...l, rules: 3, claims: [l.claims[0], { ...l.claims[1], against: undefined }] }
  issue(old); old.claims[1].against = ['E3']
  assert.equal(evaluate(old, []).claims.get('C1').level, 'confirmed')
})

test('a search must say what it shows, and what it left out counts', () => {
  const scan = (id, extra) => ({ id, q: 'Q1', find: id, files: 3, total: 0, limit: 2000, ...extra }), claim = { id: 'C1', q: 'Q1', role: 'absent', text: 't', supports: ['S1', 'S2'] }
  const level = (scans, extra) => levelOf(ledger({ questions: [{ id: 'Q1', type: 'impact', text: 'q', answer: 'C1' }], scans, claims: [{ ...claim, ...extra }], briefs: [brief('B1')], reviews: [review('B1', 'upheld')] }))
  assert.equal(level([scan('S1'), scan('S2')]).level, 'confirmed')
  assert.deepEqual(codes(level([scan('S1'), scan('S2')], { role: undefined })), ['role-missing'])
  // A search that found too much counts although nobody mentions it, until a narrower one takes its place.
  assert.deepEqual(codes(level([scan('S1'), scan('S2'), scan('S3', { total: 2001 })])), ['scan-unusable'])
  assert.equal(level([scan('S1'), scan('S2', { replaces: 'S3' }), scan('S3', { total: 2001 })]).level, 'confirmed')
  // Settings with secrets may use the name. A bare key cannot.
  assert.deepEqual(level([scan('S1', { skipped: { secret: ['k8s/secret.yaml', 'a.pem', '.ssh/id_rsa'] } }), scan('S2')]).reasons, [{ code: 'sealed', ids: ['S1'], count: 1, text: ['k8s/secret.yaml'] }])
})

// "The limit is 8,000 and nothing overrides it" is a plain fact, and half of it rests on a search.
test('a search holds a plain fact back as well, when something in it was left open', () => {
  const scan = extra => ({ id: 'S1', q: 'Q1', find: 'FreeLimit', files: 3, total: 1, limit: 2000, ...extra }), hit = as => ({ q: 'Q1', path: 'a', line: 1, nth: 0, text: 'x', by: ['S1'], as })
  const level = (extra, hits, supports = ['E1', 'S1']) => levelOf(ledger({ evidence: [code('E1')], scans: [scan(extra)], claims: [{ id: 'C1', q: 'Q1', text: 't', supports }], briefs: [brief('B1')], reviews: [review('B1', 'upheld')] }), 'C1', hits)
  assert.equal(level({}, [hit('in')]).level, 'confirmed')
  assert.deepEqual(level({ skipped: { ignored: ['config/local.json'] } }, [hit('in')]).reasons, [{ code: 'unread', ids: ['S1'], count: 1, text: ['config/local.json'] }])
  assert.deepEqual([codes(level({}, [hit(null)])), codes(level({}, [hit('unsure')])), codes(level({ total: 2001 }, [])), codes(level({ skipped: { secret: ['k8s/secret.yaml'] } }, []))], [['unsorted'], ['unsure'], ['scan-unusable'], ['sealed']])
  // A search that the claim does not cite is none of its business.
  assert.equal(level({ skipped: { ignored: ['config/local.json'] } }, [hit(null)], ['E1']).level, 'confirmed')
})

test('an answer out of documents is marked as such', () => {
  const written = (role, type = 'explain') => evaluate(issue(ledger({ questions: [{ id: 'Q1', type, text: 'q', answer: 'C1' }], evidence: [code('E1', { nature: 'document' }), { id: 'E2', kind: 'doc' }, code('E3')], claims: [{ id: 'C1', q: 'Q1', role, text: 't', supports: role === 'documented' ? ['E1', 'E2'] : ['E3'] }], briefs: [brief('B1')], reviews: [review('B1', 'upheld')] })), []).questions[0]
  assert.deepEqual([written('documented').level, written('documented').written], ['confirmed', true])
  assert.deepEqual([written('fact').level, written('fact').written], ['confirmed', false])
  // A specification that was handed over is no observation and no support for what the system does.
  assert.deepEqual(codes(levelOf(ledger({ evidence: [{ id: 'E2', kind: 'doc' }], claims: [{ id: 'C1', q: 'Q1', text: 't', supports: ['E2'] }] }))), ['indirect'])
  assert.deepEqual(codes(levelOf(ledger({ evidence: [code('E1'), { id: 'E2', kind: 'doc' }, code('E3')], claims: [{ id: 'C1', q: 'Q1', role: 'cause', text: 't', supports: ['E1', 'E2'], rivals: ['C2'] }, { id: 'C2', q: 'Q1', role: 'cause', text: 'r', supports: ['E1'], against: ['E3'] }], briefs: [brief('B1')], reviews: [review('B1', 'upheld')] }))), ['no-observation'])
})

test('an approval covers what the reviewer read about each line: why it was sorted so, and that it was there', () => {
  const hit = more => [{ q: 'Q1', path: 'a.json', line: 5, nth: 0, text: '"uses": "mailer"', by: ['S1'], as: 'in', label: 'only a test', ...more }], l = rules => ({ ...ledger({ scans: [{ id: 'S1', q: 'Q1', find: 'mailer', files: 1, total: 1, limit: 2000 }], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'c', supports: ['S1'] }], ...upheld('C1') }), rules })
  const isKept = (rules, now) => pinOf(l(rules).claims[0], l(rules), hit()) === pinOf(l(rules).claims[0], l(rules), hit(now))
  assert.deepEqual([{}, { line: 9 }, { label: 'the monthly bill' }, { since: 1 }, { as: 'out' }].map(now => isKept(9, now)), [true, true, false, false, false])
  // Under the earlier rules the reason was no part of an approval, and those that were given stay. A line that came later was never approved.
  assert.deepEqual([{ label: 'the monthly bill' }, { since: 1 }].map(now => isKept(8, now)), [true, false])
})
