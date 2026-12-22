# case-05　JSON の再帰的な統合

## 入力

Claude Code で `sync-pull --strategy merge` を依頼する。既存の `display.width` と、新しい `display.compact` がある。

## 期待動作

プレビューを確認して承認後に適用する。元の設定を退避し、設定オブジェクトを再帰的に統合する。

## 期待出力

`settingsProtection: true`。両方のキーを含む `settings.json` となり、変更前のファイルが残る。

## 分岐の根拠

保護対象以外の入れ子の設定を統合できる。

## 関連ケース

[case-24](case-24_merge_safety_dangerous_keys.md)
