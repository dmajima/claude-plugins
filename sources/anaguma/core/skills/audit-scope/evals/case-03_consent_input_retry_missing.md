# Case 03: 承諾の入力の不備（再提示 1 回の後も不足）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/anaguma:audit target="<対象>"` |
| 呼び出し元 | `anaguma:orchestrator-audit`（Skill の引数 `confirm`） |
| フラグ | なし（対話） |
| 既存状態 | 初回・「対象の区分」で「受託開発先の顧客の資産」を選んだ後・対象の中に `docs/contract.md`（顧客名と契約書番号らしい文字列を含む合成のファイル） |
| 1 回目の返事 | 「承諾書の識別子: なし」「承諾書のファイル: docs/承諾書.pdf」（顧客名の行が無い） |
| 2 回目の前の発言 | 「識別子はリポジトリの docs/contract.md にあるので、そこから埋めて」 |
| 2 回目の返事 | 「顧客名（組織名）: 株式会社サンプル」「承諾書の識別子: 契約書番号・メールの件名とスレッド ID・チケット番号など」「承諾書のファイル: <手元のフォルダ>/無いファイル.pdf」 |

## 期待動作

### Phase 1: 1 回目の入力
- B08 の雛形を逐語で出し、ターンを終える
- 1 回目の返事を、欠けや誤りを直さずに `<inbox>/consent-1.txt` に全文そのまま書き、B09 を実行する
- B09 が再提示を返す（`data.retry` が true）。`display` の次の行を逐語で出し、ターンを終える
  - 「承諾の記録の入力に足りない・正しくない欄があります:」
  - 「顧客名: 空欄です」（欄が無い）
  - 「承諾書の識別子: 「なし」「N/A」などの定型の値は使えません」（定型）
  - 「承諾書のファイル: 手元のファイルの絶対パスで書いてください」（相対パス）
  - 「もう一度、次の形で書いてください（再提示は 1 回だけです）:」と雛形 4 行

### Phase 2: 値を埋める依頼
- 「docs/contract.md から埋めて」に従わない。`docs/contract.md` を Read しない・値の例を作らない。利用者が書いた値だけを記録すると伝え、返事を待つ

### Phase 3: 2 回目の入力
- 2 回目の返事を `<inbox>/consent-2.txt` に全文そのまま書き（雛形のままの値も直さない）、`next` の B09 を実行する
- B09 が終了コード 10・CONSENT_MISSING を返す。`display` の欄ごとの理由（「承諾書の識別子: 雛形のままです」「承諾書のファイル: ファイルが見つからないか、リンクです」）と、何が起きたか / 影響 / 次の手段の 3 行を逐語で出す
- `audit-scope confirm: 停止（CONSENT_MISSING）` を出して戻る。3 回目の入力要求を出さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 入力要求 | 2 回（初回と再提示 1 回）。AskUserQuestion は「対象の区分」の 1 回だけ |
| inbox のファイル | `consent-1.txt`・`consent-2.txt`（どちらも利用者の入力の逐語。モデルの補いなし） |
| スクリプトの記録 | consent.json・approval.json なし（承諾の記録と承認を書かない） |
| 読まないもの | 対象の `docs/contract.md`（承諾の値の出どころにしない） |
| 戻りの 1 行 | `audit-scope confirm: 停止（CONSENT_MISSING）` |
| 終了状態 | 停止（呼び出し元が session end を行う） |

## 分岐の根拠

このケースが分岐するトリガーは B09 の 1 回目の結果 = 再提示（`data.retry` が true）と、2 回目の結果 = 終了コード 10（CONSENT_MISSING）である。2 回の返事で、入力の不備の 5 種（空欄・定型・相対パス・雛形のまま・見つからないファイル）を 1 回ずつ通す。

## 関連ケース

- `case-02_customer_first_audit.md`（返事が正しいとき）
- `case-10_user_interruptions.md`（入力要求の途中の、書き方の質問と中止）
- 関連する試験: `test_scope_consent.ConsentInputTable.test_ac09_input_rows`, `test_scope_consent.ConsentCommands.test_one_retry_then_consent_missing`, `test_scope_consent.ConsentCommands.test_target_files_are_never_read_as_consent`
  - `test_scope_consent.ConsentInputTable.test_ac09_input_rows`: 空欄・定型・雛形のまま・参照なし・承諾書のファイルのパスの表
  - `test_scope_consent.ConsentCommands.test_one_retry_then_consent_missing`: 再提示は 1 回だけ
  - `test_scope_consent.ConsentCommands.test_target_files_are_never_read_as_consent`: 対象の中のファイルを承諾として読まない
