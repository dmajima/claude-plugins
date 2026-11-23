# Case 05: 計画の承認で「実施しない」→ 静的の再検査で判定

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0001` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | case-01 と同じ（staging を登録済み・フック有効）。指摘の元の確度は推定（静的） |
| 回答 | ② 計画の承認で「実施しない」 |

## 期待動作

### Phase 1: 承認まで

- B07 → B22 → B24 → B14（display を逐語で出す）→ B11 → AskUserQuestion（② の 1 問）→ 「実施しない」を `answer-retest.json` に書く → B12

### Phase 2: 承認されなかったとき

- B12 の封筒は終了コード 0・reasons が NOT_APPROVED・display「計画の承認が得られなかったため、動的確認をしません（静的の再検査は続けます）」・next に `retest version --run <R>`
- display を逐語で出し、next のとおり B25・B26 を実行せずに `retest version --run <R>`（B23。display は版の確認の値。例「版の確認: 申告のみ（版は未検証）（環境に版の取り方の登録が無い）」）→ next の `retest judge --run <R>`（B27）
- B27 の display（回帰結果。承認の無い要求は動的確認をしなかったものとして判定される）を逐語で出し、B27 の封筒を返す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 1 回 |
| B25・B26 | 0 回（送信 0） |
| 実行しないもの | B25・B26・B28 |
| next | どの封筒も next のとおりに進む（飛ばさない・入れ替えない） |
| 判定 | スクリプトが静的の再検査で決める（元が静的の指摘で要素がすべて消滅なら解消・確認の範囲は静的のみ。モデルは結果を作らない） |
| 戻り | B27 の封筒 |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 引数なしで ① 再確認の対象に「中止」を選んだ | B12 が NOT_APPROVED（display「再確認の対象が選ばれなかったため、動的確認をしません」）で、next が session end。再確認をしない選択なので、session end を実行せずに `audit-retest: 停止（NOT_APPROVED）` を出して戻る（orchestrator-audit が B30 → B31 で終える） |
| 計画の作成から 600 秒を過ぎてから「実施（…）」を選んだ | B12 が NOT_APPROVED（display の 1 行目「計画の作成から 600 秒を過ぎたため、承認を記録しません。…」・2 行目「この実行は動的確認をせず、静的の再検査を続けます（動的確認は、この実行を終えた後に retest をやり直してください）」）で、next が `retest version`。質問を出し直さず、計画を作り直さず、next のとおり B23 → B27 へ進む（動的確認なし） |
| 計画が質問の後に変わった・範囲が登録簿と一致しない | B12 が NOT_APPROVED で next が session end。session end を実行せずに `audit-retest: 停止（NOT_APPROVED）` で戻る |
| 承認の質問を Esc で退けた | 回答を書かず、B13 を実行せず、`audit-retest: 停止（利用者の中止）` を出して戻る |
| 元の所見が動的確認で再現済み（確度 再現済み）の指摘 | B27 が判定不能（DYNAMIC_NOT_PERFORMED と NOT_APPROVED。静的所見は「解消の見込み」）にする。モデルは「解消」「直った」と書かない |
| 前の retest で「実施しない」を選んだ検証環境（承諾の入力が記録されていない）で、もう一度 retest した | B07 の next が `consent template --run <R>`。B22 より前に audit-scope（args `env`）を呼び、検証環境の承諾の入力要求 → `consent-1.txt` → `consent check` → `audit-scope env: 完了（承諾の入力）` の後に B22 → B24 → B14 → 承認の質問（1 回）へ進む |

## 分岐の根拠

このケースが分岐するトリガーは、B12（step=retest）の reasons が NOT_APPROVED で、next が `retest version`（② の「実施しない」・承認の期限切れ）か session end（① の「中止」）かである。「実施しない」の選択肢の説明「動的確認をしません（静的の再検査は続けます）」のとおり、next に従って判定まで進む。

## 関連ケース

- `case-01_staging_active_finding_id.md`（承認したとき）
- `case-06_non_interactive.md`（質問を出さないとき）
- 関連する試験: `test_ledger_judge_flow.JudgeFlow.test_dynamic_not_approved`, `test_ledger_judge_flow.JudgeFlow.test_static_only_flow`, `test_scope_flow.RetestPlan.test_stale_plan_is_not_approved`, `test_scope_flow.RetestPlan.test_same_time_as_plan_is_not_approved`, `test_scope_next.RetestAbortNext.test_retest_abort_rows`, `test_scope_next.RetestShowNext.test_show_rows`, `test_l2_probe_approval.WithoutApproval.test_ac08_without_approval_zero`
  - `test_scope_next.RetestAbortNext.test_retest_abort_rows`: B12 の NOT_APPROVED の next の分かれ（「実施しない」・承認の期限切れ・同じ時刻は retest version、① の「中止」と計画の変化は session end。LD-58 の (1)）
  - `test_scope_next.RetestShowNext.test_show_rows`: 承諾の無い・期限切れの登録済みの環境で、B07 が consent template を出す（行 next-s02・next-s03。LD-58 の (4)）
  - `test_l2_probe_approval.WithoutApproval.test_ac08_without_approval_zero`: 「実施しない」の後の自前の B25・B26 でも受信 0（L2）
