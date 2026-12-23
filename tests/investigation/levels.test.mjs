// The level of a claim follows from the ledger. Expected values come from a rule table, not from the implementation.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { evaluate, isOfficial, LEVELS } from '../../plugins/investigation/references/scripts/ledger/level.mjs'

const code = (id, extra) => ({ id, kind: 'file', nature: 'code', path: 'a.cs', lines: [1, 2], ...extra })
const kinds = {
  code: code('E1'), commit: { id: 'E1', kind: 'commit' }, run: { id: 'E1', kind: 'run' }, log: { id: 'E1', kind: 'log' }, data: { id: 'E1', kind: 'data' },
  official: { id: 'E1', kind: 'web', url: 'https://docs.example.com/a' }, document: code('E1', { nature: 'document' }), comment: code('E1', { nature: 'comment' }),
  person: { id: 'E1', kind: 'person' }, blog: { id: 'E1', kind: 'web', url: 'https://blog.example.net/a' }
}
const direct = new Set(['code', 'commit', 'run', 'log', 'data', 'official'])
function ledger(parts = {}) {
  return { depth: 'standard', questions: [{ id: 'Q1', type: 'explain', text: 'q', official: ['docs.example.com'] }], claims: [], evidence: [], scans: [], briefs: [], reviews: [], gaps: [], ...parts }
}
const brief = (id, role = 'claim-refuter', lens) => ({ id, for: role, lens, targets: {} })
const review = (id, verdict, extra) => ({ brief: id, target: 'C1', verdict, ...extra })
const levelOf = (l, id = 'C1', hits = [], states) => evaluate(l, hits, states).claims.get(id)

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
            const enough = { none: 0, one: 1, two: 2, 'twice the same view': 1, 'wrong role': 0, undecided: 0, weakened: 2, disputed: 2, counter: 2 }[reviews] >= (depth === 'deep' && !web ? 2 : 1)
            let expected
            if (objection === 'direct' || reviews === 'counter') expected = 'refuted'
            else if (!direct.has(name) || !fresh) expected = 'guess'
            else if (objection === 'indirect' || objection === 'old' || reviews === 'weakened' || reviews === 'disputed' || !enough) expected = 'likely'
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

const upheld = (...ids) => ({ briefs: [{ id: 'B1', for: 'claim-refuter', targets: {} }], reviews: ids.map(target => ({ brief: 'B1', target, verdict: 'upheld' })) })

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

test('a choice needs a complete table and known must criteria', () => {
  const matrix = (cells, pick = 'O1') => ({ criteria: [{ id: 'X1', text: 'c', must: true }], options: [{ id: 'O1', text: 'a' }, { id: 'O2', text: 'b' }], cells, pick })
  const level = m => levelOf(ledger({ questions: [{ id: 'Q1', type: 'compare', text: 'q', matrix: m }], evidence: [code('E1')], claims: [{ id: 'C1', q: 'Q1', role: 'choice', text: 't', supports: ['E1'] }], ...upheld('C1') }))
  assert.equal(level(matrix([{ c: 'X1', o: 'O1', text: 'x', by: ['E1'] }, { c: 'X1', o: 'O2', unknown: 'u' }])).level, 'confirmed')
  assert.deepEqual(level(matrix([{ c: 'X1', o: 'O1', text: 'x', by: ['E1'] }])).reasons.map(r => r.code), ['empty-cells'])
  assert.deepEqual(level(matrix([{ c: 'X1', o: 'O1', unknown: 'u' }, { c: 'X1', o: 'O2', text: 'x', by: ['E1'] }])).reasons.map(r => r.code), ['unknown-must'])
  assert.deepEqual(level(undefined).reasons.map(r => r.code), ['empty-cells'])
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
  const ask = (question, extra = {}) => evaluate(ledger({ evidence, claims, questions: [{ id: 'Q1', type: 'explain', text: 'q', ...question }], ...upheld('C1', 'C2'), ...extra }), []).questions[0]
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
})

test('official places are declared by host and path, not claimed by the page', () => {
  const q = { official: ['github.com/nodejs', 'https://www.example.org/docs'] }
  for (const [url, expected] of [['https://github.com/nodejs/node', true], ['https://github.com/nodejs-fake/node', false], ['https://github.com/other', false],
    ['https://example.org/docs/a', true], ['https://example.org/blog', false], ['https://example.org.evil.test/docs/a', false], ['https://sub.example.org/docs/a', true], ['not a url', false]]) {
    assert.equal(isOfficial(url, q), expected, url)
  }
  assert.ok(isOfficial('https://a.test/x', { matrix: { options: [{ official: ['a.test'] }] } }))
  assert.equal(LEVELS.length, 4)
})
