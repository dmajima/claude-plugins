# Case 02: 引数なし・local を登録済み・対象の変種

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest`（引数なし） |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産。動的環境 e1（`http://127.0.0.1:8080/`。local）を登録済みで、local の申告はまだ記録していない。最新の報告の未解消の指摘が 3 件（うち High 以上が 1 件）で、3 件とも動的な再確認の要求が作られる |

## 期待動作

### Phase 1: 対象の選択と静的の再検査

- B07 → display（next は空）→ B22 → display「retest の対象: 3 件（修正確認待ちにしました）」
- B24 → display（動的な再確認の要求の件数）→ next の B14 → display（計画本文。1 行目は区分 ローカル・ホスト 127.0.0.1・承諾 不要（ローカル）。承認の注意の行〔FT-B1〕は無い）を逐語で出す

### Phase 2: 計画の承認（2 問）

- next の B11 → AskUserQuestion を 1 回・2 問で出す:「再確認の対象」（「中止」・「最新の報告の未解消すべて」・「重大度が High 以上の指摘だけ」。変種の説明は「指摘 N 件を再確認します（要求 M 件）」）と「計画の承認」（「実施しない」・「実施（127.0.0.1 へ GET/HEAD 最大 <件数> 件・#<末尾 4 桁>）」）。「計画の承認」の「実施」の説明には「「再確認の対象」で選んだ対象の要求だけ。」と、端末上で起動したプロセスで転送ではない旨の申告が含まれる
- 選択肢の順・label・description を変えず、推奨を示さない
- 「再確認の対象」で「重大度が High 以上の指摘だけ」、「計画の承認」で「実施（…）」を選んだ回答を、answers の index 0 と 1 に label の逐語で書き（`answer-retest.json`）、B12 を実行する
- 承認が変種の計画ダイジェストに束縛されること・local の申告の記録はスクリプトが行う（モデルは別に記録しない）

### Phase 3: 動的な再現確認から判定まで

- B25 → display（準備・停止ファイル）→ next の B26 を timeout = timeout_ms・背景なしで実行 → B23 → B27 → B27 の封筒を返す
- 変種に入らなかった 2 件も、B27 が静的の再検査と「承認なし」で判定する（モデルは件数を作らない）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 1 回（2 問。index 0 と 1） |
| 回答の selected | 選ばれた label の逐語（末尾の `#` と 4 桁を含む） |
| B26 の Bash | 1 回（timeout = timeout_ms・背景なし） |
| 戻り | B27 の封筒 |

## 分岐の根拠

このケースが分岐するトリガーは、引数が無い（B24 が対象の変種を 2 つまで作り、B11 が「再確認の対象」の問を足す）と、動的環境の区分が local（「計画の承認」の説明に local の申告が入り、承認の注意の行が出ない）である。

## 関連ケース

- `case-01_staging_active_finding_id.md`（引数ありで「計画の承認」だけ）
- `case-05_declined_static_only.md`（「再確認の対象」で「中止」の変種）
- 関連する試験: `test_scope_flow.RetestPlan.test_dynamic_plan_variants_and_local_declaration`, `test_ledger_judge_flow.JudgeFlow.test_variants_for_retest_without_arguments`, `test_ledger_judge_flow.JudgeFlow.test_arguments_make_no_variants`, `test_scope_approval.ApprovalTable.test_variant_narrows_requests`
