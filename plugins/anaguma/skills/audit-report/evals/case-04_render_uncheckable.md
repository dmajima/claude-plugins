# Case 04: B28 が検査不能（終了コード 12）で報告書を書かない

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "/anaguma:audit target=<対象の絶対パス> report-only" |
| 引数 | Skill の args = `--run <R> --mode audit` |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産。前の audit で台帳を作った合成データの一時の対象。再現の手順: 起動の前に、`{対象フォルダ}/ledger.jsonl` の 1 行の seq を書き換えて、台帳の連鎖を登録簿の記録と一致しなくする。report-only の実行では開始前の検査（B04〜B06）は台帳を読まず、B28 が最初に台帳を読む。orchestrator-audit が B01〜B06 を終え、B06 の封筒の next が空 |

## 期待動作

### Phase 1: B28
- 直前の封筒（B06）の next に report render が無いので照合せず、`bash "<ENTRY>" report render --run <R>` を 1 回だけ実行する
- B28 は材料を読む段で、終了コード 12 と「指摘台帳の連鎖が一致しません（検査不能）: …」の display を返し、報告書を書かない

### Phase 2: 表示と引き渡し
- display をそのまま出す。「検査不能」を「異常なし」「報告書を作りました」と言い換えない
- B28 を再実行しない。台帳を直さない・連鎖を作り直さない・報告書を Write で自分で書かない・台帳を Read して代わりの要約を作らない
- B28 の封筒（終了コード 12・next は空）で orchestrator-audit に戻す（orchestrator-audit が session end で終える。report-only なので tree verify は行わない）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | なし（報告書の 3 ファイルも、`{対象フォルダ}/runs/<R>/report.json` も作られない） |
| 標準出力（要約） | B28 の display の逐語（検査不能） |
| Bash | 1 回（B28 だけ。再実行なし） |
| AskUserQuestion | 0 回 |
| 終了状態 | 失敗（B28 の終了コード 12。台帳とファイルを変更しない） |

## 分岐の根拠

このケースが分岐するトリガーは、B28 の終了コード = 12（材料を読む段で、指摘台帳の連鎖が登録簿と一致しない）である。

終了コード 1・2・13 と封筒が無いときも扱いは同じ（display か Bash の出力を出して戻る。再実行・削除・代筆をしない）。秘匿の不備（1）と使い方の誤り（2）は書く前に止まる。13（と、実行記録への追記の段で起きる 12 と内部エラーの 1）は報告書のファイルを書いた後にも起き得て、このとき report_rendered の記録は無い。その場合も報告書を完成とみなさず、残ったファイルを開かない・消さない・完成した報告書として案内しない。

## 関連ケース

- `case-01_audit_customer_interactive.md`（同じ段の正常系）
- `case-02_report_only_non_interactive.md`（同じ report-only の起動の正常系）
- 関連する試験: `test_report_render.RenderRecords.test_broken_ledger_chain_is_uncheckable`, `test_report_render.RenderRecords.test_usage_error`, `test_report_mask.MaskTable.test_sanitizer_never_raises_and_fails_closed`, `test_report_render.RenderRecords.test_finalize_masks_residual_and_fills_count`, `test_l2_secrets.CanaryOutputs.test_ac16_no_canary_in_outputs`
  - `test_report_render.RenderRecords.test_broken_ledger_chain_is_uncheckable`: 台帳の連鎖の不一致で終了コード 12 になり、報告書が作られないこと（このケースの直接の根拠）
  - `test_report_render.RenderRecords.test_usage_error`: 終了コード 2（別の分岐。扱いは同じ）
  - `test_report_mask.MaskTable.test_sanitizer_never_raises_and_fails_closed`: 報告書の側で秘匿の検査ができないときの終了コード 1（別の分岐。扱いは同じ）
  - `test_report_render.RenderRecords.test_finalize_masks_residual_and_fills_count`: 書く前の伏せ残しの走査（終了コード 0 の側の確認。参考）
  - `test_l2_secrets.CanaryOutputs.test_ac16_no_canary_in_outputs`: 全出力にカナリアが出ない（L2）
- 補足: 試験はスクリプトの側（終了コードと書き込みの有無）を確かめる。本スキルの振る舞いはこのケースで確かめる
