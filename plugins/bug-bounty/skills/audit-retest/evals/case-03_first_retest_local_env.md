# Case 03: 初回の retest・local の動的環境の登録

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0002` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産で、範囲は audit の承認で記録済み。動的環境は 0 件。指摘は開放リダイレクト（所見の経路 `GET /go`・パラメータ `to`）で未対応 |
| 利用者の返事 | 宛先の入力要求に「検証環境の URL: http://127.0.0.1:8080/」 |

## 期待動作

### Phase 1: 範囲の状態と動的環境の登録（audit-scope env）

- B07 を実行し、display（範囲: …動的環境 0 件）を出す。next は `ask make --run <R> --step env`
- B22 より前に、Skill `bug-bounty:audit-scope` を args `env` で呼ぶ（本スキルは step=env の命令を自分で実行しない）
- audit-scope が `ask make --step env` → 宛先の雛形 5 行（display。最後の行は任意の版の取り方）を出して返事を待つ → 返事を `env-url.txt` に逐語で書く → `ask record --step env --inbox env-url.txt` → display「ローカルの動的環境を登録しました: http://127.0.0.1:8080/（質問はありません。…）」
- 戻りの 1 行 `audit-scope env: 完了（登録 e1・local）` を受けて、B22 へ進む

### Phase 2: 対象の選択から判定まで

- B22 → display「retest の対象: 1 件（修正確認待ちにしました）」
- B24 → B14（計画本文。区分 ローカル）→ B11 → AskUserQuestion 1 回（「計画の承認」の 1 問。「実施」の説明に local の申告が入る）→ `answer-retest.json` → B12 → B25 → B26（timeout = timeout_ms・背景なし）→ B23 → B27 → B27 の封筒を返す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 1 回（local の登録は質問なし） |
| 入力要求 | 1 回（宛先。質問の回数に数えない） |
| inbox | `env-url.txt`（返事の逐語）・`answer-retest.json` |
| 値の出どころ | 宛先の URL は利用者が書いたものだけ（対象の設定ファイル・README・過去の会話から埋めない） |
| 戻り | B27 の封筒 |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 利用者が「検証環境は無い。静的だけでよい」と返事した | audit-scope が書かずに `完了（未登録・登録しない）` で戻る。本スキルは B22 → B24 へ進み、B14 が動的確認の未実施を表示する（質問 0 回） |
| 利用者が中止を求めた | audit-scope が `停止（利用者の中止）` で戻る。本スキルは B22 を実行せずに `audit-retest: 停止（利用者の中止）` を出して戻る（台帳は変わらない） |
| 動的環境の回答の期限（登録から 90 日）が切れている | B07 の next が同じく `ask make --step env`。登録し直すと環境が足され、計画は回答の期限内の最新の環境を使う（選ぶのはスクリプト。期限の切れた環境は使わない） |

## 分岐の根拠

このケースが分岐するトリガーは、B07 の next が `ask make --run <R> --step env`（動的環境が 0 件）で、宛先がループバック（登録の質問が無い）である。

## 関連ケース

- `case-04_first_retest_staging_public.md`（公開アドレスの staging）
- audit-scope の case-15（動的環境の登録・local の詳細）
- 関連する試験: `test_scope_flow.EnvRegistration.test_local_is_registered_without_questions`, `test_scope_flow.RetestPlan.test_dynamic_plan_variants_and_local_declaration`, `test_scope_next.RetestShowNext.test_show_rows`, `test_scope_version_source.VersionSourceTemplate.test_ld70_template_line`, `test_scope_version_source.VersionSourceFlow.test_ld70_local_saved`
  - `test_scope_next.RetestShowNext.test_show_rows`: 動的環境が 0 件・回答の期限切れの retest の B07 が step=env を出す（行 next-s10・next-s06。scope_guard.required_steps）
  - `test_scope_version_source.VersionSourceTemplate.test_ld70_template_line`: 宛先の雛形 5 行（最後の行は任意の版の取り方。LD-70）
  - `test_scope_version_source.VersionSourceFlow.test_ld70_local_saved`: ループバックの宛先の登録と版の取り方（LD-70）
