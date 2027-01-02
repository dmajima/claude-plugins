# ホスト別の補足（Codex）

共通の手順のうち、Codex で読み替えることだけを書く。

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| コマンドの入口 | 無い。スキルに続けて操作を書く |
| スキルに続けた操作 | `$maintenance:<スキル名> <操作> …`。例: `$maintenance:plugin-updater update --dry-run`、`$maintenance:sync-settings sync-map-list`、`$maintenance:cleanup-workspace cleanup-config --show` |
| 利用者に尋ねる・選択肢を示す | 質問の機能があればそれを使い、無ければ会話で尋ねる |
| 対象のホスト | `--host codex` |
| 利用者の設定の場所 | `CODEX_HOME` があればその場所、無ければ `~/.codex` |

## 更新

Node.js 24 以上で [codex-update.mjs](../skills/plugin-updater/scripts/update/codex-update.mjs) を使う。`codex plugin list --json` と `codex plugin marketplace list --json` から導入済みかつ有効な ID を選択する。`codex plugin marketplace upgrade <名前> --json` で Git カタログを更新し、`codex plugin add <ID> --json` で導入済みプラグインを再適用する。既定のホーム以外を使うときは、明示された既存の `CODEX_HOME` を維持する。

- `update-all` なら `node "<script>" --target all --dry-run`。特定市場だけなら `--marketplace <名前>` を指定し、さらに単一の導入済みプラグインを対象にする場合は `--plugin <名前>` を加える。単一の再試行ではカタログを更新しない。
- `update` は `node "<script>" --target current-project --root "<対象ルート>" --dry-run`。CLI にプロジェクト単位の更新オプションはないので、対象の `.agent/.local/` 内に、利用者が明示的に分けて置いた既存の設定フォルダ（`CODEX_HOME` が指す場所）に限る。通常のホームや不明な範囲では停止する。カタログ更新はスキップする。
- 変更の許可を受けた場合のみ `--dry-run` を `--apply <digest>` に置き換えて同じ引数で実行する。識別子と導入状態を再検査し、対象が変化していれば停止する。
- カタログ更新失敗または同じ市場で 3 件の導入失敗後は、その市場の残りをスキップする。`Local` はローカルの配布元を更新しなかったこと、`Verified` は再適用結果と取得バージョンの照合成功を示す。全体の終了コード 2 は一部失敗。個別の再試行は再度プレビューと許可を必要とする。

カタログの中のプラグインの置き場は、配布の形によって違う（`.codex-plugin/plugin.json` を持つ `./plugins/<名前>`、ルートに標準の `plugin.json` を持つ `./distributions/codex/<名前>` など）。一覧の `source.path` に出るが、対象は ID と導入状態で決め、置き場と manifest の形では選ばない。導入の後で形が変わったプラグインも、同じ命令で更新する。

### 案件の中の設定フォルダは、除外されていなければ止まる

`CODEX_HOME` が、Git の案件の `.agent/.local/` の中を指しているときの決まりで、`update` でも `update-all` でも同じ。この設定フォルダは、認証情報（`auth.json`）とセッションの記録を持ち得る。Git の除外の設定に入っていないとき（`.agent/.local/` の中で除外を取り消している場合を含む）は、ほかの操作のように利用者に確かめて続けることはせず、必ず停止する。追跡済みのファイル、経路のリンク、入れ子の Git リポジトリがあるときも停止する。スクリプトは、CLI を起こす前に、標準エラー出力に理由コードを出して終了コード 1 で終わる。

| 理由コード | すること |
|---|---|
| `NOT_IGNORED` | 設定フォルダか、その中に、除外されていないものがある。`.gitignore` に `/.agent/.local/` の 1 行が要り、その中の除外を取り消す行があれば外す必要があることを伝える。利用者が直すか、直すことを承認した後で、プレビューからやり直す |
| `TRACKED_FILES` | 認証情報がコミットに入っているおそれがあることを伝える。中身を読まず、履歴から外すことと、認証情報の作り直しは、利用者が判断する |
| `LINKED_PATH` | 設定フォルダまでの経路に、リンクか別名がある。`CODEX_HOME` を、リンクを通らない実際のパスにして、Codex を起動し直してもらう。`update-all` に `--root` は付けない |
| `NOT_GIT_ROOT` | 設定フォルダが、リポジトリのルートの `.agent/.local/` の中に無いので、除外の設定が届くかを確かめられない。`update` なら、示されたルートを `--root` に渡してやり直す。ルートが示されない（Git の外）なら `update` は使えないので、全体の更新にするかを利用者に確かめる。`update-all` なら、置き場をルートの下へ移すかを、利用者が決める |
| ほかのコード | 更新を始めずに、理由を伝える。直し方は [作業 ID と進捗の手順](../scripts/_shared/work/guide.md) の 5 節にある。認証情報を守れるかを確かめられていないので、6 節の「記録をせずに続ける」は当てはめない |

## 設定同期

グローバルの起点は、上の表の利用者の設定の場所。プロジェクトでは `AGENTS.md`、`.agents/skills/`、その他は `.codex/` 以下の指定済み項目を使う。認証・トラストやセッションの自動移行はしない。旧 Claude Code の同期の対応（`sync-mappings.json` など）は扱わない。
