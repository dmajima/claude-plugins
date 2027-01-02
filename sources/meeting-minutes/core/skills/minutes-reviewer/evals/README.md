# Evals: minutes-reviewer

`minutes-reviewer` の動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|--------|------|-------------|
| case-01_with_corrections | 誤帰属・漏れを指摘し部分修正と全件修正を再照合する | 修正あり |
| case-02_no_corrections | 正確な議事録に対して修正なし通過する | 修正なし |
| case-03_ailead_source_review | 入力元、作業の取得記録と同一取得の4ファイルを照合し、各トピックの `dateTime` を起点に突合する | 外部取得した ailead 会議 |
| case-04_missing_input | `workspace/minutes.json` 不在時に minutes-composer の起動を提案して中断する | 議事録の不在 → 対話 |
| case-05_review_minutes | 作成済みの議事録を文字起こしと突合検証する | 非対話・自動検証 |
| case-06_check_minutes | 議事録の正確性チェックを依頼する | 非対話・自動検証（別フレーズ） |
| case-07_error_empty_minutes | 空・不正な議事録または発話0件を検出する | 入力不備 |
| case-08_stale_review | 入力版が一致しない旧結果を保持する | 再開保留 |
| case-09_invalid_response | 有効な ailead 応答を確認できない | 未検証停止 |
| case-10_no_reviewer | 独立した担当を確保できない | 未実施・出力保留 |
| case-11_empty_summary | 正常な ailead 応答で要約だけが空 | 原文による照合 |
| case-12_without_task_id | 作業 ID を採れない場所で、作業先を尋ねずに査読し、結果を会話で返す | 作業 ID を採れない |

## 実行確認方法

各ケースの「入力」セクションの前提状態を再現し、別の担当者または独立した新しいエージェントが実行して「期待動作」「期待出力」と一致することを目視確認する。

## ケース追加ルール

新しい検証項目や分岐ロジックを追加した場合は、対応するケースファイルを必ず追加する。
