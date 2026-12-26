// tooling/ の写しと入口（設計書 8.1 節、11.3 節の「Schema の写しの一致」）。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'

const repo = join(dirname(fileURLToPath(import.meta.url)), '../../..')
const source = join(repo, 'sources/extension-toolkit/core/scripts/native/schemas')
const copy = join(repo, 'tooling/schemas')
const digest = path => createHash('sha256').update(readFileSync(path)).digest('hex')
const list = root => readdirSync(root, { recursive: true }).map(path => path.replaceAll('\\', '/')).filter(path => statSync(join(root, path)).isFile()).sort()

test('V100-10 Schema の写しが、正本と同じファイルと内容である', () => {
  assert.deepEqual(list(copy), list(source))
  for (const path of list(source)) assert.equal(digest(join(copy, path)), digest(join(source, path)), path)
})

test('V100-01 公式の Schema が、出典に書いた要約値と一致する', () => {
  const { files } = JSON.parse(readFileSync(join(source, 'agent-plugins-1.0.0/SOURCE.json'), 'utf8'))
  assert.ok(Object.keys(files).length >= 2)
  for (const [name, entry] of Object.entries(files)) assert.equal(digest(join(source, 'agent-plugins-1.0.0', name)), entry.sha256 ?? entry, name)
})

test('V100-10 入口が、同じコミットの生成器・検査器を呼ぶ', () => {
  const run = (...args) => spawnSync(process.execPath, [join(repo, 'tooling/toolkit.mjs'), ...args], { cwd: repo, encoding: 'utf8' })
  assert.match(run('--help').stdout, /scaffold\.mjs/)
  assert.match(run('check', '--help').stdout, /check\.mjs/)
  assert.match(run('layout').stderr, /layout\.mjs/)
  assert.equal(run('no-such-operation').status, 1)
})

test('V100-10 取り決めの文書に、全ての理由コードが、今の意味で載っている', async () => {
  const { reasons } = await import(new URL('../../../sources/extension-toolkit/core/scripts/native/reasons.mjs', import.meta.url))
  const text = readFileSync(join(repo, 'docs/restructure/contracts.md'), 'utf8')
  const missing = Object.entries(reasons).filter(([code, [, , meaning]]) => !text.split('\n').some(line => line.startsWith(`| \`${code}\` |`) && line.includes(meaning.replaceAll('|', '\\|')))).map(([code]) => code)
  assert.deepEqual(missing, [])
  // 廃止したコードが、表に残っていないこと。
  const section = text.split('\n## 4. ')[1].split('\n### 4.1 ')[0]
  const listed = [...section.matchAll(/^\| `([A-Z_]+)` \|/gm)].map(([, code]) => code)
  assert.deepEqual(listed.filter(code => !Object.hasOwn(reasons, code)), [])
})

test('V100-10 操作が止まったときの理由は、全て一覧にあり、取り決めの文書に載っている', async () => {
  const native = new URL('../../../sources/extension-toolkit/core/scripts/native/', import.meta.url)
  const { reasons, stops } = await import(new URL('reasons.mjs', native))
  // 例外に付けたものと、結果の reason に直接書いたもの。
  const used = readdirSync(native).filter(name => name.endsWith('.mjs')).flatMap(name => [...readFileSync(new URL(name, native), 'utf8').matchAll(/(?:\bcode: '|\breason: '|\?\? ')([A-Z]+(?:_[A-Z]+)*)'/g)].map(([, code]) => code))
  assert.ok(used.length >= 10, '検体の確かめ')
  assert.deepEqual([...new Set(used)].filter(code => !Object.hasOwn(stops, code) && !Object.hasOwn(reasons, code)), [])
  assert.deepEqual(Object.keys(stops).filter(code => !used.includes(code)), [], '使っていない理由')
  const section = readFileSync(join(repo, 'docs/restructure/contracts.md'), 'utf8').split('\n### 4.1 ')[1].split('\n## 5. ')[0]
  for (const [code, meaning] of Object.entries(stops)) assert.ok(section.includes(`| \`${code}\` | ${meaning} |`), code)
})
