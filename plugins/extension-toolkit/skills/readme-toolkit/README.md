# readme-toolkit (skill)

Claude Code のプラグイン・スキル等の `README.md`（人間向けリファレンス）を作成・更新するスキル。

Claude Code では `/extension-toolkit:readme-toolkit`、Codex では `$extension-toolkit:readme-toolkit` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 責務（要約）

`README.md` の生成・更新のみ。`SKILL.md` 等の本体は他スキルが担当。

## 設計方針

- 常に最新の実構成と一致させる
- 過去履歴・変更経緯の記載禁止（Git 管理）
- 「このドキュメントについて」セクションで AI 動作で不参照と明記

## 導入手順

### 前提

- Claude Code または Codex がインストール済み
- `extension-toolkit` プラグインがインストール済み（[プラグイン README の導入手順](../../README.md) 参照）

### 起動方法

以下のフレーズで自動起動します:

- 「`foo` プラグインの README を書いて」
- 「`bar` スキルの README を更新」

または `/extension readme <対象>` 経由で起動できます（[`/extension` コマンド](../../commands/extension.md)）。

## 利用方法（最小例）

ユーザ:
> `foo` プラグインの README を書いて

Claude（要約）:
> 対象種別判定（プラグイン/スキル）→ ADR-018 4 要素を含むテンプレート展開 → 既存内容スキャン + 充填

## トリガー例

- 「`dev-toolkit` プラグインの README を書いて」
- 「`code-formatter` スキルの README を最新化」

## 関連スキル

| スキル | 関係 |
|-------|------|
| `skill-toolkit` | スキル本体作成後に README 生成 |
| `plugin-toolkit` | プラグイン外形作成後に README 生成 |
| `extension-review` | README の整合性レビュー |

## 主要参照ファイル

| ファイル | 内容 |
|---------|------|
| `SKILL.md` | スキル定義とトリガー条件 |
