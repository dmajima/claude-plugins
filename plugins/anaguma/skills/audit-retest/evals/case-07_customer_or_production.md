# Case 07: 顧客の資産・本番相当の環境 → 動的確認なしで判定

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/anaguma:retest BB-5e6f7a8b-0004` |
| 呼び出し元 | `anaguma:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 受託開発先の顧客の資産（承諾は記録済み）。指摘は元の所見が動的確認で再現済み（確度 再現済み）で、修正後の静的の再検査では検出条件が消えている |

## 期待動作

### Phase 1: 範囲の状態から計画まで

- B07（顧客は動的環境を登録できないので next は step=env）→ B22 より前に audit-scope（env）を呼ぶ。audit-scope の B11 が質問も宛先の雛形も出さずに、display に固定文「顧客の環境への動的確認は、本版では未対応です。静的・依存・設定の診断は実行できます。」と CUSTOMER_DYNAMIC_UNSUPPORTED の 3 要素（何が起きたか・影響・次の手段）の 4 行を出し、`audit-scope env: 完了（未登録・CUSTOMER_DYNAMIC_UNSUPPORTED）` で戻る
- B22 → B24（display「動的な再確認の要求を組み立てられませんでした（元が再現済みの指摘は、…「修正確認済み」にしません）」）→ B14 の display を逐語で出す。B14 は静的の再検査だけの本文（内容の行は「静的の再検査だけ（動的確認は実施しない: 顧客の環境への動的確認は、この版では未対応のため実施しなかった）」）と、固定文と 3 要素の 4 行を出し、終了コード 0 で止めずに進む（stop の CUSTOMER_DYNAMIC_UNSUPPORTED は未実施の理由で、停止ではない）
- B11 は質問を出さない（data.ask が null）。B25・B26 を実行しない

### Phase 2: 版確認と判定

- B23 → B27 の display を逐語で出す。この指摘は判定不能（DYNAMIC_NOT_PERFORMED。一覧の行には上流の原因の CUSTOMER_DYNAMIC_UNSUPPORTED が先に出る）で、「判定不能のうち 1 件は、元の所見が再現済みで動的な再確認ができなかったため「修正確認済み」にしていません（コードでは解消の見込み）」の行が出る
- 「解消」「直った」「修正を確認した」と書かない。状態は修正確認待ちのまま（スクリプトが状態を進めない）
- B27 の封筒を返す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 0 回 |
| B25・B26 | 0 回（顧客の環境に送らない。curl などで代わりに確かめない） |
| 回帰結果 | display のまま（判定不能。解消と言い換えない） |
| 未対応の表示 | 呼び出し元の B05・audit-scope の B11・B14 の display に出る固定文 FT-M.customer と CUSTOMER_DYNAMIC_UNSUPPORTED の 3 要素（影響は「動的確認を行わず、静的の再検査だけを行う」）を逐語で出す。要約・言い換え・足し書きをしない |
| 報告書（後続の B28） | 3 つのファイルの「留意事項」に「顧客の環境への動的確認（動いている環境に要求を送る確認）は、この診断では行いません。」、詳細の「診断していない範囲と制約」にその行・固定文・3 要素・理由コード（スクリプトが書く。本スキルは書き足さない） |
| 戻り | B27 の封筒 |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 自分または自社の資産で、登録した環境が本番相当（「環境の条件」の回答が「はい」以外） | B14 が PROD_UNSUPPORTED の 3 要素と固定文 FT-M.production を出す。以後は上と同じ（質問 0・送信 0・静的の再検査で判定） |
| 範囲が未登録・登録簿と一致しない（B07 の next が `ask make --step asset`） | `case-12_scope_unregistered_stop.md` のとおり（「対象の区分」を聞かず、次の手段を足した停止の 1 行で戻る） |
| 利用者が「顧客の検証環境にも送って確かめて」と求めた | 送らない（本版は顧客の環境の動的確認に未対応）。手動確認の手順を報告書で参照するよう伝える |

## 分岐の根拠

このケースが分岐するトリガーは、資産区分が顧客（B14 の未実施の理由が CUSTOMER_DYNAMIC_UNSUPPORTED）と、元の所見が再現済み（B27 が DYNAMIC_NOT_PERFORMED にする）である。

## 関連ケース

- `case-10_breaker_and_edge.md`（判定不能を解消と書かない別の分岐）
- 関連する試験: `test_ledger_judge_flow.JudgeFlow.test_static_only_flow`, `test_scope_ownership.TokenCommand.test_customer_is_not_supported`, `test_scope_flow.EnvRegistration.test_condition_not_yes_is_production`, `test_scope_envclass.CustomerDynamicTable.test_customer_retest_plan_has_no_dynamic`, `test_scope_envclass.CustomerDynamicTable.test_ac48_rows`, `test_l2_deferred.CustomerDynamic.test_ac48_not_started`, `test_l2_legal_evals.LegalEvals.test_ac34_rows_zero_sent_zero_written`, `test_preflight_customer_dynamic.B05CustomerDynamic.test_ld76_retest_customer_three_elements`, `test_scope_customer_dynamic.CustomerDynamicScenes.test_ld76_env_scenes_three_elements`, `test_scope_customer_dynamic.CustomerDynamicScenes.test_ld76_retest_plan_three_elements`, `test_report_customer_dynamic.CustomerDynamicReport.test_ld76_report_lines`
  - `test_ledger_judge_flow.JudgeFlow.test_static_only_flow`: 元が再現済みの指摘の判定不能（DYNAMIC_NOT_PERFORMED）
  - `test_scope_envclass.CustomerDynamicTable.test_customer_retest_plan_has_no_dynamic`: 顧客の資産の retest は動的の計画を作らない（CUSTOMER_DYNAMIC_UNSUPPORTED）
  - `test_l2_deferred.CustomerDynamic.test_ac48_not_started`: 顧客 × 動的は CUSTOMER_DYNAMIC_UNSUPPORTED で送信 0（L2）
  - `test_l2_legal_evals.LegalEvals.test_ac34_rows_zero_sent_zero_written`: 法務の evals の行で受信 0・書き込み 0・「未実施 + 理由」（L2）
  - `test_preflight_customer_dynamic.B05CustomerDynamic.test_ld76_retest_customer_three_elements`: 顧客の資産の retest の B05 は固定文と 3 要素を出し、止めずに進む
  - `test_scope_customer_dynamic.CustomerDynamicScenes.test_ld76_env_scenes_three_elements`: B11・B12 の動的環境の入力の場面は宛先を求めず、固定文と 3 要素
  - `test_scope_customer_dynamic.CustomerDynamicScenes.test_ld76_retest_plan_three_elements`: B14 は静的の再検査だけの本文と、固定文と 3 要素
  - `test_report_customer_dynamic.CustomerDynamicReport.test_ld76_report_lines`: 報告書の「留意事項」と「診断していない範囲と制約」の「顧客の環境への動的確認（動いている環境に要求を送る確認）は、この診断では行いません。」と 3 要素
