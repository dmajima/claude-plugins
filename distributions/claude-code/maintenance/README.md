# maintenance

導入済みプラグインの更新（Claude Code 版と Codex 版）、指定の Git リポジトリとの設定の同期、完了した作業フォルダの整理候補の確認を行います。どの操作も、対象と変更の内容を先に示し、承認を得てから変更します。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install maintenance@dmajima-claude-plugins
```

導入の後、`/maintenance:update-all --dry-run` と入力すると、更新の候補を確かめられます。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install maintenance@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/maintenance:update [--dry-run]` | 今のプロジェクトの、プロジェクトとローカルの範囲のプラグインを更新する |
| `/maintenance:update-all [--dry-run]` | 登録済みのカタログと、全ての範囲・全てのプロジェクトの有効なプラグインを更新する |
| `/maintenance:sync-map-list [--show]` | 設定と Git の対応の一覧 |
| `/maintenance:sync-map-set`・`/maintenance:sync-map-delete` | 対応の登録と解除。解除しても、同期先のファイルは残る |
| `/maintenance:sync-pull`・`/maintenance:sync-push` | Git 側から手元への差分と、手元から Git 側の複製への差分。送信と PR は、別に承認を求める |
| `/maintenance:cleanup-config [--show]` | 整理の閾値の表示と変更 |

スキルは、`/maintenance:plugin-updater`・`/maintenance:sync-settings`・`/maintenance:cleanup-workspace` に、操作を続けて書いても起動できます。

### 旧配置の設定

`~/.claude/.local/plugins/maintenance/` にある旧配置の対応、整理設定、複製、退避は、自動で移したり消したりしません。設定の同期を初めて使うときは、対応を登録し直し、リポジトリの中の配置が違うこと（`claude/global/` か `claude/project/` の下）を、プレビューで確かめてください。

## 使い方

| 頼むこと | 使うスキル | 続けて書く操作 |
|---|---|---|
| 「全プラグインの更新候補を確認して」（Claude Code 版と Codex 版） | `plugin-updater` | `update-all --dry-run` |
| 「このプロジェクトのプラグインだけ更新して」（Claude Code 版と Codex 版） | `plugin-updater` | `update` |
| 「設定の同期先を登録して」「同期マップを確認して」「登録を外して」 | `sync-settings` | `sync-map-set`・`sync-map-list`・`sync-map-delete` |
| 「Git にある設定との差分を見せて」 | `sync-settings` | `sync-pull --scope global --dry-run` |
| 「手元の設定を Git 側へ反映する準備をして」 | `sync-settings` | `sync-push --scope global --dry-run` |
| 「90 日より古い完了タスクを確認し、最新 3 件は残して」 | `cleanup-workspace` | なし |
| 「整理の閾値を見せて」 | `cleanup-workspace` | `cleanup-config --show` |

起動の書き方は、上の導入手順にあります。例えば、同期先の登録は次のように指定します。

```text
sync-map-set --scope global --repo https://example.invalid/team/settings --targets skills,rules
```

## 知っておくこと

### プラグインの更新（Claude Code 版と Codex 版）

- 対象は、利用中のホストで導入済みかつ有効なプラグインだけです。別のホストの更新や、無効にしたプラグインの再有効化はしません。範囲を限定できないときは、全体の更新に広げずに止まります。
- 更新は、ホストの公式の CLI（`claude` か `codex`）で行うので、この命令を端末から使えることが要ります。アンインストール、履歴の巻き戻し、キャッシュの書き換えはしません。
- 更新で、新しいフックや MCP サーバーが加わることがあります。ホストを再起動する前に、更新したプラグインの内容を確かめてください。
- 前の版へ戻す操作はありません。戻すときは、配布元のリポジトリを手元に複製して前のコミットに切り替え、その場所をカタログとして登録し直します。

### 設定の同期

- 対象は、Claude Code か Codex の、明示した設定だけです。格納先は、ホストごと、全体とプロジェクトごとに分かれます。
- 書き換える前に、変更先のファイルを、ホストの設定の場所の `.local/plugins/maintenance/backup/` に退避します。
- 認証情報らしい内容や、信頼と認証の指定があると中止します。見つけられないものもあるので、送信の前に、内容を必ず確かめてください。
- 取得、手元への適用、Git への送信、PR の作成は、それぞれ別に承認を求めます。PR の作成には、ホストの連携か GitHub CLI を使います。詳しくは [設定同期の手順](references/portable-settings.md) にあります。

### 作業フォルダの整理

- 候補と、保護した理由を示すだけで、フォルダの削除や移動はしません。
- 候補になるのは、`progress.md` の最後の状態が「完了」で、指定の日数より古い作業だけです。進行中・保留・引き継ぎ待ち・競合中の作業と、状態の分からない作業は保護します。条件は [整理の手順](references/cleanup-preview.md) にあります。
- 保存した閾値は、使うように頼んだときだけ使います。頼まなければ、30 日、追加の保持 0 件、直近 5 分の保護で判定します。

### 書き込む場所

- 整理の閾値は、プロジェクトの `.agent/.local/cleanup-config.json` に置きます。設定の複製と進捗は `.agent/.local/work/<作業 ID>/` に置きます。
- `.agent/.local/` が Git の除外の設定に入っていなければ、`.gitignore` に足すかを尋ねます。断っても続けられます。例外は、案件の中に分けて置いた Codex の設定フォルダの更新です。認証情報を含み得るので、除外されていなければ止まります。
- 同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。導入済みプラグインの設定の読み取り（`plugin-updater`）、設定の差分と適用（`sync-settings`）、整理の候補と閾値（`cleanup-workspace`）、作業 ID・進捗に使う。確かめ方: `node --version` |
| Git | 2.25 以上。設定の複製の取得と検査（`sync-settings`）、案件のルートと Git の除外の設定の確認（`cleanup-workspace`・`plugin-updater`）、作業 ID・進捗に使う。確かめ方: `git --version` |
| Bash | 4 以上。旧配置の整理設定（`cleanup-workspace` の `cleanup-config.sh`）を名指しされたときだけ使う。Windows では Git Bash。確かめ方: `bash --version` |
| jq | 1.6 以上。旧配置の整理設定（`cleanup-workspace` の `cleanup-config.sh`）を名指しされたときだけ使う。確かめ方: `jq --version` |
| 依存するプラグイン | なし |

## ライセンス

[MIT License](LICENSE)
