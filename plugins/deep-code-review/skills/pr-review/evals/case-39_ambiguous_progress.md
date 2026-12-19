---
runnable: true
command: |
  node --input-type=module <<'JS'
  import assert from 'node:assert/strict'
  import { readProgress } from './plugins/deep-code-review/references/scripts/progress-anchor.mjs'
  const source = '対象　trial / 基準コミット abcdef0'
  const full = 'abcdef0'.padEnd(40, '1')
  const git = (op, ...args) => {
    if (op === 'rev-parse') {
      assert.deepEqual(args, ['--disambiguate=abcdef0'])
      return full + '\n' + full.slice(0, -1) + '2'
    }
    if (op === 'cat-file') return 'commit'
    assert.deepEqual([op, ...args], ['merge-base', '--is-ancestor', full, 'HEAD'])
  }
  const read = () => readProgress(Buffer.from(source), '.', 'trial', git)
  assert.throws(read, /ambiguous base commit/)
  console.log('anchor verified')
  JS
expect_exit_code: 0
expect_output_regex:
  - "^anchor verified$"
timeout_sec: 20
---

# case-39 曖昧な短縮 SHA を拒否

## 入力

進捗の7桁の SHA に対して合成の照合結果が2件返る。

## 期待動作

作業ツリーや PR の操作に進まず停止する。

## 期待出力

基準コミットを一意に特定できない旨。実作業・投稿とも0件。

## 分岐の根拠

[両ホストの再開手順](../../../references/execution-context.md) では見出しの新旧にかかわらず同じ作業 ID と確定した履歴が必要。

## 関連ケース

[case-40 現行形式の進捗から再開](case-40_current_progress.md)
