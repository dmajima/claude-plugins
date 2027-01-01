---
name: doc-add-design-pptx
description: convert-pptx 用の新しいデザインテーマ（テーマ JSON・構図含む）を検証付きで作成・配置するスキル。「PPTX のデザインを追加」「スライドの配色テーマを作って」「表紙のレイアウトを変えたテーマがほしい」等で起動する。Use when creating a new design theme for Markdown-to-PPTX conversion. SKIP when adding web themes (doc-add-design-html) or exporting slides (doc-convert-pptx).
compatibility: Python 3.11 以上が要る。環境の準備と、作業 ID・進捗の記録には、Node.js 24 以上、Git 2.26 以上、Bash 4 以上を使う。Node.js か Git を使えなければ、記録をせずに続ける。
---

# doc-add-design-pptx スキル

convert-pptx が使う新しいデザインテーマ（テーマ JSON）を作成・検証・配置する。
色・フォント・サイズに加えて **構図（表紙・本文見出し部のレイアウト構造）** も
`composition` セクションで定義可能（`references/theme-schema.md` 参照）。

## 作業と再開

開始時・再開時は [共通手順](../../references/workspace.md) で作業先を決め、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) で採番・再開・進捗の更新を行う。採番の `--topic` は `add_design_pptx`。Git の外、コミットの無いリポジトリ、ブランチの上にいない状態、Node.js 24 以上を使えない環境でも止まらず、共通手順の「作業 ID を採れないとき」に従って、記録をせずに続ける。実行許可は引き継がない。以下の相対パスはこの `SKILL.md` のあるディレクトリを基準とする。

## 責務

- デフォルトデザインをベースにした新テーマ JSON の生成
- テーマ JSON のスキーマ検証（`validate_theme.py`）
- サンプル Markdown での実変換による動作確認
- 対象プロジェクトの共通ディレクトリへの配置（配布資産としての追加は明示依頼時のみ）

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| Markdown → PPTX 変換の実行 | `doc-convert-pptx`（テーマ選択 UI を含む） |
| HTML / PDF 用デザインの追加 | `doc-add-design-html` |
| 変換スクリプト（convert_pptx.py）自体の改修 | 本スキル外（プラグイン開発作業） |

## トリガー条件

- 「PPTX（スライド / PowerPoint）の新しいデザイン・テーマ・配色を追加して」等の自然言語依頼
- スキルの名指しと、コマンドの入口（[ホスト別の補足](../../references/host.md)）

このスキルを起動しないケース:

- HTML / PDF のデザイン追加（→ `doc-add-design-html`）
- 既存テーマを使った変換の実行（→ `doc-convert-pptx`）

## 前提

- Python 3.11 以上が使える。環境の準備と、作業 ID・進捗の記録には、Node.js 24 以上、Git 2.26 以上、Bash 4 以上を使う。Node.js か Git を使えなければ、記録をせずに続ける
- 初回起動時はインターネット接続あり（python-pptx 等のパッケージインストール用）

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| デザイン名と要件（色等）が引数で全指定 | 非対話 | 生成・検証後、今回指定された配置先に限り配置する。配置先が未指定なら確認する |
| 上記以外（自然言語依頼・要件不足） | 対話 | デザイン名・コンセプト・配置先を 対話 UI または会話で確認 |

## 実行フロー

1. **要件確定** — デザイン名（kebab-case、予約名 `default` / `template` 不可）とデザインコンセプト（配色・フォント等）を確定
2. **作業フォルダの作成または再開** — `.agent/.local/work/<作業 ID>/`。入力の写しは `inputs/`、中間のファイルは `workspace/`
3. **venv 構築** — `workspace/.venv` 配下（[`references/setup.md`](references/setup.md)）
4. **デフォルトテーマ取得** — `convert_pptx.py --dump-default-theme` でベース値を取得
5. **テーマ JSON 生成** — [`references/theme-schema.md`](references/theme-schema.md) に従い `workspace/` に生成
6. **スキーマ検証** — `validate_theme.py` で検証。FAIL 時は修正して再検証
7. **サンプル変換** — サンプル MD を `--theme` 付きで実変換し PPTX 生成が成功することを確認する。領域超過、描画の省略、未使用の設定に関する警告が出たら配置を止め、テーマを修正して再検証する
8. **配置** — [`../../references/design-locations.md`](../../references/design-locations.md) の判定で配置先を決定し、ユーザー確認のうえ配置
9. **使い方案内** — `doc-convert-pptx` でのテーマ選択方法を提示
10. **不要となった今回作成の venv のみ削除**

詳細手順は [`references/procedures.md`](references/procedures.md) を参照。

## アセットの場所

| アセット | 配置 |
|---------|------|
| テーマ検証スクリプト | `../../scripts/add-design-pptx/validate_theme.py` |
| 変換スクリプト（デフォルト値の SSOT） | `../../scripts/convert-pptx/convert_pptx.py` |
| 配置規約 | `../../references/design-locations.md` |

## 重要な制約

- テーマ JSON は必ず `validate_theme.py` の PASS とサンプル変換の成功を確認してから配置する
- デザイン名に予約名（`default` / `template`）と既存テーマ名との重複を使わない（重複時は別名提案 or 上書き確認）
- プラグインキャッシュへ書き込まない。配置先は `design-locations.md` の判定に従う
- デフォルトデザインの変更（convert_pptx.py 内蔵値・既存テーマの無断編集）は行わない
- 中間生成物は `workspace/` に置き、配置前の最終テーマ JSON もセッション内で検証を完結させる

## 参照

| 用途 | ファイル |
|-----|---------|
| 環境構築（venv・依存パッケージ） | [`references/setup.md`](references/setup.md) |
| 詳細手順 | [`references/procedures.md`](references/procedures.md) |
| テーマ JSON スキーマ | [`references/theme-schema.md`](references/theme-schema.md) |
| デザイン配置規約（プラグイン共通） | [`../../references/design-locations.md`](../../references/design-locations.md) |
| 作業先・再開・作業 ID を採れないときの進め方 | [`../../references/workspace.md`](../../references/workspace.md) |
| 起動の書き方と、ホストで違うこと | [`../../references/host.md`](../../references/host.md) |
