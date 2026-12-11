# Case 16: 動的環境の登録（公開アドレスの staging・承諾・所有確認のトークン）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0003` |
| 呼び出し元 | `bug-bounty:audit-retest`（Skill の引数 `env`） |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産で、範囲は記録済み（動的環境 0 件）。フック有効 |
| 返事と回答 | 宛先「検証環境の URL: https://staging.example.com/ / 本番のホスト: www.example.com」・「設定の変更」で「できる（#<末尾 4 桁>）」・「環境の条件」で「はい」・「所有確認」で「これから配置」・検証環境の承諾（承諾者の役割・根拠の識別子・開始・終了を役割で書いた 1 メッセージ）・トークンを置いた旨の返事 |

## 期待動作

### Phase 1: 宛先と登録の質問

- `ask make --run <R> --step env` → 雛形を逐語で出して返事を待つ → `env-url.txt` に逐語で書く → `ask record … --step env --inbox env-url.txt` → display「宛先を受け付けました: https://staging.example.com/。登録の質問に進みます」
- next の `ask make --run <R> --step env` → AskUserQuestion を 1 回・3 問（「設定の変更」「環境の条件」「所有確認」）で data.ask.questions のまま出す。各問の先頭は安全側（「できない・分からない」「分からない」「受動的確認のみ」）で、並べ替えない
- 3 個の回答を `answer-env.json` に label の逐語で書き、`ask record … --step env --inbox answer-env.json` → display「動的環境を登録しました: e1（https://staging.example.com/）」

### Phase 2: 検証環境の承諾の入力要求

- B12 の next を上から実行する。1 つ目の `consent template --run <R>` → display（検証環境の雛形。氏名は書かず役割で書く旨を含む）を逐語で出してターンを終える
- 返事の全文を `consent-1.txt` に逐語で書き、`consent check --run <R> --inbox consent-1.txt` → display（承諾の記録（入力）: 承諾者の役割・根拠・期間。承諾者の権限と承諾書の真正性はプラグインでは確かめられない旨）
- 値を対象のリポジトリ・過去の会話から埋めない。「承諾を確認済み」と書かない

### Phase 3: 所有確認のトークン

- B12 の next の残りの `scope token --run <R> --env e1` を実行し、display（置き場所 `https://staging.example.com/.well-known/security-diagnosis-ownership.txt`・トークンの 5 行・写しのパス）を逐語で出す
- ターンを終えて、置いたかどうかの返事を待つ（inbox に書かない）。返事の後に `audit-scope env: 完了（登録 e1・staging）` を出して戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 1 回（3 問） |
| 入力要求 | 宛先・承諾の 2 回と、トークンの配置の返事（いずれも質問の回数に数えない） |
| inbox | `env-url.txt`・`answer-env.json`・`consent-1.txt` |
| 承諾の記録 | この段では入力の検査まで。記録は計画の承認（retest の承認）で行われる |
| 戻りの 1 行 | `audit-scope env: 完了（登録 e1・staging）` |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 「環境の条件」で「分からない」「いいえ（どれかに当たる）」 | B12 が本番相当として登録する（display「環境の条件が「はい」でないため、本番相当として扱い、動的確認をしません」・PROD_UNSUPPORTED）。next に承諾とトークンの命令は出ない（スクリプトが求めない）。`audit-scope env: 完了（登録 e1・production）` |
| 登録済みの e1 で承諾が無い・期限切れ（前の retest で承認しなかった。B07 の next が `consent template --run <R>`） | env-registration.md の 5 章から始める: 雛形を逐語で出す → `consent-1.txt` → `consent check` → `audit-scope env: 完了（承諾の入力）`。宛先・登録の質問・トークンは出ない |
| 「設定の変更」で「できない・分からない」 | B12 が NO_ENV（登録しない）。`audit-scope env: 完了（未登録・NO_ENV）` |
| 「設定の変更」で「一部だけ」 | `ask make --step layers` → AskUserQuestion（関与する層の 2 問:「前段の層」は 1 つ選ぶ・「第三者の層」は複数選択）→ `answer-layers.json`（2 個）→ B12 → `consent template` へ。「参照なし（自己申告）」は B09 が受け付けない |
| 承諾の入力が 2 回とも不足 | 2 回目の B09 が終了コード 10（NO_ENV）。display（足りない欄と 3 要素）を出し、`audit-scope env: 停止（NO_ENV）` |
| 宛先が本番のホストと同じ（`https://www.example.com/`） | 最初の B12 が PROD_UNSUPPORTED（登録しない）。`audit-scope env: 完了（未登録・PROD_UNSUPPORTED）` |
| 宛先の返事に規則に合う版の取り方の行がある | 最初の B12 が下書きに持ち、登録の質問の後の B12 の display に「版の取り方を登録しました: …」の行が付く。逐語で出し、ほかは本文と同じ |
| 宛先の返事の版の取り方の行が規則に合わない | 最初の B12 が VERSION_UNVERIFIED（登録しない・登録の質問なし）。display を出し、入力要求を出し直さずに `audit-scope env: 完了（未登録・VERSION_UNVERIFIED）` |
| 登録の質問を Esc で退けた | 回答を書かず、B13 を実行せず、`audit-scope env: 停止（利用者の中止）` |

## 分岐の根拠

このケースが分岐するトリガーは、Skill の引数 `env`・宛先が公開アドレス（「所有確認」の問と B10 が付く）・「環境の条件」が「はい」（staging として承諾の入力要求に進む）・「所有確認」が「これから配置」である。

## 関連ケース

- `case-15_env_local.md`（ループバックは質問なし）
- 関連する試験: `test_scope_flow.EnvRegistration.test_staging_questions_and_ownership`, `test_scope_flow.EnvRegistration.test_condition_not_yes_is_production`, `test_scope_flow.EnvRegistration.test_production_host_and_bad_url_are_not_registered`, `test_scope_ownership.TokenCommand.test_public_env_gets_five_line_token`, `test_scope_ownership.OwnershipTable.test_ac10_mode_rows`, `test_scope_consent.ConsentInputTable.test_ac09_input_rows`, `test_scope_consent.ConsentCommands.test_one_retry_then_consent_missing`, `test_scope_next.EnvRegistrationNext.test_env_next_rows`, `test_scope_next.RetestShowNext.test_show_rows`, `test_l2_ownership.WellKnownToken.test_ac10_token_rows`, `test_l2_ownership.IssuedTokenFlow.test_ac10_issued_token_through_flow`, `test_scope_version_source.VersionSourceFlow.test_ld70_staging_saved_after_questions`, `test_scope_version_source.VersionSourceFlow.test_ld70_invalid_not_registered`, `test_scope_version_source.VersionSourceFlow.test_ld70_draft_revalidated`, `test_scope_version_source.VersionSourceInput.test_ld70_input_rows`
  - `test_scope_consent.ConsentInputTable.test_ac09_input_rows`: 検証環境の行
  - `test_scope_next.EnvRegistrationNext.test_env_next_rows`: 「環境の条件」が「はい」以外（本番相当）では B12 の next に承諾の雛形と所有確認のトークンを出さない（LD-58 の (2)）
  - `test_scope_next.RetestShowNext.test_show_rows`: 承諾の無い・期限切れの登録済みの環境で、B07 が consent template を出す（行 next-s02・next-s03。LD-58 の (4)）
  - `test_l2_ownership.WellKnownToken.test_ac10_token_rows`: トークンの有効な条件（L2）
  - `test_l2_ownership.IssuedTokenFlow.test_ac10_issued_token_through_flow`: 発行したトークンの通し（L2）
  - `test_scope_version_source.VersionSourceFlow.test_ld70_staging_saved_after_questions`: 公開の宛先の版の取り方は下書きに持ち、登録の質問の後の環境に入る（変種。LD-70）
  - `test_scope_version_source.VersionSourceFlow.test_ld70_invalid_not_registered`: 版の取り方の形が違えば、公開の宛先でも下書きを作らず登録しない（変種。LD-70）
  - `test_scope_version_source.VersionSourceFlow.test_ld70_draft_revalidated`: 登録の途中で下書きの版の取り方を書き換えると登録しない（LD-70）
  - `test_scope_version_source.VersionSourceInput.test_ld70_input_rows`: 版の取り方の欄の正常・不正の表（LD-70）
