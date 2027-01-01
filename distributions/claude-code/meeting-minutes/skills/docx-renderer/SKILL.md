---
name: docx-renderer
description: "構造化された議事録 JSON から Word 用テンプレートを使って DOCX を指定された作業先に生成する。「議事録をWordで出力」「議事録をdocxに変換」「Word版の議事録を作って」で使う。Use when rendering structured meeting minutes as Word. SKIP when creating Markdown (md-renderer)."
compatibility: Python 3.11 以上（python-docx）と、その環境を準備する Node.js 24 以上、Bash 4 以上が要る。作業 ID と進捗の記録には、Git 2.26 以上も使う。記録できない場所では、残さずに続ける。
trigger:
  - "議事録の docx / Word 出力を依頼された場合"
  - "minutes-composer の出力後に Word で出して 等の依頼"
---

# Docx Renderer

構造化議事録データ（JSON）を docx（Word）ファイルに変換するスキル。

## 作業と再開

[共通手順](../../references/work.md)で対象と作業フォルダを確認し、採番・再開・進捗の更新は[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)で行う。続きの依頼では、指定された同じ作業 ID を使い、実行許可は引き継がない。作業 ID を採れないときは、共通手順の[別の進め方](../../references/work.md#作業-id-を採れないとき)に従う。新しい作業なら、止めずに続ける。

## 責務

- minutes.json を読み込み、スタイル定義済みの Word テンプレートに流し込んで議事録 docx を生成する
- python-docx ライブラリを使用し、同梱の docx テンプレートに構造データを流し込む

## 責務外

- 議事録の構造化（minutes-composer が担当）
- データ取得（connector:ailead / transcript-converter が担当）

## トリガー条件

- minutes-composer による構造データ作成が完了し、docx 出力が必要な場合
- 議事録の Word 出力を依頼された場合

## 前提

- minutes-composer が出力した `minutes.json` がセッション作業領域の `workspace/` に存在すること
- python-docx パッケージが venv にインストール済みであること

## 重要な制約

- 議事録を Word 形式で配布・保管する業務要件に対応する。テンプレートベースでスタイルを統一する
- python-docx ハング対策として `run_docx_via_job.sh` ラッパー経由で起動する

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| workspace/minutes.json が存在 | 非対話 | 個別起動でも[独立査読後の出力条件](../../references/work.md#独立査読後の出力条件)を確認し、現行版の指摘が解消済みの場合だけ docx を生成 |
| minutes.json 不在 | 対話 | minutes-composer の実行を提案 |

## 概要

`minutes-composer` が生成した `minutes.json` を入力として、
`python-docx` ライブラリで議事録 Word ファイルを生成する。
スタイル定義済みのテンプレート（`.docx`）をベースとするため、
フォント・見出し・表のスタイルが統一される。

## 実行フロー

1. `minutes.json` をセッション作業領域の `workspace/` から読み込む
2. テンプレート `assets/template/minutes-template.docx` を読み込む
3. 以下のラッパーから `scripts/output/generate_docx.py` を実行する
4. 生成された `minutes.docx` をセッション直下に配置する

## 入力

| ファイル | 形式 | 説明 |
|---------|------|------|
| `workspace/minutes.json` | JSON | minutes-composer が出力した構造化議事録データ |

## 出力

| ファイル | 形式 | 説明 |
|---------|------|------|
| `minutes.docx` | docx | 完成した議事録 Word ファイル |

## テンプレートのスタイル定義

同梱テンプレート `assets/template/minutes-template.docx` に定義済みのスタイル:

| スタイル名 | 用途 | フォント/サイズ |
|-----------|------|--------------|
| Title | 会議タイトル | Meiryo / 18pt |
| Heading 1 | セクション見出し（議事内容・決定事項等） | Meiryo / 14pt |
| Heading 2 | 議題見出し | Meiryo / 12pt |
| Normal | 本文 | Meiryo / 10.5pt |
| List Bullet | 箇条書き | Meiryo / 10.5pt |
| Table Grid | 表 | Meiryo / 9pt |

## Python スクリプト

```bash
bash "$PLUGIN/scripts/output/run_docx_via_job.sh" \
  --python-exe "$PY" --script-path "$SKILL_DIR/scripts/output/generate_docx.py" \
  --input-json "$SESSION_DIR/workspace/minutes.json" \
  --template-path "$SKILL_DIR/assets/template/minutes-template.docx" \
  --output-docx "$SESSION_DIR/minutes.docx"
```
## 依存

| パッケージ | 用途 |
|-----------|------|
| `python-docx` | Word ファイル生成 |

版は、プラグイン共有の[依存の一覧](../../scripts/setup/requirements.txt)で固定している。

## 参照

| 用途 | ファイル |
|-----|---------|
| 環境構築 | [`references/setup.md`](references/setup.md) |
| 生成手順 | [`references/procedures.md`](references/procedures.md) |
| docx テンプレート | [`assets/template/minutes-template.docx`](assets/template/minutes-template.docx) |
| JSON スキーマ | `../minutes-composer/references/schema/minutes-schema.md` |
