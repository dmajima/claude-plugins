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
| `/maintenance:update [--dry-run]` | 今のプロジェクトの、プロジェクトとローカルの範囲のプラグインを更新する。Git のリポジトリの中で使う |
| `/maintenance:update-all [--dry-run]` | 登録済みのカタログと、全ての範囲・全てのプロジェクトの有効なプラグインを更新する |
| `/maintenance:sync-map-list [--show]` | 設定と Git の対応の一覧 |
| `/maintenance:sync-map-set`・`/maintenance:sync-map-delete` | 対応の登録と解除。解除しても、同期先のファイルは残る |
| `/maintenance:sync-pull`・`/maintenance:sync-push` | Git 側から手元への差分と、手元から Git 側の複製への差分。送信と PR は、別に承認を求める |
| `/maintenance:cleanup-config [--show]` | 整理の閾値の表示と変更 |

スキルは、`/maintenance:plugin-updater`・`/maintenance:sync-settings`・`/maintenance:cleanup-workspace` に、操作を続けて書いても起動できます。

### プラグインの更新

上のコマンドのほか、「全プラグインの更新候補を確認して」「このプロジェクトのプラグインだけ更新して」のように頼めます。

- 対象は、Claude Code に導入済みで、有効なプラグインだけです。Codex のプラグインの更新や、無効にしたプラグインの再有効化はしません。範囲を限定できないときは、全体の更新に広げずに止まります。Git の外では、今のプロジェクトだけの更新は使えないので、全体の更新（`update-all`）を使ってください。
- 更新は公式の CLI（`claude`）で行うので、この命令を端末から使えることが要ります。アンインストール、履歴の巻き戻し、キャッシュの書き換えはしません。
- 更新で、新しいフックや MCP サーバーが加わることがあります。再起動の前に、`claude plugin details <プラグイン>@<カタログ>` で、更新したプラグインの内容を確かめてください。
- 前の版へ戻す操作はありません。戻すときは、配布元のリポジトリを手元に複製して前のコミットに切り替え、その場所をカタログとして登録し直します。

### 旧配置の設定

`~/.claude/.local/plugins/maintenance/` にある旧配置の対応、整理設定、複製、退避は、自動で移したり消したりしません。整理の閾値は、`/maintenance:cleanup-config` で、プロジェクトごとに設定し直します。設定の同期を初めて使うときは、対応を登録し直し、リポジトリの中の配置が違うこと（`claude/global/` か `claude/project/` の下）を、プレビューで確かめてください。
