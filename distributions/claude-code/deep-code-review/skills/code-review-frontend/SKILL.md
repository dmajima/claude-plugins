---
name: code-review-frontend
description: deep-code-review の観点別スキル。コード変更をフロントエンド観点（HTML/CSS/JS/テンプレート・アクセシビリティ・レスポンシブ）でレビュー。「フロントエンドをレビュー」「HTML/CSS/React/Vue/JS の変更を見て」「アクセシビリティを確認」や UI 変更時に起動する。Use when reviewing frontend or UI changes. SKIP when reviewing backend implementation (code-review-implementation) or non-UI issues.
compatibility: 作業 ID と進捗の記録に、Node.js 24 以上と Git 2.31 以上を使う。無くても、記録をせずにレビューできる。
allowed-tools:
  - Read
  - Grep
  - Glob
  - Agent(web-designer)
---

[実行環境と再開条件](../../references/execution-context.md)を先に確認する。どのホストでも同じ手順と作業 ID を使う。作業 ID の採番・再開・記録は [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)、スキルの呼び出し・質問・委譲の行い方は [ホスト別の補足](../../references/host.md) に従う。

# code-review-frontend スキル

## 責務

コード変更を **フロントエンド・UI/UX 観点** からレビューする。

## トリガー条件

- code-review オーケストレーターからスキル呼び出し機能経由で委譲された場合（標準モード・UI 変更あり時）
- 「フロントエンドをレビューして」「HTML / CSS / Vue / JS の変更を見て」「アクセシビリティを確認して」と言われた場合

## 前提

- レビュー対象の差分・プロジェクト規約サマリが引数で渡されていること
- web-designer エージェント定義が `${PACKAGE_DIR}/agents/` に存在すること

| 観点 | 担当エージェント | 責務 |
|------|----------------|------|
| Web デザイン | web-designer | HTML 構造・CSS 設計・React / Vue コンポーネント・テンプレートエンジン（Razor / Liquid / Blade / Twig / Jinja2 等）・JS 動作・アクセシビリティ（WCAG）・レスポンシブ |

## 動的に省略可（責務はオーケストレーター）

> **注意**: 本スキルが呼ばれたら **必ずレビューを実行する**。スキル自体を呼ぶか否かの判断は **`code-review` オーケストレーター側** で行う。

オーケストレーター側で本スキル自体を省略する条件:
- HTML / テンプレート（`.cshtml` / `.razor` / `.blade.php` / `.vue` / `.jsx` / `.tsx` / `.liquid` / `.twig` 等） / CSS / 静的アセット / JavaScript の変更が一切ない場合

## 実行モード判定

**起動形態（委譲 / 単独）** を判定する。対話 / 非対話の UI モード判定（対話）はオーケストレーター（`code-review`）責務であり本スキルは行わない。

| 入力 | 起動形態 | 動作 |
|-----|---------|------|
| `code-review` から Skill 委譲（引数に規約サマリ / `language-profiles` 等） | 委譲 | モード・スコープ・言語プロファイルは確定済みとして受領し、非対話で観点別レビューを実行。同じ `task` と `progress-owner` を各役割へ伝え、進捗を編集せず状態・結果・未確認事項を親へ返す |
| ユーザーが直接起動（「フロントエンドをレビューして」等） | 単独 | 対象差分・言語/FW を自己検出（O10）し、指定の作業 ID の `progress.md` を記録担当として維持（新規時のみ作成、O8）。標準/簡易モードの確認は行わない |

## 入力

| 引数 | 内容 |
|------|------|
| スコープ | レビュー対象（差分・PR・ファイル一覧） |
| プロジェクト規約サマリ | `.agent/project.md` / `.agent/references/` / `.stylelintrc*` / `.eslintrc*` / 既存デザインシステムドキュメント |
| 言語プロファイル | `language-profiles=<...>` 形式。検出言語・FW の観点プロファイルパス一覧（`${PACKAGE_DIR}/references/languages/` / `frameworks/`）。未受領時は `${PACKAGE_DIR}/references/language-detection.md` で自己検出する（O10） |
| 対象画面・想定ターゲット | UI 変更の対象画面・想定ターゲットブラウザ・デバイス |
| 既存デザイン規約への参照 | 既存コンポーネント命名・トークン・スペーシングルール（任意） |

## 実行フロー

1. 引数を解釈し、対象差分・関連テンプレート・スタイルファイル・JS を確定
1.5. `language-profiles` の適用観点プロファイルを確認し（未受領時は `${PACKAGE_DIR}/references/language-detection.md` で自己検出）、各エージェントのプロンプトに言語プロファイル参照指示（`${PACKAGE_DIR}/references/common-references.md` セクション 4.5 のテンプレート）を含める。**言語プロファイルは hub（`<言語>.md`）＋観点別 details（`-impl` / `-core` / `-security`）の 2 層構成**であり、各エージェントは hub と **自担当節に対応する details のみ** を読み取る（web-designer は `html.md` hub + `html-core.md` + `html-security.md` + `css.md`（未分割・全体））（O10）
2. エージェントを起動:
   ```
   delegate(role: "web-designer", ...)
   ```
3. 結果を **観点別中間レポート** にまとめて返却

## 参照

共通リファレンスは **`${PACKAGE_DIR}/references/common-references.md`** に集約済み（プラグイン内 SSOT）。
ルール ID 体系（Universal U1〜U16 + Observation O1〜O10）は `${PACKAGE_DIR}/references/skill-rules-matrix.md` を参照。

## 達成チェックリスト

- `${SKILL_DIR}/references/checklist.md` — 中間レポート返却前のルール達成チェック

> 統合サマリの最終フォーマット・Verdict 判定はオーケストレーター（`code-review`）責務。本スキルは中間レポート（後述「出力フォーマット」の形式）を返すのみ。

## 出力フォーマット

```markdown
## フロントエンド観点レビュー結果

### web-designer
- HTML 構造・セマンティクスの問題: ...
- CSS 設計・命名・スタイル衝突: ...
- アクセシビリティ（WCAG）違反: ...
- レスポンシブ対応の問題: ...
- React / Vue / テンプレートエンジン / JS の問題: ...
```

## 重要な制約

- ファイル書き込み機能によるレビュー対象ソースコードの変更は行わない

## 責務外

進捗管理（U5・複数エージェント並列起動時の `progress.md` 維持）と、自スキル外と判断した指摘の他観点別スキルへの振分けルールは **`${PACKAGE_DIR}/references/common-references.md` セクション4 / セクション5** に集約済み。
