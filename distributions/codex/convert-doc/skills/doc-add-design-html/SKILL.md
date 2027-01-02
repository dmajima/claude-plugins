---
name: doc-add-design-html
description: convert-html / convert-pdf 用の新しいデザイン CSS を契約検証（JS 動作保証）付きで作成・配置するスキル。「HTML のデザインを追加」「新しい CSS テーマを作って」「資料の見た目を変えるデザイン追加」等で起動する。Use when creating a new design CSS for Markdown-to-HTML/PDF output. SKIP when adding slide themes (doc-add-design-pptx) or converting (doc-convert-html, doc-convert-pdf).
compatibility: Python 3.11 以上が要る。環境の準備と、作業 ID・進捗の記録には、Node.js 24 以上、Git 2.26 以上、Bash 4 以上を使う。Node.js か Git を使えなければ、記録をせずに続ける。
---

# doc-add-design-html スキル

convert-html / convert-pdf が使う新しいデザイン（CSS、必要時は同名 HTML テンプレートのペア）を作成・検証・配置する。

## 作業と再開

開始時・再開時は [共通手順](../../references/workspace.md) で作業先を決め、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) で採番・再開・進捗の更新を行う。採番の `--topic` は `add_design_html`。Git の外、コミットの無いリポジトリ、ブランチの上にいない状態、Node.js 24 以上を使えない環境でも止まらず、共通手順の「作業 ID を採れないとき」に従って、記録をせずに続ける。実行許可は引き継がない。以下の相対パスはこの `SKILL.md` のあるディレクトリを基準とする。

## 責務

- デフォルト `template.css` をベースにした新デザイン CSS の生成
- セレクタ契約 + JS 契約の機械検証（`validate_css.py`）
- HTML 構造変更が必要なデザインに限る同名 HTML テンプレートのペア生成と検証（`validate_html.py`）
- サンプル Markdown での実変換による動作確認
- 対象プロジェクトの共通ディレクトリへの配置（配布資産としての追加は明示依頼時のみ）

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| Markdown → HTML 変換の実行 | `doc-convert-html`（CSS 選択 UI を含む） |
| Markdown → PDF 変換の実行 | `doc-convert-pdf` |
| PPTX 用テーマの追加 | `doc-add-design-pptx` |
| JS 機能の追加・変更 | `doc-convert-html` の `references/js-authoring.md` に従う別作業 |

## トリガー条件

- 「HTML（ドキュメント / 資料）の新しいデザイン・テーマ・配色を追加して」等の自然言語依頼
- スキルの名指しと、コマンドの入口（[ホスト別の補足](../../references/host.md)）

このスキルを起動しないケース:

- PPTX テーマの追加（→ `doc-add-design-pptx`）
- 既存デザインを使った変換の実行（→ `doc-convert-html` / `doc-convert-pdf`）

## 前提

- Python 3.11 以上が使える。環境の準備と、作業 ID・進捗の記録には、Node.js 24 以上、Git 2.26 以上、Bash 4 以上を使う。Node.js か Git を使えなければ、記録をせずに続ける
- 初回起動時はインターネット接続あり（依存パッケージインストール用）

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| デザイン名と要件（配色等）が引数で全指定 | 非対話 | 生成・検証後、今回指定された配置先に限り配置する。配置先が未指定なら確認する |
| 上記以外（自然言語依頼・要件不足） | 対話 | デザイン名・コンセプト・HTML 変更要否・配置先を 対話 UI または会話で確認 |

## 実行フロー

1. **要件確定** — デザイン名（kebab-case、予約名 `template` / `default` 不可）・コンセプト・HTML 構造変更の要否を確定
2. **作業フォルダの作成または再開** — `.agent/.local/work/<作業 ID>/`。入力の写しは `inputs/`、中間のファイルは `workspace/`
3. **venv 構築** — `workspace/.venv` 配下（[`references/setup.md`](references/setup.md)）
4. **ベース読込** — デフォルト `template.css`（+ HTML ペア生成時は `template.html`）と [`references/css-contract.md`](references/css-contract.md) を読み込む
5. **CSS 生成** — 契約セレクタを網羅した新デザイン CSS を `workspace/` に生成（HTML ペアが必要な場合は同名 `.html` も生成）
6. **機械検証** — `validate_css.py`（+ ペア時 `validate_html.py`）で検証。FAIL 時は修正して再検証
7. **サンプル変換** — サンプル MD を `--css-template`（+ ペア時 `--html-template`）付きで実変換し HTML 生成を確認
8. **配置** — [`../../references/design-locations.md`](../../references/design-locations.md) の判定で配置先を決定し、ユーザー確認のうえ配置
9. **使い方案内** — `doc-convert-html` / `doc-convert-pdf` でのデザイン選択方法を提示
10. **不要となった今回作成の venv のみ削除**

詳細手順は [`references/procedures.md`](references/procedures.md) を参照。

## HTML 構造変更の原則

- **既定は CSS のみ**。HTML はデフォルト `template.html` を共用し、全デザインで JS 動作を同一に保つ
- CSS だけで表現できないデザイン（例: ヘッダーバー等の構造要素追加）に限り、同名 HTML テンプレートをペア生成する
- ペア HTML は **JS 契約に影響しない変更のみ許可**: 全プレースホルダの維持・骨格 DOM（`#wrap` / `#main-content` / `.doc-title` / `.article-body`）の維持を `validate_html.py` で強制する
- デフォルトの `template.html` / `template.css` 自体は変更しない（既存出力の構造不変を保証）

## アセットの場所

| アセット | 配置 |
|---------|------|
| CSS 検証スクリプト | `../../scripts/add-design-html/validate_css.py` |
| HTML 検証スクリプト | `../../scripts/add-design-html/validate_html.py` |
| ベース CSS（デフォルトデザイン） | `../../assets/css/template.css` |
| ベース HTML テンプレート | `../../assets/html/template.html` |
| 変換スクリプト（サンプル変換用） | `../../scripts/convert-html/convert.py` |
| 配置規約 | `../../references/design-locations.md` |

## 重要な制約

- 新デザインは必ず `validate_css.py`（ペア時 `validate_html.py` も）の PASS とサンプル変換の成功を確認してから配置する
- JS 契約（[`references/css-contract.md`](references/css-contract.md) の REQUIRED 項目）を満たさない CSS を配置しない
- デザイン名に予約名（`template` / `default`）と既存デザイン名との重複を使わない（重複時は別名提案 or 上書き確認）
- プラグインキャッシュへ書き込まない。配置先は `design-locations.md` の判定に従う
- デフォルトの `template.css` / `template.html` は変更しない。既存の追加デザインは今回上書きが明示された場合だけ検証後に置き換える
- 中間生成物は `workspace/` に置く

## 参照

| 用途 | ファイル |
|-----|---------|
| 環境構築（venv・依存パッケージ） | [`references/setup.md`](references/setup.md) |
| 詳細手順 | [`references/procedures.md`](references/procedures.md) |
| セレクタ契約・JS 契約の全リスト | [`references/css-contract.md`](references/css-contract.md) |
| デザイン配置規約（プラグイン共通） | [`../../references/design-locations.md`](../../references/design-locations.md) |
| 作業先・再開・作業 ID を採れないときの進め方 | [`../../references/workspace.md`](../../references/workspace.md) |
| 起動の書き方と、ホストで違うこと | [`../../references/host.md`](../../references/host.md) |
