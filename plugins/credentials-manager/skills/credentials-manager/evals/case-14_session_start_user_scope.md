# Case 14: SessionStart 診断後の明示操作 — user スコープでテンプレート初回配置

## 入力

セッション開始時は診断結果と手順の通知のみで、利用者設定・案件ファイルの作成や更新がないことを先に確認する。以下の配置試験は合成データの明示承認後、専用の一時環境で `--apply user` を指定した場合に限る。

| 項目 | 値 |
|-----|---|
| トリガー | Claude Code セッション開始（user インストールスコープ） |
| 既存状態 | `~/.claude/rules/security/credentials-management.md` 未存在、`CLAUDE_PLUGIN_ROOT` が `~/.claude/plugins/cache/...` 配下、`CLAUDE_CONFIG_DIR` と `USERPROFILE` は未指定で `HOME` 解決可能 |
| フラグ | 開始時はなし。明示操作時は `--apply user` |

## 期待動作

### Phase 1: スコープ判定

- キャッシュパスではなく承認された引数から対象を決める。
- 配置先 `target_dir` を `$HOME/.claude/rules/security` に確定

### Phase 2: テンプレート配置

- `$CLAUDE_PLUGIN_ROOT/references/templates/rules/security/credentials-management.md` を `$target_dir/credentials-management.md` にコピー
- 親ディレクトリ不在なら作成

### Phase 3: Claude へ通知

- `hookSpecificOutput.additionalContext` で user 向けの配置先と、通知だけで探索・保存・適用しないことを案内
- `hookEventName: SessionStart`

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `~/.claude/rules/security/credentials-management.md`（プラグイン同梱テンプレートと同一内容） |
| stdout | 有効な JSON（`continue: true`、`hookSpecificOutput.additionalContext` 含む） |
| 終了コード | 0 |

## 分岐の根拠

承認された `--apply user` だけが user の配置先を選ぶ。

## 関連ケース

- `case-15_session_start_project_scope.md`（project スコープ分岐）
- `case-16_session_start_idempotent.md`（既存ファイル時の no-op）
- `case-25_session_start_missing_env_silent_exit.md`（環境変数欠如時）
