# extension-review (skill)

Claude Code と Codex の拡張要素（スキル・プラグイン・マーケットプレイス・コマンド・エージェント・チーム・フック）を多角的に横断レビューするスキル。

## このドキュメントについて

このファイルは **人間向けのリファレンス**。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 責務（要約）

複数の専門エージェント（最低 3 名）を **フレッシュインスタンス（ADR-021）** で並列起動して観点別レビューを実施し、結果を統合・優先度付けして提示する。

## 導入手順

### 前提

- 利用する Claude Code または Codex、Node.js 22 以上、Git、Python 3.11 以上、PyYAML と Bash が使用可能
- `extension-toolkit` プラグインがインストール済み（[プラグイン README の導入手順](../../README.md) 参照）

### 起動方法

Claude Code では `/extension-toolkit:extension-review`、Codex では `$extension-toolkit:extension-review` を指定します。たとえば次のように依頼できます。

- 「`code-formatter` スキルをレビュー」
- 「`dev-toolkit` プラグイン全体をチェック」

Claude Code では [コマンド](../../commands/extension.md) から `/extension-toolkit:extension review <対象>` としても起動できます。

## 利用方法（最小例）

ユーザ:
> `extension-toolkit` プラグインをレビュー

応答の要約
> 新しいセッションで配布先と対象を確認し、共通・ホスト別の検査と観点別レビューを行います。結果と根拠、未実施項目を報告します。

## トリガー例

- 「`code-formatter` スキルをレビュー」
- 「`dev-toolkit` プラグイン全体をチェック」
- 「`dmajima-claude-plugins` マーケットプレイスをレビュー」
- 「公開前に多角レビュー」

## 内部利用エージェント

レビュー対象に応じて以下を並列起動:

### プラグイン同梱（`agents/` 配下、利用者環境に依らず常に利用可能）

| エージェント | 観点 |
|------------|------|
| `plugin-structure-reviewer` | 規約準拠（conventions / ai-readability / readme-policy） |
| `evals-coverage-reviewer` | evals 網羅性 |
| `description-trigger-reviewer` | description のトリガー精度 |
| `marketplace-fit-reviewer` | マーケットプレイス整合・命名衝突・依存解決 |

### 各ホストで利用できる専門担当と代替手順

ホストに対応する役割がなければ、同梱の役割定義を使います。`general-purpose` は汎用担当を表し、利用中のホストで対応する担当に観点を指定します。

| エージェント | 観点 | 不在時フォールバック |
|------------|------|------------------|
| `architect` | 構造妥当性・設計判断 | `plugin-structure-reviewer` がリード兼任 |
| `implementation-engineer` | 実装品質・正確性 | `plugin-structure-reviewer` または `general-purpose` |
| `security-engineer` | セキュリティ（command・フック・外部公開） | `general-purpose` を専門性プロンプトで起動 |
| `test-engineer` | テスト・evals 充実度 | `evals-coverage-reviewer`（同梱）が部分代替 |
| `project-leader` | 大規模プラグインの整合性 | `general-purpose` |

詳細なフォールバック設計は [`../../references/policies/self-containment.md`](../../references/policies/self-containment.md) を参照。

## 関連スキル

| スキル | 関係 |
|-------|------|
| `*-toolkit` | レビュー指摘の修正で再起動 |
| `marketplace-toolkit` | マーケットプレイス本体（marketplace.json + マーケットプレイス README）レビュー後の修正 |
| `marketplace-publish` | レビュー合格後の公開 |

## 主要参照ファイル

| ファイル | 内容 |
|---------|------|
| `SKILL.md` | スキル定義とトリガー条件 |
| **`references/checklists/`** | **【最重要】レビュー結果報告前に必ず通過させる網羅チェックリスト集（共通 + 対象種別別 + 手順自己点検）** |
| `references/review-perspectives.md` | 対象別レビュー観点とエージェント選定 |
| `references/team-selection.md` | 対象別チーム / エージェントの採用ルール |
| `references/automated-checks.md` | 機械的チェック項目とその実行方法 |
| `references/scripts/checks/run_checks.py` | 機械的チェック一括実行スクリプト（Bash + venv 経由で起動） |
| `evals/` | 動作分岐の期待挙動 |

## 機械チェックの実行

両ホストで [機械チェックの実行手順](references/automated-checks.md) を使います。作業 ID、対象と出力先を指定し、[共通の環境準備](../../references/scripts/setup/) と [依存定義](../../references/scripts/setup/requirements.txt) を確認してください。

実行するプロセスで `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8` を設定します。指定した `workspace/.venv` の Python は Windows では `Scripts/python.exe`、macOS と Linux では `bin/python` です。既存の仮想環境は保持します。再導入には `--install-existing` の明示、削除には所有印の確認と `--apply` が必要です。
