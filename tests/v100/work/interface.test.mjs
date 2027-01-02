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
    start('--owner', 'あ'.repeat(201)), start('--root', ''), ['list', '--apply'], ['list', '--task', id], ['resume', '--task', id, '--owner', 'test:0001'],
    ['unlock', '--target', id, '--owner', 'test:0001'], ['settings', 'get', ...place, '--input', 'a.json'], ['settings', 'get', ...place, '--schema', ''], ['start', '--topic', 'x', '--goal', '- x'], ['start', '--topic', 'x', '--goal'],
    ...['', ' ', 'a\nb', 'a\u0085b', 'a\u2028b', '[a](b)', '設'.repeat(1001)].map(goal => ['start', '--topic', 'x', `--goal=${goal}`, '--apply']),
    ['folder', '--topic', 'x'], ['folder', '--apply', '--owner', 'test:0001'], ['folder', '--gitignore', 'add'],
    ['resume'], ['resume', '--task', id, '--apply'], ['resume', '--task', ''],
    ...Object.keys(update).map(name => changed({ [name]: undefined })), changed({ '--status': '終了' }), changed({ '--status': '未知' }),
    changed({ '--sha': sha.slice(1) }), changed({ '--sha': 'A'.repeat(64) }), changed({ '--sha': 'none' }), changed({ '--done': 'a\nb' }), changed({ '--next': '[a](b)' }), changed({ '--done': '設'.repeat(1001) }), changed({ '--next': '設'.repeat(1001) }), changed({ '--decision': '' }), changed({ '--decision': 'a\nb' }), changed({ '--decision': '設'.repeat(1001) }), ['start', '--topic', 'x', '--goal', 'x', '--decision', 'x', '--apply'],
    ['unlock'], ['unlock', '--confirmed', '--apply'], ['unlock', '--target', id, ...place], ['unlock', '--target', id, '--scope', 'user'], ['unlock', '--plugin', 'a'], ['unlock', '--file', 'a.json'],
    ['settings', 'get'], ['settings', 'get', '--plugin', 'a'], ['settings', 'get', ...place, '--scope', 'global'], ['settings', 'get', ...place, '--apply'],
    ['settings', 'put', ...place, '--sha', 'なし'], ['settings', 'put', ...place, '--scope', 'user', '--gitignore', 'add']
  ]
  await each(cases, async args => {
    const result = await call(args, { cwd: sample.root, input: '{"formatVersion":1}' })
    assert.deepEqual([result.ok, result.reason], [false, 'USAGE'], `${JSON.stringify(args)}\n${result.stdout}`)
  })
  assert.deepEqual(sample.list('.agent'), [])
  // - で始まる値は、= でつなげば渡せる。文は、1 つ 1,000 文字まで書ける。
  const { task, sha: first } = await sample.pass(['start', '--topic', 'x', '--goal=- x', '--apply', '--owner', 'あ'.repeat(200)])
  const long = '\u{20bb7}'.repeat(1000)
  await sample.pass(['update', '--task', task, '--sha', first, '--status', '完了', '--done', long, '--next', long, '--apply'])
})

test('V100-14 書き込む操作は、ロックに書く所有者が無ければ、何も変えずに止まる', async () => {
  const sample = project()
  const { task, sha: read } = await sample.start('作業')
  const before = sample.everything()
  const input = '{"formatVersion":1}'
  // 所有者を補わない呼び方で渡す。
  const direct = args => call([...args, '--root', sample.root], { input })
  for (const args of [['start', '--topic', '次', '--goal', '目的'], sample.update(task, read), ['settings', 'put', ...place]]) {
    assert.equal((await direct(args)).ok, true, 'プレビューには要らない')
    const refused = await direct([...args, '--apply'])
    assert.equal(refused.reason, 'OWNER_REQUIRED', refused.stdout)
    assert.match(refused.message, /claude-code:/)
  }
  assert.deepEqual(sample.everything(), before)
  // ロックを取らない解除には要らない。
  assert.equal((await direct(['unlock', '--target', task, '--confirmed', '--apply'])).reason, 'LOCK_NOT_FOUND')
})

test('V100-14 プラグインのスクリプトが直に読む部品は、README に書いたものだけで、どれも公開されている', async () => {
  const folder = dirname(readme)
  const table = readFileSync(readme, 'utf8').split('## プラグインのスクリプトから読む部品')[1].split('\n## ')[0]
  const promised = new Set([...table.matchAll(/^\| `([a-z]+\.mjs)` \| `([A-Za-z]+)/gm)].map(([, file, name]) => `${file} ${name}`))
  assert.ok(promised.size > 5)
  for (const item of promised) {
    const [file, name] = item.split(' ')
    assert.ok(name in await import(pathToFileURL(join(folder, file)).href), item)
  }
  const { openStore } = await import(pathToFileURL(join(folder, 'storage.mjs')).href)
  const returned = [...table.match(/`openStore\(.*返すのは、(.*) \|$/m)[1].matchAll(/`([a-z]+)`/g)].map(([, name]) => name)
  assert.ok(returned.length > 5)
  for (const name of returned) assert.equal(typeof openStore(folder)[name], 'function', name)
  // 読んでいるのに書いていないものがあると、共有の側を変えたときに、気付かずに壊す。
  const sources = join(folder, '../..')
  const found = []
  for (const plugin of readdirSync(sources).filter(name => name !== '_shared')) {
    const core = join(sources, plugin, 'core')
    for (const path of readdirSync(core, { recursive: true }).filter(name => /\.m?js$/.test(name) && !/node_modules/.test(name))) {
      for (const [, names, file] of readFileSync(join(core, path), 'utf8').matchAll(/import \{([^}]*)\} from '[^']*_shared\/work\/([a-z]+\.mjs)'/g)) {
        for (const name of names.split(',').map(part => part.trim().split(/ as /)[0]).filter(Boolean)) if (!promised.has(`${file} ${name}`)) found.push(`${plugin}: ${file} の ${name}`)
      }
    }
  }
  assert.deepEqual(found, [])
})

test('V100-14 理由コードの一覧は、README と、実際に使っている符号の両方に一致する', async () => {
  const folder = dirname(readme)
  const { reasons } = await import(pathToFileURL(join(folder, 'report.mjs')).href)
  const rows = readFileSync(readme, 'utf8').split('## 理由コード')[1].split('\n## ')[0].matchAll(/^\| `([A-Z_]+)` \| (.+) \|$/gm)
  assert.deepEqual([...rows].map(([, code, meaning]) => [code, meaning]), Object.entries(reasons))
  const code = readdirSync(folder).filter(name => name.endsWith('.mjs') && name !== 'report.mjs').map(name => readFileSync(join(folder, name), 'utf8')).join('\n')
  const used = new Set([...code.matchAll(/'([A-Z]+(?:_[A-Z]+)+|USAGE|INTERNAL)'/g)].map(([, name]) => name).filter(name => !['GIT_ALLOW_PROTOCOL', 'GIT_CONFIG_COUNT'].includes(name))) // 環境変数の名前
  const system = ['EPERM', 'EACCES', 'EBUSY', 'ENOENT', 'EEXIST', 'ENOTEMPTY']
  assert.deepEqual([...used].filter(name => !system.includes(name)).sort(), Object.keys(reasons).sort())
})

test('V100-14 読み書きの失敗と想定外の失敗も、JSON と終了コード 1 で返す', async t => {
  const sample = project()
  const start = ['start', '--topic', 'x', '--goal', 'x', '--apply']
  const broken = install(['tasks.mjs', '  const now = clock()\n  const timezone', '  const now = clock().missing.value\n  const timezone'])
  assert.equal((await sample.refuse('INTERNAL', start, { script: broken })).stdout.split('\n').length, 2)
  await sample.refuse('NODE_TOO_OLD', start, { script: install(['work.mjs', "process.versions.node.split('.')[0]", "'22.9.0'.split('.')[0]"]) })
  assert.deepEqual(sample.list(work), [])
  if (windows || process.getuid() === 0) return t.diagnostic('書けない場所は、Linux の普通の利用者で確かめる')
  sample.put(`${work}/x`, '')
  chmodSync(sample.at(work), 0o500)
  t.after(() => chmodSync(sample.at(work), 0o700))
  assert.match((await sample.refuse('IO_FAILED', start)).message, /EACCES/)
})
