// project-harness の、開始時の通知（フックの sync-notice）。配布物の登録の行を、ホストと同じシェルから起こす。
// 期待の根拠: 移行前の基準（tests/baseline/project-harness/）、sync-spec.md の 3 節、利用者の決定（今の動作のまま引き継ぐ）。
import assert from 'node:assert/strict'
import { cpSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { events, repositories } from '../../../baseline/project-harness/scenarios.mjs'
import { distributionOf, fire, hosts, registrations, sample } from '../../support/fire.mjs'
import { repository, temporary, windows } from '../../support/repo.mjs'

const name = 'project-harness'
const start = (cwd, source = 'startup') => ({ session_id: 'sample', cwd, hook_event_name: 'SessionStart', source })
const quiet = (code, results) => assert.deepEqual(results.map(({ status, stdout, stderr }) => [status, stdout, stderr]), [[0, '', `[sync-notice] not checked: ${code}\n`]])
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
    assert.match(now[0].command, /launch\.sh" context "[^"]+\/run\.mjs" sync-notice$/)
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
      quiet(code, await fire(name, host, start(root), { root: broken }))
    }
  }
})
