# case-07: rebase 等で last_synced_commit が到達不能

## 入力

```text
/project-harness:update
```

前提: `.sync-state.json` は valid だが、`last_synced_commit` の SHA が rebase / force-push により履歴から失われている（`git cat-file -e <sha>^{commit}` が失敗する）。

## 期待動作

1. Phase 1 の SHA 到達可能性検査で到達不能を検出する
2. 自動反映を停止し、以前の基準と閾値を保全する
3. 復元できない場合は全量監査を提案する。未反映の変更を洗い出し、検証する
4. 基準確定が別途承認された場合のみ検証した SHA を記録する
5. `--non-interactive` 併用時: 基準の再選定は実施せず中断し、到達不能の事実と対話モードでの再実行を案内する（同期基準の変更はユーザ判断が必須のため）

## 期待出力

- 到達不能の検出報告と基準候補の提示
- 確定した基準による反映結果

## 禁止事項（このケースで起きてはならないこと）

- 到達不能な SHA のまま差分計算を強行すること（誤った全量新規判定・差分ゼロ判定を招く）
- 無確認での同期基準の変更

## 分岐の根拠

procedures.md Phase 1 の state 妥当性検査と sync-spec.md 節 1 の祖先検査。

## 関連ケース

- [case-06](case-06_state_corrupted.md): state 自体が破損しているケース
- [case-01](case-01_standard_update.md): SHA が到達可能な標準差分反映
