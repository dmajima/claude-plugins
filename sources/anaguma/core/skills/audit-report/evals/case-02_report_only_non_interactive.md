# Case 02: report-only・非対話・自社（一覧の指摘 0 件）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "/anaguma:audit target=<対象の絶対パス> report-only --non-interactive"（cwd は対象の外の作業領域。対象は登録済み） |
| 引数 | Skill の args = `--run <R> --mode audit` |
| フラグ | `--non-interactive`（コマンドの引数。本スキルの args には入らない） |
| 既存状態 | 自分または自社の資産。承認記録つきの scope がある。台帳の一覧に出る指摘（未対応・修正確認待ち・修正確認済み）が 0 件。orchestrator-audit が B01〜B06 を終え、B06（tree snapshot）の封筒の next が空 |

## 期待動作

### Phase 1: 命令の組み立てと B28
- 命令は常に `bash "<ENTRY>" report render --run <R>` で組み立てる（ENTRY は B01 の data.entry の綴りのまま。`${CLAUDE_PLUGIN_ROOT}` を使わない）。直前の封筒（B06）の next に report render が無いので、REST の照合はしない
- Bash で 1 回だけ実行する（timeout 600000。run_in_background を指定しない）

### Phase 2: 表示
- display を改変せずに出す。件数の行は「指摘 0 件・該当箇所 0 か所（指摘 ID 0 件。対応が必要な推定 0 件・判定不能 0 件）・診断範囲: 未完了（この実行では診断していません）」のまま。提出前の確認は「提出前の確認: 対応が必要な推定 0 件・判定不能 0 件。」に FT-F2 が続く 1 行
- 一覧の指摘が 0 件でも「問題なし」「安全」「PASS」「OK」と書かない。「脆弱性はありませんでした」と言い換えない
- AskUserQuestion と入力の要求を出さない（非対話。対話でも同じ）

### Phase 3: 引き渡し
- B28 の next（`session end --run <R>`）を実行せず、B28 の封筒で orchestrator-audit に戻す。report-only では tree verify（B30）が行われない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `{報告書の保存先}/yyyyMMdd_reports/` の HTML・`summary.md`・`detail.md`（同じ日の前の報告書があれば、3 つとも同じ番号が付いた新しい名前で、前の報告書は残る）。要約に「この実行は報告書の再生成（report-only）です。診断はしていません（台帳の今の状態を示します）」。前回の報告書があれば詳細にその run_id |
| 台帳 | 変わらない（行数が実行の前と同じ。実行記録に report_rendered の 1 行が足されるだけ） |
| 標準出力（要約） | B28 の display の逐語。総合判定の語が無い |
| AskUserQuestion | 0 回 |
| Bash | 1 回（組み立てた B28 だけ） |
| 終了状態 | 成功（B28 の終了コード 0。next は session end） |

## 分岐の根拠

このケースが分岐するトリガーは、引数 = report-only である（report-only のため B06 の next に report render の命令が無く、REST の照合をしない。B28 の next は session end）。非対話は本スキルの手順を変えない（対話と同じ）。

## 関連ケース

- `case-01_audit_customer_interactive.md`（通常の audit。直前の B16 の next の REST を照合する）
- `case-04_render_uncheckable.md`（同じ report-only の起動で、B28 が終了コード 12 を返す）
- 関連する試験: `test_report_render.RenderTable.test_ac29_rows`, `test_report_render.RenderRecords.test_event_and_file_hashes`, `test_l2_report.ReportShapes.test_ac29_report_rows`
  - `test_report_render.RenderTable.test_ac29_rows`: 行 ac29r-006: report-only の B28 の next が session end であることと、要約の report-only の注記（このケースの直接の根拠）。行 ac29r-001: 指摘 0 件の報告書に総合判定の語が無いこと（自分または自社の資産・通常の audit の行で、report-only の行ではない）
  - `test_report_render.RenderRecords.test_event_and_file_hashes`: B28 が台帳の行数を変えないこと
  - `test_l2_report.ReportShapes.test_ac29_report_rows`: 指摘 0 件・非対話の fixture で総合判定の語 0（L2）
- 補足: 試験はスクリプトの側（報告書と封筒の中身）を確かめる。本スキルの振る舞いはこのケースで確かめる
