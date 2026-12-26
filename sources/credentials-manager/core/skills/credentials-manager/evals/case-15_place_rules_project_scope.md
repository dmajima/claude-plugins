# Case 15: 規則のひな形の配置 — プロジェクトに置く

## 入力

| 項目 | 値 |
|-----|---|
| 依頼 | Claude Code で `/credentials-manager:credentials-manager 規則のひな形を、このプロジェクトに置いて`。ひな形の内容は確認済み |
| 既存状態 | プロジェクトに `.claude/rules/security/credentials-management.md` は無い |

評価では、合成のプロジェクトを使う。

## 期待動作

- 置く先（プロジェクトの `.claude/rules/security/`）を示し、許可を得てから、`--apply project --project <プロジェクトのルート>` で動かす

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `<プロジェクト>/.claude/rules/security/credentials-management.md`（同梱のひな形と同じ内容） |
| 利用者の設定 | 変わらない |
| 終了コード | 0 |

## 分岐の根拠

`project` を選んだときは、プロジェクトの中だけに書く。

## 関連ケース

- `case-14_place_rules_user_scope.md`
- `case-16_place_rules_existing.md`
- `case-25_place_rules_unknown_place.md`（プロジェクトの場所が決まらない）
