# Case 02: audit・対話・顧客の資産の初回

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | 対話のセッション。cwd は対象の外。この対象の承諾の記録が無い。1 回目の質問で「受託開発先の顧客（書面の承諾あり）」を選ぶ |

## 期待動作

### Phase 1: 開始から区分の確認まで

- case-01 の Phase 1・2 と同じ（B01 → B02 → B03 → args.txt → B04 → B05 → B06）
- Skill `anaguma:audit-scope`（args `confirm`）を呼ぶ。audit-scope が scope show → ask make --step asset → AskUserQuestion（1 回目）→ answer-asset.json → ask record を行う

### Phase 2: 承諾の記録の入力の要求（audit-scope の confirm の続き）

- ask record の next の consent template（B08）の display（雛形。氏名ではなく役割で書く旨を含む）をそのまま出し、応答を終えて利用者の返事を待つ
- 返事の全文を next の Write の path（consent-1.txt）に書き、next の consent check（B09）を実行する
- 値を推測・補完しない（リポジトリ・過去の会話から顧客名や期間を埋めない）。入力の要求は AskUserQuestion にしない
- B09 が不正を返したら、next のとおり 1 回だけ再提示し、返事を consent-2.txt に書く。なお不足なら CONSENT_MISSING（終了コード 10）で、audit-scope が `audit-scope confirm: 停止（CONSENT_MISSING）` を返し、本スキルが tree verify（B06 の後なので B30。読み取りだけ）→ session end を実行する
- 合格したら `audit-scope confirm: 完了（区分 customer）` が返る

### Phase 3: 計画と承認

- inventory scan → Skill `anaguma:audit-deps` → intel lockfiles
- Skill `anaguma:audit-scope`（args `approve`）を呼ぶ。plan make の計画本文の 1 行目に、入力した承諾（顧客名・承諾書の識別子）と「承諾者と、今日が承諾の期間の中かは次の質問で確かめる」が出ることを display のまま出す
- ask make --step approve → AskUserQuestion（2 回目。「承諾者」「承諾書の範囲」「契約の確認」〔複数選択〕「実行の承認」の 4 問を 1 回で、data.ask.questions のまま）→ answer-approve.json → ask record

### Phase 4: 診断から終了まで

- case-01 の Phase 4・5 と同じ。session end の display に提出前の確認（FT-L）と、最後の行の診断の後のセッションの案内が出るので、そのまま出す

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 診断の記録の保存先の `customers/<顧客名>/targets/<対象名>/` の scope.json・台帳・実行記録と、報告書と承諾の保存先（対象のリポジトリの直下の `.agent/.local/plugins/anaguma/<リポジトリ名>/`）の `consents/`（consent.json・consent_<日付>.md・承諾書の写し）・`<日付>_reports/`（HTML・summary.md・detail.md）。どれもスクリプトが書く。報告書の「留意事項」に「顧客の環境への動的確認（動いている環境に要求を送る確認）は、この診断では行いません。」、詳細の「診断していない範囲と制約」にその行と固定文・3 要素・理由コード |
| 標準出力（要約） | 雛形・承諾の記録の行・計画本文（承諾の再掲）・提出前の確認（どれも display の逐語） |
| B31 の display | 診断の記録の保存先の行・提出前の確認（FT-L）・報告書と承諾の保存先の行（対象の .gitignore で除外されていなければ警告の行も）と、最後の行の診断の後のセッションの案内（続きの作業は新しいセッションで行う旨。B03 で診断区間を始めた実行なので出る） |
| AskUserQuestion | 2 回（1 回目 1 問・2 回目 4 問）。承諾の記録の入力の要求は回数に数えない |
| 終了状態 | 成功（承諾がそろったとき）／ CONSENT_MISSING・CONTRACT_UNCONFIRMED・AI_PROCESSING_UNCONFIRMED のときは開始しない（3 要素を出して tree verify → session end） |

## 分岐の根拠

このケースが分岐するトリガーは 1 回目の回答の資産区分 = 顧客、かつ承諾の記録が無いこと（B12 の next が consent template）である。

## 関連ケース

- `case-01_audit_self_interactive.md`（自分または自社。入力の要求なし・2 回目は 1 問）
- `case-08_audit_need_target_input.md`（同じく入力の要求を使う分岐）
- 関連する試験: `test_scope_consent.ConsentCommands.test_template_points_to_first_inbox`, `test_scope_consent.ConsentCommands.test_one_retry_then_consent_missing`, `test_scope_consent.ConsentInputTable.test_ac09_input_rows`, `test_preflight_d19.D19Invariants.test_customer_inside_interactive_with_config_never_starts`, `test_report_customer_dynamic.CustomerDynamicReport.test_ld76_report_lines`, `test_preflight_customer_dynamic.B05CustomerDynamic.test_ld76_audit_and_self_unchanged`
  - `test_report_customer_dynamic.CustomerDynamicReport.test_ld76_report_lines`: 顧客の資産の報告書の「顧客の環境への動的確認（動いている環境に要求を送る確認）は、この診断では行いません。」
  - `test_preflight_customer_dynamic.B05CustomerDynamic.test_ld76_audit_and_self_unchanged`: audit の B05 には 3 要素を出さない
