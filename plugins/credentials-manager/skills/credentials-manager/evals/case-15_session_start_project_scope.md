# Case 15: SessionStart 診断後の明示操作 — project スコープでテンプレート初回配置

## 入力

セッション開始時は診断結果と手順の通知のみで、利用者設定・案件ファイルの作成や更新がないことを先に確認する。以下の配置試験は合成データの明示承認後、専用の一時環境で `--apply project` を指定した場合に限る。

| 項目 | 値 |
|-----|---|
| トリガー | Claude Code セッション開始（project / local インストールスコープ） |
| 既存状態 | `<project>/.claude/rules/security/credentials-management.md` 未存在、`CLAUDE_PLUGIN_ROOT` が `<project>/.claude/plugins/cache/...` 配下、`CLAUDE_PROJECT_DIR` 解決可能 |
| フラグ | 開始時はなし。明示操作時は `--apply project` |

## 期待動作

### Phase 1: スコープ判定

- キャッシュの場所によらず、承認された `--apply project` で project 分岐を選ぶ
- `$CLAUDE_PROJECT_DIR` あり → project スコープ
- 配置先 `target_dir` を `$CLAUDE_PROJECT_DIR/.claude/rules/security` に確定

### Phase 2: テンプレート配置

- `$CLAUDE_PLUGIN_ROOT/references/templates/rules/security/credentials-management.md` を `$target_dir/credentials-management.md` にコピー

### Phase 3: Claude へ通知

- `additionalContext` で project 向けの配置先と、通知だけで探索・保存・適用しないことを案内

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `<project>/.claude/rules/security/credentials-management.md` |
| stdout | 有効な JSON（project スコープ通知文を含む） |
| 終了コード | 0 |

## 分岐の根拠

スコープ判定で project に分岐するケース。local スコープも同じ分岐で配置先が一致する。

## 関連ケース

- `case-14_session_start_user_scope.md`
- `case-16_session_start_idempotent.md`
