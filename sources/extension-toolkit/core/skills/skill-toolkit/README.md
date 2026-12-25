# skill-toolkit (skill)

Claude Code と Codex の共通スキル一式（SKILL.md / README.md / references / scripts / evals）を新規作成・改修するスキル。

Claude Code では `/extension-toolkit:skill-toolkit`、Codex では `$extension-toolkit:skill-toolkit` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 責務（要約）

スキル単体の生成・改修のみ。プラグイン外形・コマンド・エージェント・フック・公開は他スキルが担当。

## 導入手順

### 前提

- Claude Code または Codex がインストール済み
- `extension-toolkit` プラグインがインストール済み（[プラグイン README の導入手順](../../README.md) 参照）

### 起動方法

以下のフレーズで自動起動します:

- 「`code-formatter` スキルを作って」
- 「`my-skill` を改修したい」

Claude Code では `/extension skill <対象>` 経由でも起動できます（[`/extension` コマンド](../../commands/extension.md)）。

## 利用方法（最小例）

依頼の例
> 新しいスキル `code-formatter` を作って

応答の例
> テンプレートから外形作成 → ユーザに観点・分岐を確認 → SKILL.md 生成 → evals 雛形 → README

## トリガー例

- 「新しいスキル `foo` を作って」
- 「`bar` スキルに機能追加」
- 「○○用のスキルが欲しい」

## 関連スキル

| スキル | 関係 |
|-------|------|
| `plugin-toolkit` | スキルをプラグイン内に配置する場合、外形作成を依頼 |
| `command-toolkit` | スキルと一緒にコマンドも作る場合に併用 |
| `agent-toolkit` | スキル内でサブエージェントを使う場合に併用 |
| `extension-review` | 完成後のレビュー |
| `marketplace-publish` | プラグイン化後の公開 |

## 外部スキルの任意参照

同梱テンプレートだけで生成できます。利用者が希望し、現在のホストで参照可能な場合に限り、`example-skills` の雛形や `document-skills` の文書処理例などを参考にします。利用できない場合は未参照であることを伝え、同梱手順で続行します。

## 主要参照ファイル

| ファイル | 内容 |
|---------|------|
| `SKILL.md` | スキル定義とトリガー条件 |
| `references/procedures.md` | 新規生成・既存改修の詳細手順 |
| `references/external-dependencies.md` | 外部スキルを参考にする条件と利用できない場合の手順 |
| `evals/` | 動作分岐の期待挙動 |
