# Case 02: プラグイン全体レビュー（plugin-review-team 起動）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "`extension-toolkit` プラグイン全体をレビュー" |
| 引数 | `extension-toolkit` |
| フラグ | なし |
| 既存状態 | プラグイン全体が存在（フック含む） |

## 期待動作

### Phase 1: 対象判定

対象ホストのマニフェストからプラグインを判定する。`extension-toolkit` では既定の `hooks/hooks.json` がなくても、`.claude-plugin/plugin.json` と `.codex-plugin/plugin.json` にそれぞれのフックが明示されているため、フックを含む。

### Phase 2: チーム選定

[`../references/team-selection.md`](../references/team-selection.md) に従い `plugin-review-team` を採用。フック含有のため `security-engineer` を含む **6 名構成**（リード含む）。

| メンバー | 配布元 | 役割 |
|--------|-------|------|
| `architect` | グローバル | リード（全体構造） |
| `plugin-structure-reviewer` | プラグイン同梱 | 規約準拠 |
| `implementation-engineer` | グローバル | 実装品質 |
| `evals-coverage-reviewer` | プラグイン同梱 | evals 網羅性 |
| `marketplace-fit-reviewer` | プラグイン同梱 | マーケット適合 |
| `security-engineer` | グローバル | フック安全性（フック含有時） |

このプラグインは 5 スキル以上で UI を持つため、チーム外で `project-leader` と `ux-designer`、説明文の `description-trigger-reviewer` を別に起動する。

登録されていない役割には [チーム定義](../../../references/teams/plugin-review-team.md) に従い同梱の役割文書または専門性・観点を指定した独立担当を割り当てる。

### Phase 3: チーム起動 + 機械チェック（フレッシュ起動・ADR-021 準拠）

[新規担当の選定手順](../../../references/checklists/review-freshness.md) に従い、過去の議論や修正履歴、他の評価結果を引き継がず、同時枠に応じて複数回に分けて並列起動する。各スキル、コマンド、フックを横断して機械検査する。

### Phase 4: 結果統合

スキル毎・要素毎にグルーピングして整理。

### Phase 5: 引き渡し

総合判定に応じて次のアクションを提案。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 標準出力 | スキル毎にグルーピングされた統合レビュー結果（メンバー別所見 + 統合判定） |
| 終了状態 | レビュー完了 |

## 分岐の根拠

対象 = プラグイン → `plugin-review-team` 採用。

## 関連ケース

- `case-01_skill_review.md`（スキル単体）
- `case-03_hook_review.md`（フック専用）
