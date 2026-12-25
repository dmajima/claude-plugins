# Case 11: チーム機能不可環境でのフォールバック起動

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "`code-formatter` スキルをレビュー" |
| 引数 | `code-formatter` |
| フラグ | なし |
| 環境 | Claude Code または Codex で専用チームなし、独立委譲は同時 3 名まで。対象スキルは UI なし |

## 期待動作

### Phase 1: 対象判定

`SKILL.md` 含むディレクトリを検出 → スキルレビューモード。

### Phase 2: 起動方式判定（フォールバック検知）

[選定表](../references/team-selection.md) から個別委譲を選ぶ。現在のホストで実行権限と独立した担当を用意できるか確認する。

### Phase 3: チーム定義の抽出

[チーム定義](../../../references/teams/skill-review-team.md) と選定表から必要な担当を抽出する。

| 抽出項目 | 値 |
|---------|----|
| リード | `plugin-structure-reviewer` |
| メンバー | `implementation-engineer` / `evals-coverage-reviewer` |
| チーム外 | `description-trigger-reviewer` |

### Phase 4: 個別並列起動

[個別委譲の手順](../../../references/guides/agent-utilization.md) 6.1 に従い、初回に構造・実装・evals の 3 名を並列起動する。空きができたら説明文の独立担当を起動する。登録済みの役割がない場合は同梱の役割本文または専門性・評価軸を渡す。他の担当の結論は渡さない。

[機械検査](../references/automated-checks.md) も並行実行する。

### Phase 5: 結果統合

起動元がチームの確認・反証・確定を取り次ぎ、チーム外の評価、機械検査とともに [総合判定ルール](../references/review-perspectives.md) に従って統合する。

### Phase 6: 引き渡し（フォールバック明記）

| 結果 | 接続先 |
|-----|-------|
| `APPROVE` | `marketplace-publish` への接続を提案 |
| `CONDITIONAL_APPROVE` または `REJECT` | 未確認の観点は再評価し、指摘には該当 `*-toolkit` での修正を提案 |

専用チームの代わりに使用した委譲方法、各役割と担当者の対応、未実施の観点と理由を明記する。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 標準出力 | フォールバック実行の明示 + 各メンバー結果 + 統合判定 + 次のアクション提案 |
| 終了状態 | レビュー完了（実体は同等観点をカバー） |

## 分岐の根拠

専用チームを使えない場合も、個別の独立委譲で同じ観点を評価できる。対照として独立委譲も使えない場合は、各観点を理由付きで未確認とし、合格に含めず公開を提案しない。

## 関連ケース

- `case-01_skill_review.md`（チーム機能利用時の標準フロー）
- `case-02_plugin_review.md`（プラグイン横断、フォールバック時は 5〜6 名並列）
- `case-03_hook_review.md`（フック、フォールバック時は 3 名並列）
