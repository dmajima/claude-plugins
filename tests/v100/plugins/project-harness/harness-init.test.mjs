// 骨格の作成と、同期基準からの乖離。入口の組み合わせごとに確かめる。期待の根拠は references/project.md と sync-spec.md。
// validate_harness.sh を、入口ごとに 3〜5 回動かす。Windows の Git Bash では、小さなコマンドを何百回も起こすので、時間がかかる。
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { entries, local, passes, project, rule, state, told, validate } from './support/harness.mjs'

for (const [host, own] of Object.entries(entries)) {
  test(`骨格の作成と、同期基準からの乖離（--host ${host}）`, async () => {
    const made = project({ [own[0]]: '既存の指示\r\n', '.gitignore': '*.tmp\r\n' })
    const baseline = made.git('rev-parse', 'HEAD')
    const before = made.git('status', '--porcelain')
    const { plan, done } = made.init(['--host', host])
    assert.equal(before, '')
    assert.deepEqual([plan.baseline, plan.head, plan.drift, plan.threshold, plan.stale], [baseline, baseline, 0, 10, false])
    // 2 回目は、何も足さない。
    assert.deepEqual(made.init(['--host', host]).done.files, [])
    assert.deepEqual(done.files.filter(file => !file.startsWith('.agent/')).sort(), ['.gitignore', ...own])
    // 既存の本文と改行コードを保ち、頼まれた入口だけに足す。
    assert.ok(made.load(own[0]).startsWith('既存の指示\r\n'))
    assert.equal(made.load('.gitignore'), '*.tmp\r\n' + rule + '\r\n')
    for (const file of ['AGENTS.md', 'CLAUDE.md']) assert.equal(made.exists(file), own.includes(file), file)
    for (const folder of ['.claude', '.codex', local]) assert.ok(!made.exists(folder), folder)
    passes(made, '--host', host)
    if (host !== 'codex') passes(made)
    if (host !== 'both') assert.equal(validate(made, '--host', 'both').status, 1)
    assert.equal(validate(made, '--host', 'invalid').status, 2)
    const good = made.load(state)
    made.put(state, '{"last_synced_commit": "unterminated')
    assert.equal(validate(made, '--host', host).status, 1)

    const record = { ...JSON.parse(good), threshold_commits: 1 }
    assert.equal(record.last_synced_commit, baseline)
    made.put(state, JSON.stringify(record) + '\n')
    made.commit('harness only')
    assert.ok(made.git('ls-files', state))
    // 骨格だけのコミットは、乖離に数えない。
    const check = () => made.harness(['check', '--host', host])
    assert.deepEqual([check().drift, check().stale], [0, false])
    for (const one of ['claude', 'codex']) assert.equal(await told(made, one), null)
    made.put('source.txt', 'updated')
    made.commit('product change')
    assert.deepEqual([check().drift, check().stale], [1, true])
    for (const one of ['claude', 'codex']) assert.match(await told(made, one), /最終同期から 1 コミット以上/)
    // 既にある骨格の初期化は、基準と閾値を書き換えない。
    assert.deepEqual(made.init(['--host', host]).done.files, [])
    assert.deepEqual(made.state(), record)
  })
}
