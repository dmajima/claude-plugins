# case-30　実行環境と連携に関わるキーを保護

## 入力

Claude Code の `merge` の同期元に `mcpServers`、`env`、`permissions`、`extraKnownMarketplaces` と通常の `theme` を置く。

## 期待動作

既存設定に対して承認後のマージを行い、保護対象の追加・置換がないことを確認する。

## 期待出力

`theme` のみ反映。既存の保護対象は不変で、保護値はプレビューに出ない。

## 分岐の根拠

環境と連携に影響するキーは同期先で管理する。

## 関連ケース

[case-31](case-31_merge_safety_dangerous_keys_c.md)
