# doc-convert-pdf evals

`doc-convert-pdf` スキルの動作分岐ごとの期待挙動ケース集。

## ケース一覧

| ファイル | 対象分岐 |
|---------|---------|
| [case-01_basic_a4.md](case-01_basic_a4.md) | 標準変換（A4 縦・背景印刷あり） |
| [case-02_landscape.md](case-02_landscape.md) | `--landscape` 指定 |
| [case-03_no_background.md](case-03_no_background.md) | `--no-background` 指定 |
| [case-04_input_not_found.md](case-04_input_not_found.md) | 入力 MD が存在しない |
| [case-05_playwright_not_installed.md](case-05_playwright_not_installed.md) | Playwright/Chromium 未インストール |
| [case-06_convert_html_resolution_order.md](case-06_convert_html_resolution_order.md) | convert-html スクリプトの解決順序 |
| [case-07_trigger_md_to_pdf.md](case-07_trigger_md_to_pdf.md) | トリガー: Markdown→PDF 変換の基本依頼（対話モード） |
| [case-08_trigger_design_doc_pdf.md](case-08_trigger_design_doc_pdf.md) | トリガー: 設計書 PDF 化の自然言語依頼（対話モード） |
| [case-09_trigger_report_pdf_output.md](case-09_trigger_report_pdf_output.md) | トリガー: 資料 PDF 出力の自然言語依頼（対話モード） |
| [case-10_noninteractive_landscape.md](case-10_noninteractive_landscape.md) | 横向き指定によるカスタムモード（`--landscape` 適用） |
| [case-11](case-11_resolve_bundled_html.md) | 明示指定なしで同梱変換を選ぶ |
| [case-12](case-12_invalid_override_html.md) | 不正な明示パスを除外する |
| [case-13](case-13_missing_html_script.md) | HTML 変換が見つからない |
| [case-14](case-14_override_directory_html.md) | 明示先がディレクトリの場合 |
| [case-15](case-15_offline_default.md) | Mermaid の既定動作 |
| [case-16](case-16_mermaid_consent.md) | 図の送信先と内容を今回だけ許可 |
| [case-17_added_design.md](case-17_added_design.md) | 追加デザイン選択 |
| [case-18_delegated.md](case-18_delegated.md) | 委譲による非対話変換 |
| [case-19_delegated_design.md](case-19_delegated_design.md) | 委譲でデザインを指定 |

## 実行確認方法

[共通手順](../../../references/workspace.md)に従い、`PLUGIN` と `PY` を設定する。

```bash
"$PY" "$PLUGIN/references/scripts/convert-pdf/convert_pdf.py" <ケースの入力> <出力> [オプション]
```

## デモ実行スクリプト

[`demo.sh`](demo.sh) は PDF 生成の主要経路（デフォルト / `--css-template` パススルー / エラー系）を
Chromium 実機で確認する再現スクリプト（要 `playwright install chromium`）。
実行方法はスクリプト冒頭のコメントを参照。
