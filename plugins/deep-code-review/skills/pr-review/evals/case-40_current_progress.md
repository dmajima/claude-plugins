---
runnable: true
command: |
  node --input-type=module <<'JS'
  import assert from 'node:assert/strict'
  import { readProgress } from './plugins/deep-code-review/references/scripts/progress-anchor.mjs'
  const source = '- 対象ブランチ／基準コミット　trial / abcdef0'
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

# case-40 現行形式の進捗から再開

## 入力

`- 対象ブランチ／基準コミット　trial / abcdef0` の1行と一意な祖先コミットの照合結果を用意する。

## 期待動作

旧形式と同じ範囲でブランチ・コミット・リンクを確認する。

## 期待出力

元の進捗と同じ対象を返す。新規の進捗・作業ツリーを作らない。

## 分岐の根拠

[両ホストの再開手順](../../../references/execution-context.md) では見出しの新旧にかかわらず同じ作業 ID と確定した履歴が必要。

## 関連ケース

[case-38 旧形式の進捗から再開](case-38_legacy_progress.md)
