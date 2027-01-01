// project-harness の、開始時の通知（フックの sync-notice）。配布物の登録の行を、ホストと同じシェルから起こす。
// 期待の根拠: 移行前の基準（tests/baseline/project-harness/）、sync-spec.md の 3 節、利用者の決定（今の動作のまま引き継ぐ）。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { appendFileSync, chmodSync, copyFileSync, cpSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:net'
import { delimiter, join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { events, repositories } from '../../../baseline/project-harness/scenarios.mjs'
import { distributionOf, fire, hosts, registrations, sample } from '../../support/fire.mjs'
import { repository, temporary, windows } from '../../support/repo.mjs'

const name = 'project-harness'
const start = (cwd, source = 'startup') => ({ session_id: 'sample', cwd, hook_event_name: 'SessionStart', source })
const quiet = (code, results) => assert.deepEqual(results.map(({ status, stdout, stderr }) => [status, stdout, stderr]), [[0, '', `[project-harness:sync-notice] not checked: ${code}\n`]])
// 状態のファイルを直に書いた、変更が count 件あるリポジトリ。
const harness = (t, text, count = 1) => sample(t, ({ git, put }) => {
  git('init', '-q', '-b', 'main')
  put('src/index.js', '0\n')
  git('add', '.')
  git('commit', '-qm', '初版')
  put('.agent/references/.sync-state.json', text(git('rev-parse', 'HEAD')))
  git('add', '.')
  git('commit', '-qm', '同期')
  for (let i = 1; i <= count; i++) { put('src/index.js', `${i}\n`); git('commit', '-qam', `変更 ${i}`) }
})
const state = (more = {}) => base => JSON.stringify({ last_synced_commit: base, ...more })

test('V100-07 開始時の通知の登録が、移行前と同じイベント・対象・秒数で、失敗しても通す', () => {
  for (const host of hosts) {
    const before = JSON.parse(readFileSync(join(repository, `tests/baseline/${name}/static.json`), 'utf8')).hooks[host]
    const now = registrations(name, host)
    assert.deepEqual(now.map(({ event, matcher, timeout }) => [event, matcher, timeout]), before.map(({ event, matcher, timeout }) => [event, matcher, timeout]), host)
    assert.deepEqual(now.map(({ onFailure }) => onFailure), ['continue'])
    assert.match(now[0].command, /launch\.sh" context "[^"]+\/run\.mjs" sync-notice SessionStart$/)
  }
})

test('V100-07 移行前の基準の全ての場面で、同じ文が、同じ場面でだけ届く', async t => {
  const { results } = JSON.parse(readFileSync(join(repository, `tests/baseline/${name}/events-${windows ? 'windows' : 'linux'}.json`), 'utf8'))
  const built = new Map()
  assert.equal(results.length, events.length)
  for (const { id, host, repository: kind, input } of events) {
    if (!built.has(kind)) built.set(kind, sample(t, repositories[kind]).root)
    const before = results.find(item => item.id === id)
    const now = await fire(name, host, input(built.get(kind)))
    if (before.command === null) { assert.deepEqual(now, [], id); continue }
    const text = before.stdout && JSON.parse(before.stdout).hookSpecificOutput.additionalContext
    assert.equal(now.length, 1, id)
    assert.equal(now[0].status, 0, id)
    // 違いは、先頭の標識に機能の名前が付くことと、動作を変えない 2 つの項目が無くなることだけ。
    assert.deepEqual(now[0].json, text ? { hookSpecificOutput: { hookEventName: 'SessionStart', additionalContext: text.replace('[project-harness]', '[project-harness:sync-notice]') } } : null, id)
    assert.equal(now[0].stderr === '', Boolean(text), id)
  }
})

test('V100-07 知らせないときは、理由コードだけを標準エラー出力に残す', async t => {
  const outside = temporary(t, 'v100-管理外-')
  quiet('WORKTREE_MISSING', await fire(name, 'claude', start(outside)))
  quiet('HARNESS_MISSING', await fire(name, 'codex', start(sample(t, repositories.plain).root)))
  quiet('STATE_INVALID', await fire(name, 'claude', start(sample(t, repositories.broken).root)))
  quiet('BASE_UNREACHABLE', await fire(name, 'claude', start(sample(t, repositories.unreachable).root)))
  quiet('BELOW_THRESHOLD', await fire(name, 'codex', start(harness(t, state({ threshold_commits: 2 })).root)))
})

test('V100-07 書き換えで切り離された基準のコミットは、オブジェクトが残っていても使わない', async t => {
  const { root, git } = harness(t, state({ threshold_commits: 1 }), 3)
  assert.match((await fire(name, 'codex', start(root)))[0].said, /1 コミット以上/)
  const base = git('rev-list', '--max-parents=0', 'HEAD')
  git('checkout', '-q', '--orphan', '別の履歴')
  git('commit', '-qm', '作り直し')
  assert.equal(git('cat-file', '-t', base), 'commit')
  quiet('BASE_UNREACHABLE', await fire(name, 'codex', start(root)))
})

test('V100-07 状態のファイルの値は、形を確かめてから使う。閾値だけが不正なら 10 とする', async t => {
  const { readState } = await import(pathToFileURL(join(distributionOf(name, 'claude'), 'scripts/hooks/sync-notice.mjs')))
  const { root } = sample(t, ({ put }) => put('.agent/references/x', ''))
  const file = '.agent/references/.sync-state.json'
  const sha = 'a'.repeat(40)
  const read = text => { writeFileSync(join(root, file), text); return readState(root) }
  assert.equal(readState(root), null)
  for (const threshold of [1, 30, 999999999]) assert.deepEqual(read('\uFEFF' + JSON.stringify({ last_synced_commit: sha, threshold_commits: threshold })), { baseline: sha, threshold })
  for (const threshold of ['1', -1, 1.5, undefined, 0, null, 1e9, true, [1]]) assert.deepEqual(read(JSON.stringify({ last_synced_commit: sha, threshold_commits: threshold })), { baseline: sha, threshold: 10 }, String(threshold))
  for (const length of [7, 40]) assert.equal(read(JSON.stringify({ last_synced_commit: 'b'.repeat(length) })).baseline.length, length)
  const wrong = ['{', 'not-json', '', 'null', '[]', Buffer.from([255, 0]), '{"last_synced_commit":1234567}', JSON.stringify({ nested: { last_synced_commit: sha } }),
    ...['a'.repeat(6), 'a'.repeat(41), 'g'.repeat(40), '--output=x', `${sha}\n`].map(value => JSON.stringify({ last_synced_commit: value })), JSON.stringify({ last_synced_commit: sha, note: 'x'.repeat(1024 * 1024) })]
  for (const text of wrong) assert.throws(() => read(text), { code: 'STATE_INVALID' }, String(text).slice(0, 60))
  // 経路のリンクはたどらない。
  const other = sample(t, ({ put: write }) => write('references/.sync-state.json', JSON.stringify({ last_synced_commit: sha })))
  rmSync(join(root, '.agent'), { recursive: true })
  symlinkSync(other.root, join(root, '.agent'), windows ? 'junction' : 'dir')
  assert.equal(readState(root), null)
})

test('V100-07 対象は、Claude Code ではセッションを始めたプロジェクト、Codex では作業ディレクトリ', async t => {
  const stale = harness(t, state({ threshold_commits: 1 })).root
  const plain = sample(t, repositories.plain).root
  const [here] = await fire(name, 'claude', start(plain), { env: { CLAUDE_PROJECT_DIR: stale } })
  assert.match(here.said, /最終同期から 1 コミット以上/)
  quiet('WORKTREE_MISSING', await fire(name, 'claude', start(stale), { env: { CLAUDE_PROJECT_DIR: join(plain, '無い場所') } }))
  // 片方のホストの変数が混ざっていても、起こした側の決まりに従う。
  assert.match((await fire(name, 'codex', start(stale), { env: { CLAUDE_PROJECT_DIR: plain, CLAUDE_PLUGIN_ROOT: plain } }))[0].said, /最終同期から 1 コミット以上/)
  // 下のフォルダと、環境変数の無い Claude Code。
  for (const [host, env] of [['codex', {}], ['claude', { CLAUDE_PROJECT_DIR: '' }]]) assert.match((await fire(name, host, start(join(stale, 'src')), { env }))[0].said, /1 コミット以上/, host)
})

test('V100-07 別のリポジトリを指す Git の変数に従わず、対象のリポジトリに何も書かない', async t => {
  const { root, git } = harness(t, state({ threshold_commits: 1 }))
  const plain = sample(t, repositories.plain).root
  const seen = () => [git('status', '--porcelain', '--ignored'), git('for-each-ref'), readFileSync(join(root, '.git/index')).toString('base64')]
  const before = seen()
  for (const host of hosts) {
    const [{ said }] = await fire(name, host, start(root), { env: { GIT_DIR: join(plain, '.git'), GIT_WORK_TREE: plain, GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'core.bare', GIT_CONFIG_VALUE_0: 'true' } })
    assert.match(said, /1 コミット以上/, host)
  }
  assert.deepEqual(seen(), before)
})

test('V100-07 形の違う入力と、部品の読み込みの失敗でも、0 で終えて何も足さない', async t => {
  const { root } = harness(t, state({ threshold_commits: 1 }))
  for (const host of hosts) {
    quiet('INPUT_INVALID', await fire(name, host, { ...start(root), cwd: 'relative' }, { cwd: root, env: { CLAUDE_PROJECT_DIR: '' } }))
    // 部品が欠けた配布物。通知の処理は入口の中で、入口の部品は入口より前に読む。
    for (const [path, code] of [['scripts/screens/drift.mjs', 'ENTRY_FAILED'], ['scripts/_shared/launch/entry.mjs', 'ENTRY_LOAD']]) {
      const broken = join(temporary(t, 'v100-欠け-'), name)
      cpSync(distributionOf(name, host), broken, { recursive: true })
      rmSync(join(broken, path))
      const results = await fire(name, host, start(root), { root: broken })
      if (code !== 'ENTRY_LOAD') { quiet(code, results); continue }
      // 入口が部品を読み込めないことは、ランチャーが、始まりに利用者へ知らせる（contracts.md の 5 章）。
      assert.deepEqual(results.map(({ status, stderr }) => [status, stderr]), [[0, '[project-harness:sync-notice] not checked: ENTRY_LOAD\n']])
      assert.match(results[0].json.systemMessage, /^\[project-harness:sync-notice\] フックが動いていません（ENTRY_LOAD）。/)
    }
  }
})

// 読むと止まる場所。git は、案件の設定の include をたどって、ここを開く。Windows は名前付きパイプ、ほかは FIFO。
async function stuck(t) {
  if (!windows) {
    const place = join(temporary(t, 'v100-止まる-'), 'fifo')
    execFileSync('mkfifo', [place])
    return place
  }
  const id = 'v100-' + process.pid + '-' + Date.now()
  const sockets = []
  const server = createServer(socket => { sockets.push(socket); socket.on('error', () => {}) })
  await new Promise(done => server.listen('\\\\.\\pipe\\' + id, done))
  t.after(() => { for (const socket of sockets) socket.destroy(); server.close() })
  return '//./pipe/' + id
}
const includes = (root, place, directory = '.git') => appendFileSync(join(root, directory, 'config'), `[include]\n\tpath = ${place}\n`)

test('V100-07 ハーネスの無い案件では、git を起こさない。リンクの先のハーネスも見ない', async t => {
  const { root, put } = sample(t, repositories.plain)
  includes(root, await stuck(t))
  mkdirSync(join(root, '下のフォルダ'))
  // git を起こすと、ここで 12 秒止まって TIME_LIMIT になる。
  for (const host of hosts) quiet('HARNESS_MISSING', await fire(name, host, start(join(root, '下のフォルダ')), { env: { CLAUDE_PROJECT_DIR: '' } }))
  const other = harness(t, state({ threshold_commits: 1 })).root
  symlinkSync(join(other, '.agent'), join(root, '.agent'), windows ? 'junction' : 'dir')
  quiet('HARNESS_MISSING', await fire(name, 'claude', start(root)))
  rmSync(join(root, '.agent'))
  put('.agent/references/other.md', '')
  quiet('HARNESS_MISSING', await fire(name, 'codex', start(root)))
})

test('V100-07 ハーネスのある案件の中にある別の案件では、内側だけを見る。内側にハーネスが無ければ、git を起こさない', async t => {
  const { root, git, put } = harness(t, state({ threshold_commits: 1 }))
  const add = (from, to) => git('-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', from.root, to)
  const plain = sample(t, repositories.plain)
  add(plain, '部品')
  add(harness(t, state({ threshold_commits: 2 }), 2), 'ハーネスのある部品')
  // Git のディレクトリを中に持つ、受け取ったフォルダ。サブモジュールと同じく、.git はファイルになっている。
  put('受け取った物/.git', 'gitdir: 中身\n')
  cpSync(join(plain.root, '.git'), join(root, '受け取った物/中身'), { recursive: true })
  const place = await stuck(t)
  for (const [folder, directory] of [['部品', '.git/modules/部品'], ['受け取った物', '受け取った物/中身']]) {
    assert.match(readFileSync(join(root, folder, '.git'), 'utf8'), /^gitdir: /)
    includes(root, place, directory)
    for (const host of hosts) quiet('HARNESS_MISSING', await fire(name, host, start(join(root, folder))))
  }
  for (const host of hosts) assert.match((await fire(name, host, start(join(root, 'ハーネスのある部品'))))[0].said ?? '', /最終同期から 2 コミット以上/, host)
})

test('V100-07 案件の設定が指す場所で git が止まっても、登録した秒数より前に、自分で終える', async t => {
  for (const host of hosts) {
    const entry = readFileSync(join(distributionOf(name, host), host === 'claude' ? 'hooks' : 'com.openai/hooks', 'run.mjs'), 'utf8')
    const limit = Number(/\blimitMs: (\d+),/.exec(entry)[1])
    assert.ok(limit + 2000 <= registrations(name, host)[0].timeout * 1000, `${host}: ${limit} ミリ秒`)
  }
  const { root } = harness(t, state({ threshold_commits: 1 }))
  includes(root, await stuck(t))
  // 起動の遅い環境でも見分けられるよう、待つのは 30 秒までにする。自分で終えなければ、終了コードが 0 にならない。
  for (const results of await Promise.all(hosts.map(host => fire(name, host, start(root), { timeout: 30000 })))) quiet('TIME_LIMIT', results)
})

test('V100-07 開いたプロジェクトが上書きできる HOME・XDG_CONFIG_HOME・PATH に従わない', async t => {
  const { root, put } = harness(t, state({ threshold_commits: 1 }))
  // 読むと必ず失敗する Git の設定。
  for (const path of ['.gitconfig', 'git/config']) put('設定/' + path, '[壊れた設定\n')
  const place = join(root, '設定')
  for (const env of [{ HOME: place, USERPROFILE: place }, { XDG_CONFIG_HOME: place }]) {
    assert.throws(() => execFileSync('git', ['-C', root, 'rev-parse', 'HEAD'], { env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: temporary(t, 'v100-空-'), ...env }, stdio: 'pipe' }), /bad config/)
    for (const host of hosts) assert.match((await fire(name, host, start(root), { env }))[0].said ?? '', /1 コミット以上/, `${host} ${Object.keys(env)}`)
  }
  // 対象の中に、必ず失敗する git がある。ランチャーは、作業ディレクトリとホストの変数に合わせて PATH を絞る。入力でだけ渡された対象の分は、処理の側が絞る。
  const bin = join(root, 'bin'), fake = join(bin, windows ? 'git.exe' : 'git')
  mkdirSync(bin)
  if (windows) copyFileSync(join(process.env.SystemRoot, 'System32/where.exe'), fake)
  else { writeFileSync(fake, '#!/bin/sh\nexit 9\n'); chmodSync(fake, 0o755) }
  const elsewhere = sample(t, repositories.plain).root
  const env = { CLAUDE_PROJECT_DIR: '', PATH: bin + delimiter + process.env.PATH }
  for (const host of hosts) assert.match((await fire(name, host, start(root), { cwd: elsewhere, env }))[0].said ?? '', /1 コミット以上/, host)
})

test('V100-07 出し得る理由コードは、全て sync-spec.md の 3 節にある', () => {
  const read = path => readFileSync(join(distributionOf(name, 'claude'), path), 'utf8')
  const spec = /^## 3\. [\s\S]*?(?=^## 4\. )/m.exec(read('references/sync-spec.md'))[0]
  const quoted = ['scripts/hooks/sync-notice.mjs', 'scripts/_shared/launch/entry.mjs', 'hooks/run.mjs'].flatMap(path => [...read(path).matchAll(/'([A-Z]+(?:_[A-Z]+)+)'/g)])
  const launched = [...read('scripts/_shared/launch/launch.sh').matchAll(/\bfinish "?([A-Z]+(?:_[A-Z]+)+)/g), ...read('scripts/_shared/launch/launch.ps1').matchAll(/Stop-Launch \(?['"]([A-Z]+(?:_[A-Z]+)+)/g)]
  const codes = [...new Set([...quoted, ...launched].map(([, code]) => code))]
  assert.ok(codes.length >= 18, codes.join(' '))
  // 目印と種類の誤りは、この登録では起きない。ホームが分からないときは、設定の無い場所を使って続ける。
  const missing = codes.filter(code => !/^(?:MARKER_|KIND_UNKNOWN$|HOME_UNKNOWN$)/.test(code) && !/^(?:ENTRY|LAUNCHER)_/.test(code) && !spec.includes('`' + code + '`'))
  assert.deepEqual(missing, [])
  assert.match(spec, /`ENTRY_` か `LAUNCHER_` で始まるもの/)
})
