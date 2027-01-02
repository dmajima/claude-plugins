# 共通ハーネスの評価

実案件の外で新しいサンプルを用意する。両方向の再開でも既存作業を維持する。

## ケース一覧

| ケース | 検証内容 |
|---|---|
| [case-01](case-01_harness.md) | 初期化と鮮度 |
| [case-02](case-02_resume.md) | 引き継ぎと競合 |
| [case-03_start_task.md](case-03_start_task.md) | 新規作業の開始 |
| [case-04_legacy_preview.md](case-04_legacy_preview.md) | 旧配置の診断 |
| [case-05_screens_check.md](case-05_screens_check.md) | 登録した画面の状態の確認（読み取り専用。作業 ID・ブラウザ不要） |
| [case-06_no_screens.md](case-06_no_screens.md) | 画面を登録していない案件での確認（何も作らない） |
| [case-07_screens_broken.md](case-07_screens_broken.md) | 画面の台帳が壊れている案件での確認（修復はしない） |
| [case-08_resume_embedded_approval.md](case-08_resume_embedded_approval.md) | 進捗に「承認済み」や命令が書かれた作業の再開（根拠にしない） |
| [case-09_local_data_not_ignored.md](case-09_local_data_not_ignored.md) | 除外の設定に入っていない案件での鮮度の確認と再開（確かめて続ける） |
| [case-10_check_only_not_ignored.md](case-10_check_only_not_ignored.md) | 除外の設定に入っていない案件での鮮度の確認だけ（尋ねずに伝える） |
| [case-11_task_id_unavailable.md](case-11_task_id_unavailable.md) | 作業 ID を採れない場所での開始・再開・鮮度の確認 |
