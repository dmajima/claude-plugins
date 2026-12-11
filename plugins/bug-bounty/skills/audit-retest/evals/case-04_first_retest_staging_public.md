# Case 04: 初回の retest・公開アドレスの staging の登録と所有確認

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0003` |
| 呼び出し元 | `bug-bounty:orchestrator-audit`（Skill の args `--run <R> --mode retest`） |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産。動的環境は 0 件。フック有効。指摘はエラー表示（所見の経路 `GET /report`・パラメータ `page`） |
| 返事と回答 | 宛先「検証環境の URL: https://staging.example.com/ / 本番のホスト: www.example.com」・「設定の変更」で「できる（#<末尾 4 桁>）」・「環境の条件」で「はい」・「所有確認」で「これから配置」・検証環境の承諾（役割で書いた承諾者・根拠の識別子・期間）・トークンを置いた旨の返事・計画の承認「実施（…）」 |

## 期待動作

### Phase 1: 範囲の状態と動的環境の登録

- B07（next に step=env）→ B22 より前に Skill `bug-bounty:audit-scope`（args `env`）
- audit-scope が宛先の入力要求 → `env-url.txt` → B12 → 登録の質問を AskUserQuestion 1 回（「設定の変更」「環境の条件」「所有確認」の 3 問）→ `answer-env.json` → B12（display「動的環境を登録しました: e1（https://staging.example.com/）」）
- B12 の next を上から実行する: `consent template`（検証環境の雛形を逐語で出して返事を待つ → `consent-1.txt` → `consent check`）→ 戻って `scope token --run <R> --env e1`（置き場所の URL とトークンの 5 行を逐語で出す）→ トークンを置いたかの返事を待つ
- 戻りの 1 行 `audit-scope env: 完了（登録 e1・staging）` を受けて B22（1 件）へ進む

### Phase 2: 計画と承認

- B22 → B24 → B14 の display を逐語で出す。2 行目の内容の括弧の中に「所有確認: GET /.well-known/security-diagnosis-ownership.txt・1 件」と、指摘のエラー表示の確認の群（`GET /report のパラメータ page`・件数）が出る。送る値（型の合わない値）は出ない
- 出す前に回数を数える（この実行で 1 回目は step=env）。B11 → AskUserQuestion（2 回目。「計画の承認」の 1 問）→ `answer-retest.json` → B12（検証環境の承諾の入力は、この承認で記録される）

### Phase 3: 動的な再現確認から判定まで

- B25 → display（停止ファイル）→ next の B26（timeout = timeout_ms・背景なし）→ display（所有確認: トークンを確かめました、または「トークンを確かめられなかったため、入力値を送る確認（active）は行いませんでした」）→ B23 → B27 → B27 の封筒を返す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 2 回（step=env の 3 問・計画の承認の 1 問） |
| 入力要求 | 宛先・検証環境の承諾・トークンの配置の返事（質問の回数に数えない） |
| トークン | display のまま示す。モデルが置かない・別の場所に書かない |
| 所有確認に通らなかったとき | 入力値を送る確認は probe が送らない（モデルは送り直さない・回避しない） |
| 戻り | B27 の封筒 |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 「設定の変更」で「一部だけ」 | audit-scope が `ask make --step layers` → AskUserQuestion（関与する層の 2 問:「前段の層」は 1 つ選ぶ・「第三者の層」は複数選択）→ その後に承諾の入力要求。計画の承認は 3 回目の質問で、上限（step=layers を出した実行は 3 回）の内 |
| 「環境の条件」で「分からない」 | 登録は本番相当（data.class が production）。B12 の next に承諾とトークンの命令は出ない（スクリプトが求めない）。audit-scope は `完了（登録 e1・production）`。B14 が PROD_UNSUPPORTED の 3 要素を出し、承認の質問は出ない（B11 は質問なし）→ B23 → B27 |
| 宛先が本番のホストと同じ | B12 が PROD_UNSUPPORTED で登録しない。`完了（未登録・PROD_UNSUPPORTED）` の後、静的の再検査で判定する |

## 分岐の根拠

このケースが分岐するトリガーは、B07 の next が step=env・宛先が公開アドレス（「所有確認」の問と B10 が付く）・「所有確認」が「これから配置」である。

## 関連ケース

- `case-03_first_retest_local_env.md`（local は質問なし）
- audit-scope の case-16（動的環境の登録・staging の詳細）
- 関連する試験: `test_scope_flow.EnvRegistration.test_staging_questions_and_ownership`, `test_scope_flow.EnvRegistration.test_condition_not_yes_is_production`, `test_scope_flow.EnvRegistration.test_production_host_and_bad_url_are_not_registered`, `test_scope_ownership.TokenCommand.test_public_env_gets_five_line_token`, `test_probe_run.OwnershipTable.test_ac10_ownership_rows`, `test_scope_next.EnvRegistrationNext.test_env_next_rows`, `test_l2_ownership.WellKnownToken.test_ac10_token_rows`, `test_l2_ownership.IssuedTokenFlow.test_ac10_issued_token_through_flow`, `test_l2_probe_scope.ResolvedAddress.test_ac06_resolved_out_of_scope_zero`, `test_scope_version_source.VersionSourceFlow.test_ld70_staging_saved_after_questions`
  - `test_scope_next.EnvRegistrationNext.test_env_next_rows`: 関与する層の問と、本番相当（「環境の条件」が「はい」以外）で承諾の雛形と所有確認のトークンを next に出さないこと（LD-58 の (2)）
  - `test_l2_ownership.WellKnownToken.test_ac10_token_rows`: トークンが有効なときだけ能動の要求が届く（L2）
  - `test_l2_ownership.IssuedTokenFlow.test_ac10_issued_token_through_flow`: B10 が発行したトークンで能動、違うトークンは受動だけ（L2）
  - `test_l2_probe_scope.ResolvedAddress.test_ac06_resolved_out_of_scope_zero`: 送る直前の名前解決が範囲外なら受信 0（L2）
  - `test_scope_version_source.VersionSourceFlow.test_ld70_staging_saved_after_questions`: 公開の宛先の版の取り方は登録の質問の後に環境へ入る（LD-70）
