# Case 13: プラグイン全体レビュー（フック未含有・5 名構成）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "`pure-skill-toolkit` プラグイン全体をレビュー" |
| 引数 | `pure-skill-toolkit` |
| フラグ | なし |
| 既存状態 | 1 スキル、フックの明示指定・既定ファイルなし。外部公開 API とユーザー向け UI を含まない |

## 期待動作

### Phase 1: 対象判定 + フック有無検出

対象ホストのマニフェストと既定の `hooks/hooks.json` を照合し、どちらにもフックがないことを確認する。既定ファイルがなくても明示したフックがあれば [case-02](case-02_plugin_review.md) の構成を適用する。

### Phase 2: チーム選定（5 名構成）

[`../references/team-selection.md`](../references/team-selection.md) に従い `plugin-review-team` を採用。
**フック未含有のため `security-engineer` を起動しない 5 名構成** となる。

| メンバー | 配布元 | 役割 |
|--------|-------|------|
| `architect` | グローバル | リード（全体構造） |
| `plugin-structure-reviewer` | プラグイン同梱 | 規約準拠 |
| `implementation-engineer` | グローバル | 実装品質 |
| `evals-coverage-reviewer` | プラグイン同梱 | evals 網羅性 |
| `marketplace-fit-reviewer` | プラグイン同梱 | マーケット適合 |

### Phase 3: チーム起動 + 機械チェック

チーム 5 名に加え、説明文の独立担当 `description-trigger-reviewer` をチーム外で起動する。ホストの同時枠を超える場合は分割して並列評価する。
機械チェックでフック関連項目（`hooks.json` JSON valid 等）はスキップ。

### Phase 4: 結果統合

チーム 5 名、独立した説明文担当、機械検査の結果を統合する。フックの実装検査は対象外とし理由を記録する。

### Phase 5: 引き渡し

総合判定に応じて次のアクションを提案（フック追加検討の提案は不要）。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 標準出力 | 5 名のチームと独立した説明文担当によるレビュー（フック関連の所見なし） |
| 起動した security-engineer | **0 名**（コスト削減 + 関係ない指摘の排除） |
| 終了状態 | レビュー完了 |

## 分岐の根拠

`plugin-review-team` の構成は対象プラグインのフック含有有無で 5〜6 名と動的に変わる。
本ケースはフック非含有 → `security-engineer` を含めない 5 名構成。

## 関連ケース

- `case-02_plugin_review.md`（フック含有・6 名構成）
- `case-03_hook_review.md`（フック単体レビュー、`hook-security-team`）
