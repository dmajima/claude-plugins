// Write a ledger with confirmed answers of three kinds, as the version of today makes it: node tests/v100/plugins/investigation/fixtures/make.mjs <new folder>
// Do this before a version is published that raises FORMAT, RULES or READING, and test that the next one still opens it (recheck.test.mjs).
import { createHash } from 'node:crypto'
import { cpSync, existsSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { fee, open, project, put, result } from '../helper.mjs'

const target = resolve(process.argv[2] ?? '')
if (!process.argv[2] || existsSync(target)) throw Error('usage: make.mjs <new folder>')
const id = '20260102_01_' + target.split(/[\\/]/).at(-1), root = project(), t = await open(root), sum = text => createHash('sha256').update(text).digest('hex')
put(t.dir, 'inputs/app.out', '2026-01-02 10:00 start\n2026-01-02 10:01 fee is 550 for total 5000, the limit is 8000\n')
await t.add({ title: 'Shipping', request: 'Find the rule, its uses, and why 5000 is not free',
  questions: [{ id: 'Q1', type: 'explain', text: 'When is shipping free?', plain: 'Members never pay. Others do not pay from 8000 on.', assumed: ['The settings of the repository are used'], answer: 'C3', checks: [{ id: 'K1', text: 'Is the limit overridden?', by: ['C2'] }] },
    { id: 'Q2', type: 'impact', text: 'Where does the limit stand?', answer: 'C4' }, { id: 'Q3', type: 'cause', text: 'Why is an order of 5000 not free?', answer: 'C5' }],
  evidence: [{ ...fee, fact: 'Members pay nothing, others from the limit on' }, { id: 'E2', path: 'app.config', lines: 1, expect: '8000', fact: 'The limit is 8000' }, { id: 'E3', kind: 'log', path: 'inputs/app.out', lines: 2, expect: 'the limit is 8000', origin: 'the server', fact: 'The order paid because the limit was 8000' }],
  scans: [{ id: 'S1', q: 'Q2', find: 'FreeLimit' }, { id: 'S2', q: 'Q2', find: '5000' }], sort: [{ q: 'Q2', match: 'src/**', as: 'in', label: 'reads it' }, { q: 'Q2', match: 'app.config', as: 'in', label: 'sets it' }, { q: 'Q2', match: 'docs/**', as: 'out', reason: 'a document' }],
  claims: [{ id: 'C1', q: 'Q1', text: 'Members always ship free', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: 'The limit is set to 8000', supports: ['E2'] }, { id: 'C3', q: 'Q1', text: 'Members always ship free, others from 8000 on', supports: ['C1', 'C2'] },
    { id: 'C4', q: 'Q2', role: 'complete', text: 'One file reads the limit and one sets it', supports: ['S1', 'S2'] },
    { id: 'C5', q: 'Q3', role: 'cause', text: 'The settings raise the limit to 8000', supports: ['E1', 'E2', 'E3'], rivals: ['C6'] }, { id: 'C6', q: 'Q3', role: 'cause', text: 'The customer was taken for a guest', supports: ['E1'], against: ['E3'] }] })
await t.do('brief', '--for', 'claim-refuter', '--targets', 'C1,C2,C3,C4,C5')
await t.add({ reviews: ['C1', 'C2', 'C3', 'C4', 'C5'].map(name => result('B1', name, 'upheld')) })
console.log(await t.do('show'))
// The same bytes on every machine: another name, fixed times, and a commit that no repository has.
const ledger = JSON.parse(readFileSync(join(t.dir, 'investigation.json'), 'utf8').replaceAll(t.task, id).replace(/"\d{4}-\d\d-\d\dT[\d:.]+Z"/g, '"2026-01-02T00:00:00.000Z"').replace(/"commit": "[0-9a-f]{40}"/g, `"commit": "${'1'.repeat(40)}"`))
cpSync(join(t.dir, 'inputs'), join(target, 'inputs'), { recursive: true }); cpSync(join(t.dir, ledger.hits), join(target, ledger.hits))
writeFileSync(join(target, 'investigation.json'), JSON.stringify({ ...ledger, seal: sum(JSON.stringify({ ...ledger, seal: undefined })) }, null, 2) + '\n')
