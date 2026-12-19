# チーム選定とエージェント一覧

`extension-review` がレビュー対象に応じて選定するチーム・専門家エージェントの一覧。

## 対象別の採用チーム

| 対象 | 採用するチーム / 構成 | 定義 | UI 含有時の追加 |
|-----|------------|----------|--------------|
| スキル | `skill-review-team`（3 名、リード含む）とチーム外の `description-trigger-reviewer` | [チーム定義](../../../references/teams/skill-review-team.md) | `ux-designer` が独立評価する |
| プラグイン | `plugin-review-team`（フック含有 6 名 / 非含有 5 名、リード含む）とチーム外の `description-trigger-reviewer` | [チーム定義](../../../references/teams/plugin-review-team.md) | `ux-designer` が独立評価する |
| マーケットプレイス | 専用チームなし、個別 3 名並列（`marketplace-fit-reviewer` リード / `plugin-structure-reviewer` / `architect`） | [review-perspectives.md](review-perspectives.md) セクション 7（マーケットプレイスレビュー） | 対象外（マーケットプレイスは UI を持たない） |
| フック | `hook-security-team`（3 名、リード含む） | [`../../../references/teams/hook-security-team.md`](../../../references/teams/hook-security-team.md) | `additionalContext` でユーザ向け警告を出す場合のみ `ux-designer` 追加 |
| コマンド | 専用チームなし、個別 4 名並列（`plugin-structure-reviewer` / `description-trigger-reviewer` / `implementation-engineer` / `security-engineer`、`security-engineer` は外部実行・危険操作を含まない場合省略可で 3 名構成） | [`review-perspectives.md`](review-perspectives.md) セクション 3 | **`ux-designer` 追加で 4-5 名（コマンドは原則 UI 含有）**|
| エージェント単体定義（Markdown または Codex 用 TOML） | 専用チームなし、個別 3 名並列（`plugin-structure-reviewer` / `description-trigger-reviewer` / `architect`） | [evals/case-08](../evals/case-08_agent_definition_review.md) | 対象外 |
| チーム定義（`references/teams/{name}.md`） | 専用チームなし、個別 4 名並列（上記 3 名 + `project-leader`） | [evals/case-09](../evals/case-09_team_definition_review.md) | 対象外 |

[観点網羅の原則と UI の判定基準](review-perspectives.md) を使う。5 スキル以上のプラグインでは `project-leader`、外部公開 API を含む場合は `security-engineer` と `legal-advisor` が必須。チームに含まれていない役割は別に起動する。

## 起動方法

チーム定義末尾の「スポーンプロンプト」から各担当の目的、役割、ユーザー指摘、対象、観点、出力形式を抽出する。専用チームの作成指示は個別の担当に渡さない。専用チームがない対象は上の表と [レビュー観点](review-perspectives.md) を使う。

各担当が独立して評価し、起動元が結果を統合する。人数の上限はチーム定義のメンバーに適用する。チーム外の評価は別に記録する。同時実行枠を超えた分は複数回に分け、担当ごとに新しいインスタンスを使う。

## 専門家エージェント一覧

### プラグイン同梱（`plugins/extension-toolkit/agents/`）

| ID | 担当観点 |
|----|---------|
| `plugin-structure-reviewer` | 規約準拠（conventions / ai-readability / readme-policy） |
| `evals-coverage-reviewer` | evals 網羅性 |
| `description-trigger-reviewer` | description のトリガー精度 |
| `marketplace-fit-reviewer` | マーケットプレイス適合 |

### ホストで利用できる専門家の役割

| ID | 担当観点 |
|----|---------|
| `architect` | システム構造 |
| `implementation-engineer` | 実装品質 |
| `test-engineer` | テスト網羅 |
| `security-engineer` | セキュリティ |
| `infrastructure-engineer` | インフラ・運用 |
| `project-leader` | 整合性・スコープ |
| `legal-advisor` | 法務・OSS ライセンス（外部公開時） |
| `dba` | データ層（必要時） |
| `ux-designer` | UX（**UI 含有時は必須** — 質問機能 利用妥当性 / argument-hint 妥当性 / エラーメッセージ UX / 出力可読性 / アクセシビリティ / 一貫性） |

## チーム未定義の対象への対応

選定表で「専用チームなし」とした対象では、該当行の担当者を個別に並列起動する。最低 3 名を基準とし、2 観点に限定した定義での例外は [役割分担](../../../references/guides/agent-utilization.md) の 6 節に従う。

## 機械チェックとの組み合わせ

エージェント並列起動と同時に、機械的チェック（[`automated-checks.md`](automated-checks.md)）を実行する。両者の結果を統合して優先度別に整理する。

## フォールバック起動（チーム機能利用不可時）

専用チームが使えない場合は、チーム定義からメンバーと各プロンプトを取り出し、ホストの個別委譲機能で独立して評価する。担当者が不在なら同梱定義や専門性を指定した代替担当を使う。ホストで独立評価ができない場合は該当項目を未確認とし、必須の独立評価が完了するまで合格としない。詳細は [役割分担](../../../references/guides/agent-utilization.md) の 6.1 を参照。

| 起動方式 | 適用条件 | 結果統合 |
|---------|--------|--------|
| 専用チーム | ホストで利用可能・議論や合意形成が必要 | チームの合意と追加担当の結果を起動元が統合 |
| 個別並列起動（フォールバック） | 専用チーム不可・担当ごとの独立委譲は可能 | 起動元が反証・補強を取り次いで統合 |

代替時は使用した委譲方法、役割の分担、未実施の観点を最終報告に記す。
