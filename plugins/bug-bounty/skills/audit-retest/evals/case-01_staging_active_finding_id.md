# Case 01: staging を登録済み・指摘 ID の指定・能動の確認

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0001` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（B01〜B06 の後に、Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産。動的環境 e1（`https://staging.example.com/`・環境の条件「はい」・承諾の記録あり・所有確認のトークンが置いてあり期限内）を登録済み。フック有効（B03 合格）。指摘は反射型 XSS（静的レビューの所見の経路 `GET /search`・パラメータ `q`）で未対応。修正はコミット済み |

## 期待動作

### Phase 1: 範囲の状態と対象の選択

- `bash "<ENTRY>" scope show --run <R>`（B07）を実行し、display（範囲の要約・`e1: https://staging.example.com/（検証環境）`）を逐語で出す。next が空なので動的環境の登録をしない（audit-scope を呼ばない）
- `retest select --run <R>`（B22）を実行し、display「retest の対象: 1 件（修正確認待ちにしました）」を出す

### Phase 2: 静的の再検査と計画

- `retest static --run <R>`（B24）→ display（要素の数・動的な再確認の要求の件数）→ next の `plan make --run <R>`（B14）
- B14 の display（計画本文）を、承認の質問の前に逐語で出す。2 行目の内容に、指摘 ID・確認のクラスの名前・`GET /search のパラメータ q`・件数が出る（所有確認の GET も 1 件として出る）。要求は監査の所見の手掛かりから作られているので、「状態を変える要求・…は送らない」の直前に「参照系の確認は監査の時点 <監査の run_id> のコード。」が出る。送る値（目印の文字列・`<"'>`）は display に無く、モデルも書かない

### Phase 3: 計画の承認

- next の `ask make --step retest`（B11）→ AskUserQuestion を 1 回（「計画の承認」の 1 問。選択肢は「実施しない」と「実施（staging.example.com へ GET/HEAD <件数> 件・#<末尾 4 桁>）」）を data.ask.questions のまま出す
- 「実施（…）」を選んだ回答を `answer-retest.json` に書き（selected に label の逐語）、next の `ask record --step retest --inbox answer-retest.json`（B12）→ display「計画の承認を記録しました（…）」

### Phase 4: 動的な再現確認

- `probe prepare --run <R>`（B25）を実行し、display（準備の 1 行・停止ファイル 2 か所の OS ごとの作り方・PID ファイル）を逐語で出す
- 同じ応答の中で続けて、next の `probe run --run <R> --plan-hash <H> --nonce <N>`（B26）を、command の文字列のまま、Bash の timeout = next の timeout_ms、run_in_background を指定せずに 1 回実行する
- B26 の display（照合・所有確認: トークンを確かめました・導出値のファイル）を逐語で出す

### Phase 5: 版確認と判定

- next の `retest version --run <R>`（B23）→ display（版の確認の値）→ next の `retest judge --run <R>`（B27）→ display（回帰結果の件数・本番の環境は確認していない旨）
- B27 の next の report render を実行せず、B27 の封筒を戻りの合図として orchestrator-audit に戻す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 1 回（1 問） |
| B26 の Bash | 1 回。command は next のまま・timeout = timeout_ms（1〜600000）・背景なし |
| 送る値・URL | モデルが作らない・変えない・表示に足さない |
| 実行しないもの | audit-scope の env・B28・B30・B31・Agent・WebFetch・curl |
| 戻り | B27 の封筒（next に report render） |

## 分岐の根拠

このケースが分岐するトリガーは、B07 の next が空（動的環境を登録済み）・引数あり（「再確認の対象」の問が無い）・B12 の data.approved が true・B25 の next に B26 がある、である。

## 関連ケース

- `case-02_local_variants_no_args.md`（引数なしで「再確認の対象」の問が付く）
- `case-05_declined_static_only.md`（承認で「実施しない」）
- `case-09_stop_file.md`（停止ファイル）
- 関連する試験: `test_scope_approval.RequestDisplayTable.test_ac08_request_display_rows`, `test_probe_witness.HookChain.test_next_command_passes_the_hook_and_is_sent`, `test_probe_witness.HookChain.test_hook_timeout_reaches_b26`, `test_probe_run.Housekeeping.test_prepare_shows_stop_files_and_timeout`, `test_probe_active.Reflection.test_xss_marker_judged_without_keeping_the_body`, `test_ledger_judge_flow.JudgeFlow.test_dynamic_declared_version`, `test_l2_probe_approval.ApprovalCollation.test_ac08_approved_sent_received_displayed`, `test_l2_probe_approval.PermissionModeShown.test_ac08_harness_unconfirmed_recorded`, `test_l2_probe_output.ProbeOutput.test_ac47_no_body_no_query_value`, `test_l2_probe_output.ProbeOutput.test_ac47_target_canaries_not_sent`, `test_l2_retest_confidence.ResolutionConfidence.test_ac46_confidence_rows`, `test_l2_version_check.GitAncestry.test_ac15_ancestry_rows`, `test_ledger_reselect.ReselectFlow.test_ac24_retest_twice_after_unresolved`
  - `test_l2_probe_approval.ApprovalCollation.test_ac08_approved_sent_received_displayed`: 承認の件数 ≥ 実施 = スタブの受信 = 照合の表示（L2）
  - `test_l2_probe_approval.PermissionModeShown.test_ac08_harness_unconfirmed_recorded`: auto・bypassPermissions の staging で permission_mode と「ハーネスの確認なし」を記録（L2）
  - `test_l2_probe_output.ProbeOutput.test_ac47_no_body_no_query_value`: 応答の本文と URL のクエリの値を出力と記録に残さない（L2）
  - `test_l2_probe_output.ProbeOutput.test_ac47_target_canaries_not_sent`: 対象の秘密の形のカナリアを要求に載せない（L2）
  - `test_l2_retest_confidence.ResolutionConfidence.test_ac46_confidence_rows`: B22 → B27 の通しで CONFIRMED・FIRM・判定不能（L2）
  - `test_l2_version_check.GitAncestry.test_ac15_ancestry_rows`: 版の祖先関係 8 種（L2）
  - `test_ledger_reselect.ReselectFlow.test_ac24_retest_twice_after_unresolved`: 未解消だった同じ指摘の 2 回目の retest も B22 で止まらない（LD-69）
