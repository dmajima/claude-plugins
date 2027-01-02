---
name: md-renderer
description: "確認済みの構造化議事録 JSON から見出しと項目を整理し、作業先に Markdown ファイルを出力する。「議事録をMarkdownで出力」「議事録をMDに変換」「テキスト版議事録を作って」で使う。Use when rendering meeting minutes as Markdown. SKIP when creating Word documents (docx-renderer)."
compatibility: Python 3.11 以上（標準ライブラリだけ）が要る。作業 ID と進捗の記録、Python の環境の準備に、Node.js 24 以上・Git 2.26 以上・Bash 4 以上を使う。使えなければ、記録を残さずに続ける。
trigger:
  - "議事録の md / Markdown 出力を依頼された場合"
  - "minutes-composer の出力後に Markdown で出して 等の依頼"
---

# Md Renderer

構造化議事録データ（JSON）を Markdown ファイルに変換するスキル。

## 作業と再開

[共通手順](../../references/work.md)で対象と作業フォルダを確認し、採番・再開・進捗の更新は[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)で行う。続きの依頼では、指定された同じ作業 ID を使い、実行許可は引き継がない。作業 ID を採れないときは、共通手順の[別の進め方](../../references/work.md#作業-id-を採れないとき)に従う。新しい作業なら、止めずに続ける。

## 責務

- minutes.json を読み込み、議事録テンプレートに従った Markdown ファイルを生成する
- Python スクリプトでテンプレート準拠の一貫したフォーマットを保証する

## 責務外

- 議事録の構造化（minutes-composer が担当）
- データ取得（connector:ailead / transcript-converter が担当）

## トリガー条件

- minutes-composer による構造データ作成が完了し、Markdown 出力が必要な場合
- 議事録の Markdown 出力を依頼された場合

## 前提

- minutes-composer が出力した `minutes.json` がセッション作業領域の `workspace/` に存在すること

## 重要な制約

- docx-renderer と同様、minutes.json を入力とした変換に特化する。議事録の構造化は行わない

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| workspace/minutes.json が存在 | 非対話 | 外部入力または独立査読を依頼された場合は、個別起動でも[独立査読後の出力条件](../../references/work.md#独立査読後の出力条件)を確認する。ローカル入力では下記の共通経路を使う |
| minutes.json 不在 | 対話 | minutes-composer の実行を提案 |

## 概要

`minutes-composer` が生成した `minutes.json` を入力として、
Python スクリプトで議事録 Markdown ファイルを生成する。
`minutes-composer/references/template/minutes-template.md` と同一のフォーマットで出力する。

## 実行フロー

ローカルの VTT・SRT・TXT から Markdown を作成・再開する場合は[共通の突合手順](../../references/local-minutes.md)に従う。以下の個別処理は、[作業 ID を採れないとき](../../references/work.md#作業-id-を採れないとき)を除いて、共通経路の代替には使わない。

1. `minutes.json` をセッション作業領域の `workspace/` から読み込み、外部入力では同じ作業の取得記録・4ファイルと独立査読の結果を照合する
2. [環境構築](references/setup.md)に従い、外部取得後の生成・再開では `PY` を `workspace/meeting-minutes/workspace/.venv` の Python に設定し、`scripts/output/generate_md.py` を実行する
3. 生成された `minutes.md` をセッション直下に配置する

## 入力

| ファイル | 形式 | 説明 |
|---------|------|------|
| `workspace/minutes.json` | JSON | minutes-composer が出力した構造化議事録データ |

## 出力

| ファイル | 形式 | 説明 |
|---------|------|------|
| `minutes.md` | Markdown | 完成した議事録 Markdown ファイル |

## Python スクリプト

```bash
"$PY" -B \
  "$SKILL_DIR/scripts/output/generate_md.py" \
  --input "$SESSION_DIR/workspace/minutes.json" \
  --output "$SESSION_DIR/minutes.md"
```
## 参照

| 用途 | ファイル |
|-----|---------|
| 環境構築 | [`references/setup.md`](references/setup.md) |
| 生成手順 | [`references/procedures.md`](references/procedures.md) |
| Markdown テンプレート（参考） | `../minutes-composer/references/template/minutes-template.md` |
| JSON スキーマ | `../minutes-composer/references/schema/minutes-schema.md` |
