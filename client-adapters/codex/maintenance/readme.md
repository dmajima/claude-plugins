```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add maintenance@dmajima-codex-plugins
```

始めるには、`$maintenance:plugin-updater`・`$maintenance:sync-settings`・`$maintenance:cleanup-workspace` のどれかを選び、操作を続けて書きます。例えば `$maintenance:plugin-updater update-all --dry-run` で、更新の候補を確かめられます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### プラグインの更新

「全プラグインの更新候補を確認して」なら `update-all --dry-run`、「このプロジェクトのプラグインだけ更新して」なら `update` を、`$maintenance:plugin-updater` に続けて書きます。`update` を使える条件は、下の「制限」にあります。

- 対象は、Codex に導入済みで、有効なプラグインだけです。Claude Code のプラグインの更新や、無効にしたプラグインの再有効化はしません。範囲を限定できないときは、全体の更新に広げずに止まります。
- 更新は公式の CLI（`codex`）で行うので、この命令を端末から使えることが要ります。アンインストール、履歴の巻き戻し、キャッシュの書き換えはしません。
- 更新で、新しいフックや MCP サーバーが加わることがあります。再起動の前に、更新したプラグインの内容を確かめてください。
- 前の版へ戻す操作はありません。戻すときは、配布元のリポジトリを手元に複製して前のコミットに切り替え、その場所をカタログとして登録し直します。

### 制限

- コマンドの入口はありません。上の 3 つのスキルに、操作を続けて書きます。
- 今のプロジェクトだけの更新（`update`）は、Git のリポジトリで、そのプロジェクトの `.agent/.local/` の中に、Codex の設定フォルダ（`CODEX_HOME`）を分けて置いている場合だけ使えます。設定フォルダは認証情報を含み得るので、Git の除外の設定に入っていなければ、尋ねずに止まります。分けて置いた設定フォルダを使うなら、全体の更新（`update-all`）でも同じです。
