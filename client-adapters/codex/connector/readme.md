```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add connector@dmajima-codex-plugins
```

新しいセッションで `$connector:local-preflight` を選び、「Azure DevOps の PR 承認で確認する項目を、接続せずに調べて」と頼むと、外部に接続せずに試せます。

サービスの操作は、スキルに操作 ID と引数を付けて頼みます。例えば `$connector:github operation=github-read PR #123` です。18 の操作 ID と引数は [一覧](references/service-context.md) にあります。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 制限

- コマンドの入口はありません。上の書き方で、同じ 18 の操作を頼めます。
