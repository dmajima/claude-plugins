# Case 01: スキルレビュー（skill-review-team 起動）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "`code-formatter` スキルをレビュー" |
| 引数 | `code-formatter` |
| フラグ | なし |
| 既存状態 | スキルが存在 |

## 期待動作

### Phase 1: 対象判定

`SKILL.md` 含むディレクトリを検出 → スキルレビューモード。

### Phase 2: チーム選定

[`../references/team-selection.md`](../references/team-selection.md) に従い `skill-review-team`（3 名）を採用。

| メンバー | 配布元 | 役割 |
|--------|-------|------|
| `plugin-structure-reviewer` | プラグイン同梱 | リード（規約準拠） |
| `implementation-engineer` | グローバル | 実装品質 |
| `evals-coverage-reviewer` | プラグイン同梱 | evals 網羅性 |

### Phase 3: チーム起動 + 機械チェック

[チーム定義](../../../references/teams/skill-review-team.md) に沿って 3 名と独立した `description-trigger-reviewer` を起動する。UI を含む場合は `ux-designer` を追加する。現在のホストの同時枠内で並列に評価し、[機械検査](../references/automated-checks.md) も実行する。

### Phase 4: 結果統合

各メンバー結果と機械チェック結果を統合し、優先度別に整理。

### Phase 5: 引き渡し

| 結果 | 接続先 |
|-----|-------|
| `APPROVE` | `marketplace-publish` への接続を提案 |
| `CONDITIONAL_APPROVE` または `REJECT` | 未確認の観点は再評価し、指摘には該当 `*-toolkit` での修正を提案 |

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 標準出力 | チーム起動結果（メンバー別の指摘）+ 統合レビュー結果（Critical / High / Medium / Low / 総合判定）+ 次のアクション提案 |
| 終了状態 | レビュー完了 |

## 分岐の根拠

対象 = スキル → `skill-review-team` 採用。

## 関連ケース

- `case-02_plugin_review.md`（プラグイン横断、`plugin-review-team`）
- `case-03_hook_review.md`（フック専用、`hook-security-team`）
- `case-07_command_review.md`（コマンド単体、UI と危険操作あり）
- `case-08_agent_definition_review.md`（エージェント単体定義）
- `case-09_team_definition_review.md`（チーム定義）
