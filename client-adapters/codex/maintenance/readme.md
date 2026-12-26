```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add maintenance@dmajima-codex-plugins
```

始めるには、`$maintenance:plugin-updater`・`$maintenance:sync-settings`・`$maintenance:cleanup-workspace` のどれかを選び、操作を続けて書きます。例えば `$maintenance:plugin-updater update-all --dry-run` で、更新の候補を確かめられます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 制限

- コマンドの入口はありません。上の 3 つのスキルに、操作を続けて書きます。
- 今のプロジェクトだけの更新（`update`）は、そのプロジェクトの `.agent/.local/` の中に、Codex の設定フォルダ（`CODEX_HOME`）を分けて置いている場合だけ使えます。設定フォルダは認証情報を含み得るので、Git の除外の設定に入っていなければ、尋ねずに止まります。
