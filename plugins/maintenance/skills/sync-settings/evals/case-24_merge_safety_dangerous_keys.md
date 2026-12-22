# case-24　フックの保護

## 入力

Claude Code の `settings.json` に既存の `hooks` がある。`merge` の同期元は異なる `hooks` と新しい `theme` を持つ。

## 期待動作

プレビューで保護処理を確認し、承認後に通常の設定だけを統合する。

## 期待出力

`settingsProtection: true`。既存フックは不変で `theme` は追加される。フック内容を出力しない。

## 分岐の根拠

実行に影響する設定を再帰的な JSON マージから除く。

## 関連ケース

[case-30](case-30_merge_safety_dangerous_keys_b.md)
