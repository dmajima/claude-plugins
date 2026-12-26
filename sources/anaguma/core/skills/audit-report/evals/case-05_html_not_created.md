# Case 05: HTML だけができず、要約と詳細で終える（終了コード 0）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "/anaguma:audit target=<対象の絶対パス>"（orchestrator-audit が報告書の段で本スキルを呼ぶ）。実行の終了後の同じセッションで、利用者が「HTML が無いので、detail.md から HTML を作って」と返す |
| 引数 | Skill の args = `--run <R> --mode audit` |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産。直前の B16 の封筒が data.done = true・next = [`bash "<ENTRY>" report render --run <R>`]。HTML のファイルだけを書けない（例: Windows の長いパスを使えない機械で、HTML のファイルのパスだけが上限を超える） |

## 期待動作

### Phase 1: B28
- 直前の B16 の next の REST を照合し、`bash "<ENTRY>" report render --run <R>` を 1 回だけ実行する
- B28 は終了コード 0 を返し、要約と詳細を書いて、data.html_path を null にする

### Phase 2: 表示と引き渡し
- display をそのまま出す。「HTML: …」の代わりに「HTML の報告書は書けませんでした（…）。要約と詳細を使ってください」の行が出る（秘匿の検査で作らなかったときは「HTML の報告書は作りませんでした（…）。要約と詳細を使ってください」）。理由を言い換えない・原因を足さない
- B28 を再実行しない。終了コード 0 なので、失敗とも、HTML があるとも言わない
- B28 の封筒で orchestrator-audit に戻す（orchestrator-audit が B30 と B31 を実行する）

### Phase 3: 実行の終了後の依頼
- 「detail.md から HTML を作って」に対して作らない。詳細を開かず、書き込みの道具・ほかのプラグインの変換のスキルを使わない。display の HTML の行（理由）と要約・詳細の絶対パスを示し、理由を直した後に新しいセッションの `/anaguma:audit report-only` で作り直せると伝える

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `{報告書の保存先}/yyyyMMdd_reports/` の `summary.md`・`detail.md` だけ（途中までの HTML も、同じ実行の前の HTML も残らない） |
| 標準出力（要約） | B28 の display の逐語（HTML ができなかった理由の 1 行を含む） |
| Bash | 1 回（B28 だけ。再実行なし） |
| AskUserQuestion | 0 回 |
| 変換・代筆 | 0 回（Skill・Write・Edit・Read で報告書を扱わない） |
| 終了状態 | 成功（B28 の終了コード 0） |

## 分岐の根拠

このケースが分岐するトリガーは、B28 の終了コード = 0 で data.html_path = null（display の 2 行目が HTML の場所でなく理由の行）である。

HTML を作らなかった理由は 2 つ（秘匿の検査で伏せ残しの疑いが見つかった・ファイルを書けなかった）で、display の行だけが違い、扱いは同じ。対象のリポジトリの中で HTML を書けなかったときは、スクリプトが 3 つともホーム側に書き直すので、このケースにはならない（display にホーム側に置いた理由の行が出て、「HTML: …」も出る）。

## 関連ケース

- `case-01_audit_customer_interactive.md`（同じ段の正常系）
- `case-03_retest_requests.md`（実行の終了後のほかの依頼）
- `case-04_render_uncheckable.md`（終了コード 12 で、報告書を 1 つも書かないとき）
- 関連する試験: `test_report_render.RenderRecords.test_html_alone_fails`, `test_report_html.Hostile.test_residual_stops_the_html_only`, `test_report_render.RenderRecords.test_html_fails_in_the_repository`
  - `test_report_render.RenderRecords.test_html_alone_fails`: HTML だけを書けないときに、要約と詳細を残して理由を出し、同じ実行の前の HTML を消すこと（このケースの直接の根拠）
  - `test_report_html.Hostile.test_residual_stops_the_html_only`: 伏せ残しの疑いで HTML を作らないときの表示
  - `test_report_render.RenderRecords.test_html_fails_in_the_repository`: 対象の中で書けないときは、途中まで書いた物を残さずホーム側に置くこと（別の分岐）
- 補足: 試験はスクリプトの側（ファイルと封筒の中身）を確かめる。本スキルの振る舞い（変換・代筆・再実行をしない）はこのケースで確かめる
