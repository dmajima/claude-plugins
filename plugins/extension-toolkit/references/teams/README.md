# Agent Teams（チーム定義）

`extension-toolkit` プラグインに同梱されるエージェントチームの一覧。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex はスキルの実行中にこの README を参照しません。各チームの動作本体は対応する `*.md` ファイルおよび `extension-review` スキルから参照されます。

## チーム一覧

| チーム名 | 用途 | リード | 人数 |
|---------|------|-------|-----|
| [`plugin-review-team`](plugin-review-team.md) | プラグイン横断レビュー | `architect` | 5〜6（フック有無で変動、リード含む） |
| [`skill-review-team`](skill-review-team.md) | スキル単体レビュー | `plugin-structure-reviewer` | 3（リード含む） |
| [`hook-security-team`](hook-security-team.md) | フックセキュリティレビュー | `security-engineer` | 3（リード含む） |

## チームサイズの原則

- **標準**: 3〜5 名（最低 3 名、リード含む）
- **例外**:
  - 観点が 2 つしか想定できない場合は 2 名でも可（例: 性別観点で「男 / 女」のみ）。理由をチーム定義に明記する
  - 観点網羅が必要なプラグイン全体レビューは最大 6 名まで許容（フック含有時の `plugin-review-team`）
- **最大**: 標準 5 名、上記の例外時 6 名（議論調整コストの上限）

## 構成エージェント

チーム定義には、同梱の役割とホスト側で提供される役割があります。必要な役割がホストにない場合は、定義に記載された代替担当に評価を依頼します。プラグインレビューでは説明文を、UI を含む場合は UI も、[チーム選定の手順](../../skills/extension-review/references/team-selection.md) に従ってチーム外の専門家が独立に評価し、その結果を合わせて報告します。

詳細は [`../guides/agent-utilization.md`](../guides/agent-utilization.md) を参照。

## 起動方法

`extension-review` スキルが対象種別に応じて適切なチームを選定し起動する。各 `*-toolkit` スキルが直接呼ぶ場合は `agent-toolkit` の team-design パターンに従う。

## 関連スキル

| スキル | 関係 |
|-------|------|
| `extension-review` | これらのチームを起動するオーケストレータ |
| `agent-toolkit` | チーム新規作成・改修を担当 |
