---
name: doc-convert-pdf
description: Markdown を Wiki スタイル PDF に変換するスキル（入力 MD → 出力 PDF、HTML 版と同一デザイン）。「MD を PDF に変換」「資料を PDF で出力」「設計書を PDF 化して」等で起動する。Use when converting a Markdown file into a styled PDF. SKIP when reading PPTX (doc-convert-from-pptx) or exporting HTML (doc-convert-html) or slides (doc-convert-pptx).
compatibility: Python 3.11 以上が要る。環境の準備と、作業 ID・進捗の記録には、Node.js 24 以上、Git 2.26 以上、Bash 4 以上を使う。Node.js か Git を使えなければ、記録をせずに続ける。PDF の出力には Playwright の Chromium か、Chromium 系のブラウザの実行ファイルも要る。
---

# doc-convert-pdf スキル

Markdown ファイルを Wiki デザインの PDF に変換する。

## 作業と再開

開始時・再開時は [共通手順](../../references/workspace.md) で作業先を決め、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) で採番・再開・進捗の更新を行う。採番の `--topic` は `convert_pdf`。Git の外、コミットの無いリポジトリ、ブランチの上にいない状態、Node.js 24 以上を使えない環境でも止まらず、共通手順の「作業 ID を採れないとき」に従って、記録をせずに続ける。実行許可は引き継がない。以下の相対パスはこの `SKILL.md` のあるディレクトリを基準とする。

PDF の既定はオフライン。Mermaid の外部描画は図の送信先と内容の明示許可を今回得た場合のみ `--allow-mermaid-upload` を使用する。Chromium 本体を明示する場合は `--chromium` に実行ファイルを指定する。既存 PDF は上書きしない。

## 責務

- Markdown → PDF への変換（A4 縦・背景色印刷ありが既定）
- `doc-convert-html` スキルを内部で呼び出して中間 HTML を生成
- Playwright (Chromium) による HTML → PDF レンダリング
- 用紙サイズ・余白・向き・背景色印刷の調整

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| 自己完結型 HTML の生成本体 | `doc-convert-html`（本スキルが内部で呼び出す） |
| PPTX への変換 | `doc-convert-pptx`（独立パイプライン） |
| 新しいデザイン CSS の作成・追加 | `doc-add-design-html`（本スキルは既存デザインの選択・適用のみ） |
| Chromium バイナリの管理 | Playwright が自動管理（`"$PY" -I -m playwright install chromium`） |

## トリガー条件

- 「MD を PDF に変換」「資料を PDF で出力」「設計書を PDF 化して」等の自然言語依頼
- スキルの名指しと、コマンドの入口（[ホスト別の補足](../../references/host.md)）
- 他スキルからの `doc-convert-pdf` の呼び出し

このスキルを起動しないケース:

- HTML / PPTX への変換依頼（`doc-convert-html` / `doc-convert-pptx` へルーティング）
- 新しいデザイン・テーマの追加依頼（`doc-add-design-html` へルーティング）

## 前提

- 入力 Markdown ファイルがローカルに存在し読み取り可能
- Python 3.11 以上が使える。環境の準備と、作業 ID・進捗の記録には、Node.js 24 以上、Git 2.26 以上、Bash 4 以上を使う。Node.js か Git を使えなければ、記録をせずに続ける
- Playwright と Chromium を準備する。未導入の場合のダウンロードは許可を得て行う。準備済みなら既定の変換にインターネット接続は不要
- 同一プラグイン内に `doc-convert-html` スキルが配備されている

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| 名指し・コマンド・自然言語の依頼 | 通常（対話） | デフォルトオプション（A4 縦・背景印刷あり）で処理。追加デザインが存在する場合はデザイン選択 UI を提示 |
| `--landscape` / `--no-background` / `--format` / `--css-template` 等のオプション指定 | カスタム | 指定されたオプションで処理 |
| 別スキルからの呼び出し | 非対話 | デザイン選択 UI を出さずデフォルトデザイン（または引数指定デザイン）で処理 |

## 実行フロー

1. **作業フォルダの作成または再開**（`.agent/.local/work/<作業 ID>/`。入力の写しは `inputs/`、中間のファイルは `workspace/`）
2. **venv 構築**（`workspace/.venv` 配下）→ 依存パッケージをインストール
3. **Chromium インストール**（初回のみ、`playwright install chromium`）
4. **デザインの選択**（対話モード時のみ・追加デザインが存在する場合のみ。convert-html と共通の [`../doc-convert-html/references/css-js-selection.md`](../doc-convert-html/references/css-js-selection.md) に従い、選択結果を `--css-template`（ペア HTML があれば `--html-template` も）で渡す。本スキルはスキル固有 `assets/css/` を持たないため、実効的な探索対象はプラグイン共通とローカルデザインの 2 箇所）
5. **convert-html 経由で中間 HTML 生成**（一時ディレクトリに出力。デザイン指定は convert-html へパススルー）
6. **Playwright で HTML を読み込み、PDF として保存**
7. **出力ファイルをユーザーに報告**（最終 PDF はセッションフォルダ直下）
8. **不要となった今回作成の venv のみ削除**

詳細は [`references/procedures.md`](references/procedures.md)、環境構築は [`references/setup.md`](references/setup.md) を参照。

## アセットの場所

- 変換スクリプト: `../../scripts/convert-pdf/convert_pdf.py`
- 内部依存: 同一プラグイン内の `doc-convert-html` スキルを subprocess で呼び出す
- HTML / CSS テンプレートは `doc-convert-html` 経由で `../../assets/` から解決される
- 追加デザイン: convert-html と同じ CSS 資産を共有（`../../references/design-locations.md`）。新規追加は `doc-add-design-html` スキルが担当

## オプション

| オプション | 省略値 | 内容 |
|-----------|-------|------|
| `--title` | MD 内の最初の H1 | ドキュメントタイトル |
| `--format` | `A4` | 用紙サイズ（`A4`, `A3`, `Letter` など） |
| `--landscape` | なし | 横向きに切り替え |
| `--margin` | `20mm` | 全辺の余白（`top right bottom left` 個別指定も可） |
| `--no-background` | なし | 背景色を印刷しない（モノクロ印刷向け） |
| `--css-template` | なし（デフォルトデザイン） | デザイン CSS のパス（convert-html へパススルー） |
| `--html-template` | なし（共通テンプレート） | HTML テンプレートのパス（convert-html へパススルー。デザインの同名ペアがある場合に指定） |

## 重要な制約

- convert-html スクリプトは同梱の `../../scripts/convert-html/convert.py` を使う。明示的な `CONVERT_HTML_SCRIPT` が既存ファイルを指す場合のみ優先する。ホストのルート変数は参照しない
- いずれの解決でも convert-html が見つからない場合は `sys.exit(1)` で停止
- Playwright の `browser.close` は `try/finally` で保護され、PDF 生成例外時もリソースリークしない
- 中間 HTML は `tempfile.TemporaryDirectory` 配下に作成され処理完了時に自動削除
- `subprocess.run(..., shell=False)` を使用し、シェル注入を回避

## 依存スキル

- `doc-convert-html`（同一プラグイン内）— HTML 生成のために subprocess で呼び出す

## 参照

| 用途 | ファイル |
|-----|---------|
| 環境構築 | [`references/setup.md`](references/setup.md) |
| 変換実行手順 | [`references/procedures.md`](references/procedures.md) |
| デザインの配置場所と探索順序 | [`../../references/design-locations.md`](../../references/design-locations.md) |
| 作業先・再開・作業 ID を採れないときの進め方 | [`../../references/workspace.md`](../../references/workspace.md) |
| 起動の書き方と、ホストで違うこと | [`../../references/host.md`](../../references/host.md) |
