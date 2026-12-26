# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| コマンドの入口（更新） | `/maintenance:update`（このプロジェクト）、`/maintenance:update-all`（全体） |
| コマンドの入口（設定の同期） | `/maintenance:sync-map-list`・`sync-map-set`・`sync-map-delete`・`sync-pull`・`sync-push` |
| コマンドの入口（整理の閾値） | `/maintenance:cleanup-config` |
| スキルに続けた操作 | `/maintenance:<スキル名> <操作> …` |
| 利用者に尋ねる・選択肢を示す | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる |
| 対象のホスト | `--host claude` |
| 利用者の設定の場所（`<config>`） | `CLAUDE_CONFIG_DIR` があればその絶対パス、無ければ `~/.claude` |
| 案件の設定の場所（`<案件の設定>`） | 案件のルートの `.claude/` |

## 更新

`plugin-updater` の「段階別の更新手順」（Phase A-0〜G）と「横断ルール」に従う。利用者が明示した `/maintenance:update`、`/maintenance:update-all` と、`/maintenance:plugin-updater update` または `update-all` だけを正当な起動経路とする。コマンド以外の経路であっても同じ引数検査を適用する。CLI は `claude plugin marketplace update` と `claude plugin update`。プロジェクト限定ではプロジェクト・ローカルだけに絞り、ユーザー共通・カタログ自体を更新しない。

`--dry-run` を先に実施し、本適用の前に対象を再確認する。対話例の質問機能、検索・シェル実行等は同じ範囲と安全条件を維持できる手段で代替できる。

カタログの中のプラグインの置き場は、配布の形によって違う（`./plugins/<名前>`、`./distributions/claude-code/<名前>` など）。導入の記録の `entryDeclarations.relativeSource` にも出るが、対象は名前・スコープ・案件のパスで決め、置き場では選ばない。導入の後で置き場が変わったプラグインも、同じ命令で更新する。

## 設定同期と旧設定

グローバルの起点は `<config>`、プロジェクトの起点は `<案件の設定>`。従来の配置と設定ファイルを自動読込・移行しない。旧配置の既存マッピングや旧版との同期を明示された場合は、利用者が指定した対応関係だけを次の配置で確認し、今の対応（`sync-map-set`）との違いを示す。旧配置の対応のままでは同期しない。

| もの | 旧配置（`~/.claude/.local/plugins/maintenance/` の下） | 内容 |
|---|---|---|
| 対応 | `sync-mappings.json` | `version` は 2。`global` と `projects["<案件の絶対パス>"]` に、`remote_repo`・`remote_branch`・`targets`・`last_sync_at` |
| 前回の取得元 | `sync-config.json` | `version` は 1。`last_repo`・`last_branch`・`last_targets`・`last_strategy`・`last_sync_at`・`history`。対応の代わりに使わない |
| 上書きの前の退避 | `backup/<yyyyMMdd_HHmmss>/` | 戻すのは、利用者が対象を確かめてから。消すのも利用者 |
| 取得用と送信用の複製 | `repo/`・`repo-push/` | 取得し直せる |

旧配置では、リポジトリの中の `<項目>` か `claude/<項目>` を同期していた。今は `claude/<global か project>/<項目>` を使う。

## 旧配置の整理設定

利用者が旧 Claude Code の設定を明示した場合だけ、`cleanup-workspace` の [cleanup-config.sh](../skills/cleanup-workspace/scripts/cleanup/cleanup-config.sh) の先頭に `--legacy-claude` を指定して `--show` を実行できる（Bash と jq が要る）。変更は対象と値を示して承認を得た後、`--set-days N`、`--set-keep-recent N`、`--set-active-session-minutes N`、`--set-scope project|global|both`、`--reset --yes` を個別の引数で渡す。旧配置の設定は共通作業フォルダには適用しない。
