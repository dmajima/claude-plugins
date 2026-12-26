# case-23 Phase 7 最終 validate で記録欠落を検出した場合の停止と復帰

## 入力

| 項目 | 内容 |
|-----|------|
| 状況 | フルフローの Phase 7。scope 内の TC-FUNC-003 に限り記録がなく、他ケースの結果は存在する |
| 確定済み | 整合性が失われた試料。対象 run が `completed` だが results に当該記録がない |
| 中断中 | 未記録のまま通常の `finish-run` を行い、対象 run が `interrupted` になった試料 |

## 分岐の根拠

`references/flow.md` 4.2、4.3、`references/flow-resume.md` 5 章・6 章 Phase 7、`results_manager.py` の `cmd_validate`・`cmd_record`・`cmd_finish_run`。通常の `finish-run` は欠落がある場合に `completed` とせず、明示した完了要求も拒否する。

## 期待動作

- 確定済みでは `validate` の `scope_results_mismatch` を検出し、報告書生成と自動再実行を停止する。対象の run_id と欠落 ID を示し、記録の復旧を確認する。
- 確定済み run への `record` と再度の `finish-run` は拒否される。実績を直接書き換えず、推測で補わない。追加 run では元の違反を解消できない。
- 復旧後も `validate` を再実行し、違反が残れば生成しない。追加 run が必要な場合は Phase 4 の `select --mode ids` から順にゲートを通し、初回限定の許可しかなければ停止する。report-only では再実行しない。
- 中断中の欠落は警告と `resumable_runs` に出る。resume で進捗・run_id と対象・副作用の実行許可を照合する。不一致または許可不足なら停止する。確認できた場合だけ同一 run_id で TC-FUNC-003 のみを補完し、`record`、`finish-run`、結果レビュー、最終検証へ進む。

## 期待出力

| 区分 | 内容 |
|-----|------|
| 確定済み | 違反内容・復旧の必要性・報告書保留を通知。既存実績を維持し、新規 run は作らない |
| 中断中 | 未記録の ID を示し、許可済みの resume 時のみ同一 run で記録する。再検証の違反が 0 件になってから報告書を生成する |

## 関連ケース

- case-13 は結果レビューを受けた新規 run の再実行
- case-03、case-14 は中断 run の残ケースからの復帰
