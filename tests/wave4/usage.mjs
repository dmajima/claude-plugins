import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { linkSync, mkdirSync, readFileSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const plugin = process.argv[2] && process.argv[2] !== '--links' ? resolve(process.argv[2]) : join(repo, 'plugins/session-usage')
const tool = join(plugin, 'references/scripts/local-usage.mjs')
const home = sandbox('usage-')
const root = join(home, '対象 repo')
const task = '20261213_01_確認'
const dir = join(root, '.agent/.local/work', task)
const inputs = join(dir, 'inputs')
mkdirSync(inputs, { recursive: true })
const input = '匿名 使用量.csv'
const file = join(inputs, input)
const progress = join(dir, 'progress.md')
const header = 'input_uncached,cache_write,cache_read,output'
const sample = header + '\r\n60,0,40,20\r\n15,5,30,10\r\n'
const canary = 'fixture-only-sensitive-text'
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home }
writeFileSync(progress, canary)
writeFileSync(join(inputs, 'unrelated.csv'), canary)
const original = readdirSync(root, { recursive: true })
function run(expectOK, name = input, id = task, ...extras) {
  const result = spawnSync(process.execPath, [tool, '--root', root, '--task', id, '--input', name, ...extras],
    { cwd: home, env, encoding: 'utf8', timeout: 10000, windowsHide: true })
  assert.equal(result.status, expectOK ? 0 : 1, result.stderr)
  assert.ok(!(result.stdout + result.stderr).includes(canary))
  if (!expectOK) {
    assert.equal(result.stdout, '')
    assert.match(result.stderr, /Cannot summarize/)
    return
  }
  return JSON.parse(result.stdout)
}

run(false)
writeFileSync(file, sample)
run(false, input, task, '--task', task)
run(false, input, task, '--input', input)
run(false, input, task, '--root', root)
assert.deepEqual(run(true), { records: 2, input_uncached: 75, cache_write: 5, cache_read: 70, output: 30, total: 180 })
assert.equal(readFileSync(file, 'utf8'), sample)
for (const name of ['../escape.csv', 'C:/raw.csv', 'logs.jsonl', 'sub\\table.csv', 'nul.csv', canary + '.csv']) run(false, name)
run(false, input, '../outside')
run(false, input, task, '--copy')
for (const text of ['', header, header + ',time\n1,2,3,4,0', 'usage,tokens\n1,2',
  JSON.stringify({ message: canary, id: 10, timestamp: 0 }), Buffer.from([0xfe, 0xff]), 'x'.repeat(1024 ** 2 + 1)]) {
  writeFileSync(file, text)
  run(false)
}
for (const row of [canary + ',0,0,0', '1,2,3', '1,2,3,4,5', '-1,0,0,1', '1e2,0,0,0',
  '1.0,2,3,4', ' 1,2,3,4', '1,0,,1', '9007199254740991,0,1,0', '9007199254740991,0,0,0\n0,1,0,0']) {
  writeFileSync(file, header + '\n' + row)
  run(false)
}
writeFileSync(file, header + '\n0,0,0,0')
assert.equal(run(true).total, 0)
assert.equal(readFileSync(progress, 'utf8'), canary)
assert.deepEqual(readdirSync(root, { recursive: true }).sort(), [...original, join('.agent/.local/work', task, 'inputs', input)].sort())
console.log('PASS anonymous counts, disjoint cache totals, invalid data and read-only boundaries')

if (process.argv.includes('--links')) {
  linkSync(file, join(inputs, 'alias.csv'))
  run(false)
  const linked = '20261213_02_link'
  symlinkSync(dir, join(root, '.agent/.local/work', linked), 'junction')
  writeFileSync(join(inputs, 'plain.csv'), sample)
  run(false, 'plain.csv', linked)
  console.log('PASS usage link refusal')
}
