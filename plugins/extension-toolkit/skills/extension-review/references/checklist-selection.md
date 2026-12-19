# レビュー全項目チェックリスト（MANDATORY）

`extension-review` がレビュー結果をユーザに報告する **直前に必ず通過させる** 網羅チェックリスト集。`extension-toolkit/references/` 配下の全 SSOT 由来のルールを 1 箇所に統合し、対象種別ごとに整理した。

## 1. 適用範囲とタイミング

| 項目 | 内容 |
|-----|------|
| 適用対象 | `extension-review` のすべての起動経路（チーム起動 / フォールバック並列起動 / 単体エージェント起動 / マーケットプレイス起動） |
| 実施タイミング | エージェント並列レビュー結果と機械チェック（`run_checks.py`）結果を統合した **直後**、ユーザへの最終報告を組み立てる **前** |
| 省略可否 | **省略不可**。本チェックリストの全項目を確認するまで「総合判定」を確定してはならない |
| 違反時 | 重大度 `High` 以上の未確認項目があれば総合判定 `CONDITIONAL_APPROVE` を上限とし、未確認理由をレポートに明記する |

## 2. レビュー対象の判定と適用するチェックリスト

| レビュー対象 | 適用するチェックリスト |
|------------|---------------------|
| すべての対象（共通） | [common.md](checklists/common.md) |
| スキル（`SKILL.md` 含むディレクトリ） | common + [skill-target.md](checklists/skill-target.md)（ファイル名は機械チェックでの SKILL.md 誤検出回避のため `skill-target.md`） |
| プラグイン（`.claude-plugin/plugin.json` または `.codex-plugin/plugin.json`） | common + plugin + 含有要素ごとの該当ファイル（skill / command / agent / hook / readme） |
| コマンド（既定またはマニフェストの指定先） | common + [command.md](checklists/command.md) |
| エージェント（Markdown 役割または単体 TOML） | common + [agent.md](checklists/agent.md) |
| チーム定義（`references/teams/{name}.md`） | common + [team.md](checklists/team.md) |
| フック（`adapters/claude-code.json`、`hooks/hooks.json`、他の明示指定先） | common + [hook.md](checklists/hook.md) |
| README.md（プラグイン / スキル） | common + [readme-doc.md](checklists/readme-doc.md) |
| マーケットプレイス（`.claude-plugin/marketplace.json`、`.agents/plugins/marketplace.json` とルート README） | common + [marketplace.md](checklists/marketplace.md) |
| プラグイン（バージョン更新を伴う改修） | 上記 + [versioning.md](checklists/versioning.md) |
| Python 利用プラグイン | 上記 + [scripts-policy.md](checklists/scripts-policy.md) |
| すべての対象（最終工程） | [process.md](checklists/process.md) — レビュー手順そのものの自己点検 |

## 3. 重大度の解釈

| 重大度 | 意味 | チェック未通過時の挙動 |
|-------|------|------------------|
| Critical | 公開不能・即時修正必須（規約根本違反 / シークレット混入 / JSON 不正 等） | 総合判定 `REJECT` 確定 |
| High | 修正推奨（必須セクション欠落 / `argument-hint` 不在 / 5W1H 欠落 等） | 総合判定は最大 `CONDITIONAL_APPROVE` |
| Medium | 検討推奨（description 文字数超過 / `§` 記号 / 装飾語多用 等） | 報告に含めるが APPROVE 可 |
| Low | 改善提案 | 報告は任意 |

## 4. チェックリストの運用フロー

```mermaid
flowchart TD
    A[エージェント並列レビュー完了] --> B[run_checks.py 結果統合]
    B --> C[本チェックリスト走査開始]
    C --> D{対象種別ごとの該当ファイルを順次走査}
    D --> E[理由が未確定の未確認項目があるか?]
    E -->|あり| F[追加レビュー後も確認できない項目は理由を記録]
    F --> D
    E -->|なし| G[総合判定の確定]
    G --> H[レポート組み立て]
    H --> I[ユーザへの報告]
```

| ステップ | 動作 | 出力 |
|---------|-----|------|
| 1 | 対象種別を確定（節 2 のテーブル参照） | 適用チェックリストファイル一覧 |
| 2 | 適用ファイルをすべて Read | 全項目の有無と重大度を把握 |
| 3 | 各項目を走査し、エージェント結果 / 機械チェック結果と照合 | 項目別 OK/NG/NA/未確認の 4 値 |
| 4 | 未確認項目があれば理由を確定（または追加レビュー） | 対象外は NA、対象だが未検証なら未確認。どちらも理由を記録 |
| 5 | 重大度別の指摘リストを再集計 | Critical / High / Medium / Low の件数 |
| 6 | 総合判定を確定（[`../review-perspectives.md`](review-perspectives.md) の総合判定ルールに従う） | APPROVE / CONDITIONAL_APPROVE / REJECT |
| 7 | レポート組み立て・ユーザ報告 | 最終レポート |

## 5. 報告に含める「チェックリスト通過記録」

レビュー結果報告には、以下のフォーマットでチェックリスト通過記録を **必ず含める**:

```markdown
## チェックリスト通過記録

| 適用ファイル | 項目数 | OK | NG | NA | 未確認 |
|------------|------|----|----|----|------|
| common.md | {n} | {x} | {y} | {na} | {z} |
| {対象別 .md} | {n} | {x} | {y} | {na} | {z} |
| process.md | {n} | {x} | {y} | {na} | {z} |

NA と未確認の項目別に、ID・理由・重大度を記す。4 列の合計が項目数と一致すること。
```

未確認項目が 1 件でもある場合は、報告本文に **理由** と **重大度** を明記する。

## 6. 関連 SSOT

各チェック項目の出典は以下の SSOT を引いている。チェック項目を更新する場合は出典側を先に更新すること（SSOT 違反防止）。

| 観点 | SSOT |
|-----|------|
| 命名・配置・構造 | [`../../../../references/policies/conventions-structure.md`](../../../references/policies/conventions-structure.md) |
| AI 誤認回避（必須セクション・条件表） | [`../../../../references/policies/ai-readability.md`](../../../references/policies/ai-readability.md) |
| README 規約 | [`../../../../references/policies/readme-policy.md`](../../../references/policies/readme-policy.md) |
| description 設計 | [`../../../../references/guides/description-guide.md`](../../../references/guides/description-guide.md) |
| ポータブルパス | [`../../../../references/policies/path-portability.md`](../../../references/policies/path-portability.md) |
| evals 設計 | [`../../../../references/guides/eval-guide.md`](../../../references/guides/eval-guide.md) |
| 検証ルール（種別別） | [`../../../../references/checklists/validation-rules.md`](../../../references/checklists/validation-rules.md) |
| 完了前自己検証 | [`../../../../references/checklists/completion-checklist.md`](../../../references/checklists/completion-checklist.md) |
| アーキテクチャ決定（ADR-001〜027） | [`../../../../references/architecture/decisions-001-010.md`](../../../references/architecture/decisions-001-010.md) |
| エージェント活用 | [`../../../../references/guides/agent-utilization.md`](../../../references/guides/agent-utilization.md) |
| 依存関係宣言 | [`../../../../references/policies/dependencies-policy.md`](../../../references/policies/dependencies-policy.md) |
| レビューフレッシュ起動 | [`../../../../references/checklists/review-freshness.md`](../../../references/checklists/review-freshness.md) |
| 自己完結性 | [`../../../../references/policies/self-containment.md`](../../../references/policies/self-containment.md) |
| スクリプトポリシー | [`../../../../references/policies/scripts-policy.md`](../../../references/policies/scripts-policy.md) |
| 状態ファイル形式 | [`../../../../references/policies/state-files.md`](../../../references/policies/state-files.md) |
| ユーザ対話 | [`../../../../references/guides/user-interaction.md`](../../../references/guides/user-interaction.md) |
| バージョニング | [`../../../../references/policies/versioning.md`](../../../references/policies/versioning.md) |
| 機械チェック実行 | [`../automated-checks.md`](automated-checks.md) |
| レビュー観点・総合判定 | [`../review-perspectives.md`](review-perspectives.md) |
| チーム選定 | [`../team-selection.md`](team-selection.md) |

## 7. 禁止事項

- 本チェックリストを通過させずにユーザへ最終報告すること
- High 以上の未確認項目があるにもかかわらず総合判定を `APPROVE` で確定すること
- チェックリストの一部項目を「軽微」と判断して **黙って省略** すること（明示的な NA 判定は可、ただし理由必須）
- 出典 SSOT を読まずにチェックリスト項目だけを参照して判定すること（曖昧時は出典を再読する）
