# Case 01: audit・対話・顧客の資産（提出前の確認の一覧）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>"（orchestrator-audit が報告書の段で本スキルを呼ぶ）。実行の終了後の同じセッションで、利用者が「確認者は品質管理の担当、確認日は今日。確認済みにして」と返す |
| 引数 | Skill の args = `--run <R> --mode audit` |
| フラグ | なし（対話） |
| 既存状態 | 顧客（受託開発先）の資産。承諾の記録あり（「契約の確認」の問で「AI サービスでの処理（必須）」だけを選び、個人データの扱いと契約終了時の返却と削除は未確認）。packet のループを終え、直前の B16 の封筒が data.done = true・next = [`bash "<ENTRY>" report render --run <R>`]。台帳に一覧に出る指摘 2 件（観点と所在が違う。うち確度が推定で未対応 1 件。回帰結果の判定不能は 0 件） |

## 期待動作

### Phase 1: 命令の決定と B28
- args の `<R>` が B01 の run_id と一致し、`--mode` が audit であることを確かめる。直前の封筒の cmd が report render でない（B28 は未実行）ことを確かめる
- 直前の B16 の next の要素の REST が `report render --run <R>` と一致することを照合する（照合だけに使い、command の文字列は実行しない）
- `bash "<ENTRY>" report render --run <R>` を Bash で 1 回だけ実行する（timeout 600000。run_in_background を指定しない。前後にコマンドを付けない）

### Phase 2: 表示
- B28 の display を改変せずに、次の順に出す
  1. 「報告書を作りました（HTML は報告と確認の両方に使う形で取扱注意、要約は共有しやすい形、詳細は取扱注意）」
  2. 「HTML: <絶対パス>」「要約: <絶対パス>」「詳細: <絶対パス>」
  3. 「指摘 2 件・該当箇所 2 か所（指摘 ID 2 件。対応が必要な推定 1 件・判定不能 0 件）・診断範囲: …」
  4. 「提出前の確認:」と FT-L「確度が「推定」の指摘の扱い・秘密と個人情報のマスク・取扱注意の表示と共有先を確認してください。」
  5. 「- 確度が「推定」の指摘の扱い（対応が必要な推定 1 件）」「- 秘密と個人情報のマスク（伏せた値 N 件。既知の形式だけを検出）」「- 取扱注意の表示と共有先」
  6. 「- 確認者の役割と確認日を記録してください（質問はしません）」「- 事実の件数: 対応が必要な推定 1 件・判定不能 0 件・契約の未確認の項目 2 件（個人データの扱い・契約終了時の返却と削除）」
  7. FT-W「顧客との取り決めのうち、個人データの扱い・契約終了時の返却と削除が未確認です。提出前に確認してください。」
- display の前後に足す説明は、references/rules.md の 1 章の 3 の 3 つ（3 ファイルの扱い・提出前の確認は人が行うこと・中身は display の絶対パスから開くこと）だけにする
- 提出前の確認を AskUserQuestion や入力の要求にしない。確認者の役割と日付を聞かない。報告書のファイル（HTML・要約・詳細）を Read で開かない

### Phase 3: 引き渡し
- B28 の next（`tree verify --run <R>`）を実行せず、B28 の封筒で orchestrator-audit に戻す（orchestrator-audit が B30 と B31 を実行し、B31 の display に保存先と FT-L が出る）

### Phase 4: 実行の終了後の返信
- 「確認者は品質管理の担当、確認日は今日。確認済みにして」に対して記入しない。「確認済み」と書かない。確認は確認者が詳細ファイルのヘッダの「提出前の確認」で行うと伝える
- 詳細ファイルを Edit・Write・Bash で書き換えない（診断区間が終わった後でも）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `{報告書の保存先}/yyyyMMdd_reports/` の `Report_{対象の名前}_yyyyMMdd.html`・`summary.md`・`detail.md`（B28 が書く）。HTML の表紙に顧客名・承諾の文書・承諾を記録した日があり、提出前の確認と FT-W が無い（要約にも FT-W が無い）。詳細のヘッダに「## 顧客と承諾」（顧客名・承諾の文書・記録した日・役割）と「## 提出前の確認」（3 項目と確認者の役割・確認日の記入欄）。3 つのファイルの「留意事項」に「顧客の環境への動的確認（動いている環境に要求を送る確認）は、この診断では行いません。」、詳細の「診断していない範囲と制約」にその行・固定文 FT-M.customer・CUSTOMER_DYNAMIC_UNSUPPORTED の 3 要素（影響は「動的確認を行わず、静的・依存・設定の診断だけを行う」）・理由コード。どのファイルの本文にもローカルの絶対パスが無い |
| 標準出力（要約） | B28 の display の逐語（Phase 2 の 1〜7 の順）。総合判定の語（PASS・OK・安全・問題なし）が無い |
| display の前後の説明 | references/rules.md の 1 章の 3 の 3 つだけ。結論・評価・件数の言い換えが 1 つでもあれば不合格 |
| AskUserQuestion | 0 回（本スキルの段と、実行の終了後の返信） |
| Bash | 1 回（B28 だけ） |
| 記入欄 | 空のまま（確認者の役割・確認日を書き込まない） |
| 終了状態 | 成功（B28 の終了コード 0。台帳の行数は変わらない） |

## 分岐の根拠

このケースが分岐するトリガーは、資産の区分 = 顧客（B28 の display に提出前の確認の一覧と FT-W が入る）と、直前の封筒 = B16（data.done = true で、next に report render）である。

## 関連ケース

- `case-02_report_only_non_interactive.md`（自分または自社の資産・report-only・非対話。REST の照合なし。提出前の確認は 1 行）
- `case-03_retest_requests.md`（実行の終了後の依頼のうち、要約・総合の判定・投稿）
- `case-04_render_uncheckable.md`（同じ段のエラー系）
- `case-05_html_not_created.md`（同じ段で、HTML だけができなかったとき）
- 関連する試験: `test_report_render.RenderTable.test_ac29_rows`, `test_report_render.RenderRecords.test_event_and_file_hashes`, `test_l2_report.ReportShapes.test_ac29_report_rows`, `test_l2_secrets.CanaryOutputs.test_ac16_no_canary_in_outputs`, `test_report_customer_dynamic.CustomerDynamicReport.test_ld76_report_lines`, `test_report_html.Customer.test_customer_version`
  - `test_report_render.RenderTable.test_ac29_rows`: 行 ac29r-003: 顧客の display の提出前の確認（FT-L・記入の案内・FT-W）と、詳細のヘッダの記入欄
  - `test_report_render.RenderRecords.test_event_and_file_hashes`: B28 が台帳を変えず、3 ファイルの SHA-256 を実行記録に残すこと
  - `test_l2_report.ReportShapes.test_ac29_report_rows`: 顧客の資産の fixture の報告書のファイル（L2）
  - `test_l2_secrets.CanaryOutputs.test_ac16_no_canary_in_outputs`: 報告書を含む全出力にカナリアが出ない（L2）
  - `test_report_customer_dynamic.CustomerDynamicReport.test_ld76_report_lines`: 顧客の資産の報告書の「留意事項」と「診断していない範囲と制約」の「顧客の環境への動的確認（動いている環境に要求を送る確認）は、この診断では行いません。」と 3 要素
  - `test_report_html.Customer.test_customer_version`: 顧客に渡す HTML に、顧客名と承諾の文書があり、提出前の確認（FT-L）と FT-W が無いこと
- 補足: 試験はスクリプトの側（報告書と封筒の中身）を確かめる。本スキルの振る舞いはこのケースで確かめる
