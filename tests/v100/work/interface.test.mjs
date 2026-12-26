// V100-14　入口。引数の誤り、理由コード、終了コード。どの呼び出しでも結果が 1 行の JSON になることは、bench.mjs が確かめる。
import assert from 'node:assert/strict'
import { chmodSync, readFileSync, readdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { call, each, install, project, readme, windows, work } from './bench.mjs'

const id = '20260101_01_x'
const sha = '0'.repeat(64)
const place = ['--plugin', 'a', '--file', 'a.json']

test('V100-14 引数の誤りは、USAGE と終了コード 1 で返し、何も変えない', async () => {
  const sample = project()
  const update = { '--task': id, '--sha': sha, '--status': '進行中', '--done': 'x', '--next': 'x' }
  const changed = changes => ['update', ...Object.entries({ ...update, ...changes }).flatMap(([name, value]) => (value === undefined ? [] : [`${name}=${value}`])), '--apply']
  const start = (...more) => ['start', '--topic', 'x', '--goal', 'x', '--apply', ...more]
  const cases = [
    [], ['settings'], ['settings', 'delete', ...place], ['Start'], ['constructor'], ['--apply'], ['--root', sample.root, 'start'],
    ['start'], ['start', '--topic', 'x'], ['start', '--goal', 'x'], start('余分'), start('--task', id), start('--force'), start('--gitignore', 'yes'), start('--owner', ''),
    start('--owner', 'あ'.repeat(201)), start('--root', ''), ['start', '--topic', 'x', '--goal', '- x'], ['start', '--topic', 'x', '--goal'],
    ...['', ' ', 'a\nb', 'a\u0085b', 'a\u2028b', '[a](b)'].map(goal => ['start', '--topic', 'x', `--goal=${goal}`, '--apply']),
    ['resume'], ['resume', '--task', id, '--apply'], ['resume', '--task', ''],
    ...Object.keys(update).map(name => changed({ [name]: undefined })), changed({ '--status': '終了' }), changed({ '--status': '未知' }),
    changed({ '--sha': sha.slice(1) }), changed({ '--sha': 'A'.repeat(64) }), changed({ '--sha': 'none' }), changed({ '--done': 'a\nb' }), changed({ '--next': '[a](b)' }),
    ['unlock'], ['unlock', '--confirmed', '--apply'], ['unlock', '--target', id, ...place], ['unlock', '--target', id, '--scope', 'user'], ['unlock', '--plugin', 'a'], ['unlock', '--file', 'a.json'],
    ['settings', 'get'], ['settings', 'get', '--plugin', 'a'], ['settings', 'get', ...place, '--scope', 'global'], ['settings', 'get', ...place, '--apply'],
    ['settings', 'put', ...place, '--sha', 'なし'], ['settings', 'put', ...place, '--scope', 'user', '--gitignore', 'add']
  ]
  await each(cases, async args => {
    const result = await call(args, { cwd: sample.root, input: '{"formatVersion":1}' })
    assert.deepEqual([result.ok, result.reason], [false, 'USAGE'], `${JSON.stringify(args)}\n${result.stdout}`)
  })
  assert.deepEqual(sample.list('.agent'), [])
  // - で始まる値は、= でつなげば渡せる。
  await sample.pass(['start', '--topic', 'x', '--goal=- x', '--apply', '--owner', 'あ'.repeat(200)])
})

test('V100-14 理由コードの一覧は、README と、実際に使っている符号の両方に一致する', async () => {
  const folder = dirname(readme)
  const { reasons } = await import(pathToFileURL(join(folder, 'report.mjs')).href)
  const rows = readFileSync(readme, 'utf8').split('## 理由コード')[1].split('\n## ')[0].matchAll(/^\| `([A-Z_]+)` \| (.+) \|$/gm)
  assert.deepEqual([...rows].map(([, code, meaning]) => [code, meaning]), Object.entries(reasons))
  const code = readdirSync(folder).filter(name => name.endsWith('.mjs') && name !== 'report.mjs').map(name => readFileSync(join(folder, name), 'utf8')).join('\n')
  const used = new Set([...code.matchAll(/'([A-Z]+(?:_[A-Z]+)+|USAGE|INTERNAL)'/g)].map(([, name]) => name).filter(name => name !== 'GIT_ALLOW_PROTOCOL'))
  const system = ['EPERM', 'EACCES', 'EBUSY', 'ENOENT', 'EEXIST', 'ENOTEMPTY']
  assert.deepEqual([...used].filter(name => !system.includes(name)).sort(), Object.keys(reasons).sort())
})

test('V100-14 読み書きの失敗と想定外の失敗も、JSON と終了コード 1 で返す', async t => {
  const sample = project()
  const start = ['start', '--topic', 'x', '--goal', 'x', '--apply']
  const broken = install(['tasks.mjs', '  const now = clock()\n  const day', '  const now = clock().missing.value\n  const day'])
  assert.equal((await sample.refuse('INTERNAL', start, { script: broken })).stdout.split('\n').length, 2)
  await sample.refuse('NODE_TOO_OLD', start, { script: install(['work.mjs', "process.versions.node.split('.')[0]", "'22.9.0'.split('.')[0]"]) })
  assert.deepEqual(sample.list(work), [])
  if (windows || process.getuid() === 0) return t.diagnostic('書けない場所は、Linux の普通の利用者で確かめる')
  sample.put(`${work}/x`, '')
  chmodSync(sample.at(work), 0o500)
  t.after(() => chmodSync(sample.at(work), 0o700))
  assert.match((await sample.refuse('IO_FAILED', start)).message, /EACCES/)
})
