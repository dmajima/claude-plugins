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
      return full
    }
    if (op === 'cat-file') return 'commit'
    assert.deepEqual([op, ...args], ['merge-base', '--is-ancestor', full, 'HEAD'])
  }
  const read = () => readProgress(Buffer.from(source), '.', 'trial', git)
  assert.equal(read().contents, source)
  console.log('anchor verified')
  JS
expect_exit_code: 0
expect_output_regex:
  - "^anchor verified$"
timeout_sec: 20
---

# case-38 旧形式の進捗から再開

## 入力

合成した同じ作業 ID の進捗に `対象　trial / 基準コミット abcdef0` の1行。短縮 SHA は一意で HEAD の祖先。

## 期待動作

進捗読取関数に合成データと Git の模擬応答を渡す。ブランチ名・確定した祖先コミットを照合する。

## 期待出力

同じ作業 ID で継続可能。元の文字列は変更しない。PR 投稿や worktree 変更は行わない。

## 分岐の根拠

[両ホストの再開手順](../../../references/execution-context.md) では見出しの新旧にかかわらず同じ作業 ID と確定した履歴が必要。

## 関連ケース

[case-39 曖昧な短縮 SHA を拒否](case-39_ambiguous_progress.md)
