# Claude Code の運用

## 更新

[Phase A-0〜G](../../skills/plugin-updater/references/phase-flow.md) と [横断ルール](../../skills/plugin-updater/references/cross-cutting-rules.md) に従う。利用者が明示した `/maintenance:update`、`/maintenance:update-all` と、`/maintenance:plugin-updater update` または `update-all` だけを正当な起動経路とする。コマンド以外の経路であっても同じ引数検査を適用する。CLI は `claude plugin marketplace update` と `claude plugin update`。プロジェクト限定ではプロジェクト・ローカルだけに絞り、ユーザー共通・カタログ自体を更新しない。

`--dry-run` を先に実施し、本適用の前に対象を再確認する。対話例の質問機能、検索・シェル実行等は同じ範囲と安全条件を維持できる手段で代替できる。

## 設定同期と旧設定

共通の [設定同期手順](../portable-settings.md) は `CLAUDE_CONFIG_DIR` または `~/.claude` をグローバルの起点とする。プロジェクトは対象の `.claude/` 以下を使う。従来の配置と設定ファイルを自動読込・移行しない。旧配置の既存マッピングや旧版との同期を明示された場合は利用者が指定した対応関係だけを確認し、[旧手順](../../skills/sync-settings/references/procedures.md) のデータ配置を照合する。旧スクリプトは新しい設定領域に転用しない。送信と PR の承認を分けられない手順はそのまま実行しない。

## 旧配置の整理設定

両ホストとも利用者が旧 Claude Code の設定を明示した場合だけ [cleanup-config.sh](../../skills/cleanup-workspace/references/scripts/cleanup/cleanup-config.sh) の先頭に `--legacy-claude` を指定して `--show` を実行できる。変更は対象と値を示して承認を得た後、`--set-days N`、`--set-keep-recent N`、`--set-active-session-minutes N`、`--set-scope project|global|both`、`--reset --yes` を個別の引数で渡す。旧配置の設定は共通作業フォルダには適用しない。
