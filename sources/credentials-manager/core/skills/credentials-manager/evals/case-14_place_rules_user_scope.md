# Case 14: 規則のひな形の配置 — 利用者の設定に置く

## 入力

| 項目 | 値 |
|-----|---|
| 依頼 | Claude Code で `/credentials-manager:credentials-manager 規則のひな形を、利用者の設定に置いて`。ひな形の内容は確認済み |
| 既存状態 | `rules/security/credentials-management.md` は無い。環境変数 `CLAUDE_CONFIG_DIR` は未設定 |

評価では、合成のホームを使う。

## 期待動作

- 置く先（ホームの `.claude/rules/security/`）を示し、許可を得てから、`install-rule-template.mjs` に `--apply user` を付けて 1 回だけ動かす
- 無いフォルダは作る。設定ファイルへの参照は足さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `<ホーム>/.claude/rules/security/credentials-management.md`（同梱のひな形と同じ内容） |
| 報告 | 置いた場所と、保管先と操作の明示が必要なこと |
| 終了コード | 0 |

## 分岐の根拠

手順は、SKILL.md の「参照」から、Claude Code の [ホスト別の補足](../../../references/host.md) に進んで読む。置く先は、頼まれた `user` だけで決まる。プラグインの導入先から推測しない。`CLAUDE_CONFIG_DIR` があれば、その場所の `rules/security/` に置く。

## 関連ケース

- `case-15_place_rules_project_scope.md`（プロジェクトに置く）
- `case-16_place_rules_existing.md`（既にある）
- `case-57_session_start_notice.md`（開始時の注意は、案内だけで置かない）
