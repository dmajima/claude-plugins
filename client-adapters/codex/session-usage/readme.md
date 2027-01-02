```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add session-usage@dmajima-codex-plugins
```

始めるには `$session-usage:usage-report` を選びます。セッション ID を付けなければ、今のセッションが対象です。数値の表を集計するときは `$session-usage:local-usage` を選びます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 制限

- コマンドの入口はありません。上の 2 つのスキルを使います。
