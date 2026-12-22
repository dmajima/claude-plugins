# agent-toolkit (skill)

Claude Code のサブエージェント・エージェントチームを設計・作成するスキル。

Claude Code では `/extension-toolkit:agent-toolkit`、Codex では `$extension-toolkit:agent-toolkit` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 責務（要約）

エージェント・チームの設計・作成のみ。スキル本体・プラグイン外形等は他スキルが担当。

## 導入手順

### 前提

- Claude Code または Codex がインストール済み
- `extension-toolkit` プラグインがインストール済み（[プラグイン README の導入手順](../../README.md) 参照）

### 起動方法

以下のフレーズで自動起動します:

- 「コード品質評価エージェントを作って」
- 「`code-review-team` エージェントチームを編成」

または `/extension agent <対象>` 経由で起動できます（[`/extension` コマンド](../../commands/extension.md)）。

## 利用方法（最小例）

ユーザ:
> コード品質評価エージェント `code-quality-reviewer` を作って

Claude（要約）:
> 評価観点設計 → テンプレート展開 → 既存エージェントとの専門領域整合確認

## トリガー例

- 「コードレビュー用エージェントを作って」
- 「セキュリティ評価チームを編成」
- 「`code-reviewer` エージェントに観点を追加」

## 関連スキル

| スキル | 関係 |
|-------|------|
| `skill-toolkit` | エージェントを利用するスキル本体作成 |
| `plugin-toolkit` | プラグイン内に配置する場合の外形作成 |
| `extension-review` | 完成後のエージェント定義レビュー |

## 主要参照ファイル

| ファイル | 内容 |
|---------|------|
| `SKILL.md` | スキル定義とトリガー条件 |
| `references/procedures.md` | 詳細手順 |
| `references/team-design.md` | チーム設計の詳細ルール |
| `evals/` | 動作分岐の期待挙動 |
