// session-usage に同梱の集計スクリプト。期待値は、集計の手順と表の説明（usage-report の procedures.md、references/local-usage.md）から決める。
import assert from 'node:assert/strict'
import { linkSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { linkDirectory } from '../support/links.mjs'
import { packaged, project } from '../support/packaged.mjs'
import { launch, snapshot, temporary, windows } from '../support/repo.mjs'

const scripts = join(packaged('session-usage'), 'scripts')
const header = 'input_uncached,cache_write,cache_read,output'
const secret = 'fixture-only-sensitive-text'

describe('session-usage 匿名の数値表', { concurrency: 4 }, () => {
  const tool = join(scripts, 'local-usage.mjs')
  const sheet = '匿名 使用量.csv'
  async function table(t) {
    const { root, task, folder } = project(t)
    const inputs = join(folder, 'inputs')
    mkdirSync(inputs)
    const save = (text, name = sheet) => writeFileSync(join(inputs, name), text)
    const run = (name = sheet, id = task, ...more) => launch(process.execPath, [tool, '--root', root, '--task', id, '--input', name, ...more], { cwd: dirname(root) })
    const refused = async (...args) => {
      const { code, stdout, stderr } = await run(...args)
      assert.deepEqual([code, stdout], [1, ''], JSON.stringify(args))
      assert.match(stderr, /Cannot summarize/)
      assert.ok(!stderr.includes(secret), '入力の内容を出した')
    }
    return { root, folder, inputs, save, run, refused }
  }

  test('キャッシュと通常の入力を分けたまま合計し、何も書かない', async t => {
    const { root, save, run } = await table(t)
    save(`${header}\r\n60,0,40,20\r\n15,5,30,10\r\n`)
    const before = snapshot(root)
    const { code, stdout } = await run()
    assert.equal(code, 0)
    assert.deepEqual(JSON.parse(stdout), { records: 2, input_uncached: 75, cache_write: 5, cache_read: 70, output: 30, total: 180 })
    assert.deepEqual(snapshot(root), before)
    save(`${header}\n0,0,0,0`)
    assert.equal(JSON.parse((await run()).stdout).total, 0)
  })

  test('決めた場所の、決めた名前の表だけを読む', async t => {
    const { inputs, save, refused, folder } = await table(t)
    await refused()
    save(`${header}\n1,2,3,4`)
    save(secret, 'unrelated.csv')
    for (const name of ['../progress.md', 'C:/raw.csv', 'logs.jsonl', 'sub\\table.csv', 'nul.csv', `${secret}.csv`, 'unrelated.csv']) await refused(name)
    await refused(sheet, '../outside')
    await refused(sheet, undefined, '--copy')
    await refused(sheet, undefined, '--input', sheet)
    linkSync(join(inputs, sheet), join(inputs, 'alias.csv'))
    await refused('alias.csv')
    linkDirectory(dirname(folder), '20261213_02_link', folder)
    save(`${header}\n1,2,3,4`, 'plain.csv')
    await refused('plain.csv', '20261213_02_link')
  })

  test('見出し・数・大きさが決まりに合わない表を断り、内容を出さない', async t => {
    const { save, refused } = await table(t)
    for (const text of ['', header, `${header},time\n1,2,3,4,0`, 'usage,tokens\n1,2', JSON.stringify({ message: secret }), Buffer.from([0xfe, 0xff]), 'x'.repeat(1024 ** 2 + 1)]) { save(text); await refused() }
    for (const row of [`${secret},0,0,0`, '1,2,3', '1,2,3,4,5', '-1,0,0,1', '1e2,0,0,0', '1.0,2,3,4', ' 1,2,3,4', '1,0,,1', '9007199254740991,0,1,0', '9007199254740991,0,0,0\n0,1,0,0']) { save(`${header}\n${row}`); await refused() }
  })
})

describe('session-usage セッションの記録', { concurrency: 4 }, () => {
  const tool = join(scripts, 'usage-report.mjs')
  const id = 'abcd1234-1111-2222-3333-444444444444'
  // 記録を置いた使い捨てのホーム。子プロセスには、読む場所だけを許し、ほかの命令の起動を許さない。
  function home(t) {
    const place = temporary(t, 'v100-usage-')
    const files = { codex: join(place, 'sessions/2026/12/14', `rollout-test-${id}.jsonl`), claude: join(place, 'projects/sample', `${id}.jsonl`) }
    const save = (host, ...rows) => { mkdirSync(dirname(files[host]), { recursive: true }); writeFileSync(files[host], rows.map(row => JSON.stringify({ timestamp: '2026-12-14T10:00:00Z', ...row })).join('\n')) }
    const env = { HOME: place, USERPROFILE: place, CODEX_HOME: place, CLAUDE_CONFIG_DIR: place, CLAUDE_CODE_SESSION_ID: undefined, CODEX_THREAD_ID: undefined }
    const node = (args, extra) => launch(process.execPath, ['--permission', `--allow-fs-read=${place}`, `--allow-fs-read=${tool}`, ...args], { cwd: place, env: { ...env, ...extra } })
    const run = (host, more = ['--json'], extra) => node([tool, '--host', host, '--session-id', id, ...more], extra)
    const reads = async (...args) => { const result = await run(...args); assert.equal(result.code, 0, result.stderr); assert.doesNotMatch(result.stdout, /PRIVATE/); return result.stdout.trim().replaceAll('\r', '') }
    const refused = async (...args) => { const result = await run(...args); assert.deepEqual([result.code, result.stdout], [1, '']); assert.match(result.stderr, /Cannot report/); assert.doesNotMatch(result.stderr, /PRIVATE|図書室/) }
    return { place, save, node, reads, refused }
  }
  const said = { type: 'assistant', sessionId: id, message: { content: 'PRIVATE', usage: { input_tokens: 20, cache_creation_input_tokens: 3, cache_read_input_tokens: 7, output_tokens: 11 } } }
  const counted = (input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens = 0) => ({ type: 'event_msg', payload: { type: 'token_count', info: { total_token_usage: { input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens } } } })

  test('Claude Code の記録を合計する。題名は頼まれたときだけ出し、会話の内容は出さない', async t => {
    const { save, reads, refused } = home(t)
    save('claude', { type: 'custom-title', customTitle: '図書室' }, { type: 'ai-title', aiTitle: 'PRIVATE-AUTO' }, said)
    const usage = JSON.parse(await reads('claude'))
    assert.deepEqual([usage.input_uncached, usage.cache_write, usage.cache_read, usage.output, usage.total, usage.requests], [20, 3, 7, 11, 41, 1])
    assert.ok(!('title' in usage))
    const report = (await reads('claude', [])).split('\n')
    assert.equal(report[1], id)
    assert.ok(!report.includes('図書室'))
    assert.deepEqual((await reads('claude', ['--show-title'])).split('\n'), [report[0], '図書室', ...report.slice(1)])
    assert.equal(await reads('claude', ['--csv', '--show-title']), `${header}\n20,3,7,11`)
    await refused('claude', ['--host', 'claude'])
    await refused('claude', ['--session-id', id])
    await refused('claude', ['--json', '--csv'])
  })

  test('Codex の累計は、増えた分だけを数える。減ったら止まる', async t => {
    const { save, reads, refused } = home(t)
    save('codex', counted(100, 40, 20, 5), counted(100, 40, 20, 5))
    const usage = JSON.parse(await reads('codex'))
    assert.deepEqual([usage.input_uncached, usage.cache_write, usage.cache_read, usage.output, usage.total, usage.requests], [60, 0, 40, 20, 120, 1])
    save('codex', counted(12, 2, 4))
    assert.equal(await reads('codex', ['--csv']), `${header}\n10,0,2,4`)
    save('codex', counted(12, 2, 5), counted(12, 2, 7))
    assert.equal(JSON.parse(await reads('codex')).output, 7)
    save('codex', counted(10, 0, 2), counted(9, 0, 3))
    await refused('codex')
  })

  test('今のセッションの ID は、記録のホストの環境変数からだけ取る。決まらなければ止まる', async t => {
    const { save, node } = home(t)
    save('claude', said)
    save('codex', counted(12, 2, 4))
    const ask = (host, extra) => node([tool, '--host', host, '--json'], extra)
    for (const host of ['claude', 'codex']) assert.equal((await ask(host)).code, 1, host)
    assert.equal((await ask('claude', { CODEX_THREAD_ID: id })).code, 1)
    assert.equal((await ask('claude', { CLAUDE_CODE_SESSION_ID: id })).code, 0)
    assert.equal((await ask('codex', { CODEX_THREAD_ID: id })).code, 0)
    assert.equal((await node([tool, '--host', 'copilot', '--session-id', id])).code, 1)
  })

  test('コピーは頼まれたときだけ、整えた結果を 1 回渡す', async t => {
    const { place, save, node } = home(t)
    save('claude', { type: 'custom-title', customTitle: '図書室' }, said)
    // クリップボードへ渡す所を差し替える。命令の起動は許していないので、差し替えが効かなければ失敗する。
    writeFileSync(join(place, 'mock.mjs'), `import child from 'node:child_process'
import { syncBuiltinESMExports } from 'node:module'
import assert from 'node:assert/strict'
let writes = 0
child.spawnSync = (command, args, options) => {
  const text = options.input.toString(${windows ? "'utf16le'" : "'utf8'"})
  assert.ok(text.includes('${id}'))
  assert.match(text, /Total  41/)
  assert.doesNotMatch(text, /PRIVATE|図書室/)
  writes++
  return { status: 0 }
}
syncBuiltinESMExports()
process.argv = ['node', 'fixture', '--host', 'claude', '--session-id', '${id}', '--copy']
await import(${JSON.stringify(pathToFileURL(tool).href)})
assert.equal(writes, 1)
`)
    const { code, stdout, stderr } = await node([join(place, 'mock.mjs')])
    assert.equal(code, 0, stderr)
    assert.equal(stdout.trim(), 'Copied')
  })
})
