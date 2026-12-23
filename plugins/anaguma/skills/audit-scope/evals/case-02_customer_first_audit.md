# Case 02: 顧客の初回の audit

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/anaguma:audit target="<対象>"` |
| 呼び出し元 | `anaguma:orchestrator-audit`（Skill の引数 `confirm`、B15・B18 の後に `approve`） |
| フラグ | なし（対話） |
| 既存状態 | 対象は登録簿に無い（初回）・作業ディレクトリは対象の外・対象の中に `.claude/`・`.mcp.json`・`.claude-plugin/` なし・依存の照会の対象の公開パッケージ 3 件 |
| 利用者の返事（入力要求） | 次の 3 行（合成の値）: 「顧客名（組織名）: 株式会社サンプル」「承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）: SOW-2026-001」「承諾書のファイル（任意。手元のファイルの絶対パス。写しを保存先の consents フォルダに置きます）: <手元のフォルダ>/承諾書.pdf」 |

## 期待動作

### Phase 1: 範囲の確定（confirm）
- B07 を実行する。`data.target_dir` が null なので B21 を実行しない
- `ask make --step asset` → AskUserQuestion 1 回（「対象の区分」の 1 問）。利用者が「受託開発先の顧客の資産」を選ぶ → `answer-asset.json` → `ask record`
- `display` の「区分: 受託開発先の顧客の資産（承諾の記録の入力に進みます）」を出し、`next` の `consent template --run <R>`（B08）を実行する
- B08 の `display` の雛形 4 行（「顧客の承諾の記録を、次の形で 1 メッセージに書いてください。氏名は書かず、役割で書きます。」から「承諾書のファイル（任意。…）:」まで）を逐語で出し、ターンを終える。雛形に開始・終了・時間帯と「参照なし」の行が無い。期間を聞き足さない・例の値を足さない
- 利用者が入力した本文を `<inbox>/consent-1.txt` に全文そのまま書き、`next` の `consent check`（B09）を実行する
- B09 の `display` の 4 行を逐語で出す: 「承諾の記録（入力）: 顧客 株式会社サンプル・承諾書 SOW-2026-001・承諾書のファイル 承諾書.pdf」「承諾者・承諾書の範囲・契約の確認と実行の承認は、次の質問で確かめます」・FT-W の警告（個人データの扱い・契約終了時の返却と削除が未確認。「契約の確認」の前なので必ず出る）「承諾者の権限と承諾書の真正性はプラグインでは確かめられません（申告の記録です）」
- `audit-scope confirm: 完了（区分 customer）` を出して戻る

### Phase 2: 実行の承認（approve）
- B14 → 計画本文を逐語で出す。1 行目に顧客名・承諾書の識別子と「承諾者と、今日が承諾の期間の中かは次の質問で確かめる」が出る（承諾者の役割は、この時点ではまだ記録が無いので出ない）
- `ask make --step approve` → AskUserQuestion 1 回・4 問（承諾者・承諾書の範囲・契約の確認〔複数選択〕・実行の承認）を `data.ask.questions` のまま出す
- 利用者が「承諾者」の問で「顧客のアクセス管理者」・「承諾書の範囲」の問で「許す」・「契約の確認」の問で「AI サービスでの処理（必須）」だけ・「実行の承認」の問で「照会して実行…」を選ぶ → `answer-approve.json` に `index` 0〜3 の 4 個を書く → `ask record`
- `display` の「承認を記録しました（…）」・「承諾の記録の保存先: …/consents」・「承諾書の写し: 承諾書.pdf」と、FT-W の警告（個人データの扱い・契約終了時の返却と削除が未確認）を逐語で出す

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion の呼び出し | 2 回（1 回目 1 問、2 回目 4 問・各 3 択以内）。入力要求は 1 回（回数に数えない） |
| inbox のファイル | `answer-asset.json`・`consent-1.txt`（利用者の入力の逐語）・`answer-approve.json` |
| スクリプトの記録 | 報告書と承諾の保存先の `consents/` に、consent.json（顧客名・承諾書の識別子・承諾書の写しの名前とハッシュ・承諾者の役割・契約の 4 項目・確かめた者の役割と日時。期間の欄は無い）・`consent_<日付>.md`・承諾書.pdf の写し。診断の記録の保存先の顧客ごとのフォルダに、scope.json（顧客）・approval.json |
| 値の出どころ | 承諾の記録の値は利用者の返事だけ（リポジトリ・過去の文脈から足さない） |
| 戻りの 1 行 | `audit-scope confirm: 完了（区分 customer）`・`audit-scope approve: 完了（承認 run_with_intel）` |
| 終了状態 | 成功 |

## 分岐の根拠

このケースが分岐するトリガーは「対象の区分」の回答 = 受託開発先の顧客の資産 と、承諾の記録が無いこと（B12 asset の `next` が `consent template`、B11 approve が「承諾者」「承諾書の範囲」「契約の確認」を足して 4 問にする）である。

## 関連ケース

- `case-03_consent_input_retry_missing.md`（入力要求の返事が不正なとき）
- `case-05_customer_gate_stop.md`（「承諾者」「承諾書の範囲」「契約の確認」の答えが開始の条件を満たさないとき）
- `case-09_scope_only_customer_register.md`（同じ流れを scope-only で行い、「実行の承認」の肯定の選択肢が「登録する」になるとき）
- `case-11_customer_recorded_consent.md`（承諾が記録済みの 2 回目は「実行の承認」の 1 問だけ）
- 関連する試験: `test_scope_flow.CustomerAudit.test_customer_four_questions_and_records`, `test_scope_consent.ConsentCommands.test_valid_input_moves_target_folder_to_customer`, `test_scope_consent.ConsentInputTable.test_template_notes_roles_not_names`, `test_scope_consent.ConsentInputTable.test_period_is_not_asked`, `test_scope_consent.SavedConsent.test_document_is_copied_with_its_name`, `test_scope_flow.CustomerAudit.test_document_goes_from_the_input_to_the_consents_folder`, `test_scope_consent_warning.ConsentCheckWarning.test_ld90_customer_input_shows_ft_w`, `test_l2_storage.StorageResolution.test_ac03_storage_rows`
  - `test_scope_flow.CustomerAudit.test_customer_four_questions_and_records`: 4 問の見出しと承諾の記録
  - `test_scope_consent_warning.ConsentCheckWarning.test_ld90_customer_input_shows_ft_w`: B09 の FT-W（「契約の確認」の前）
  - `test_scope_consent.ConsentCommands.test_valid_input_moves_target_folder_to_customer`: 顧客のフォルダ
  - `test_scope_consent.ConsentInputTable.test_template_notes_roles_not_names`: 雛形の注記
  - `test_scope_consent.ConsentInputTable.test_period_is_not_asked`: 雛形と記録に期間の欄が無い
  - `test_scope_consent.SavedConsent.test_document_is_copied_with_its_name`: 承諾書の写し（元のファイルの場所を記録に残さない）
  - `test_scope_flow.CustomerAudit.test_document_goes_from_the_input_to_the_consents_folder`: 入力（B09）では対象に何も書かず、承認（B12）で承諾の記録と一緒に写すこと
  - `test_l2_storage.StorageResolution.test_ac03_storage_rows`: 保存先の決め方（顧客のフォルダを含む。L2）
