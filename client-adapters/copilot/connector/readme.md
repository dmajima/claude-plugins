```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install connector@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめます。`/local-preflight` を選ぶと、外部に接続せずに、投稿や更新の前に要る確認を調べられます。

サービスの操作は、スキルに操作 ID と引数を付けて頼みます。例えば `/github operation=github-read PR #123` です。18 の操作 ID と引数は [一覧](references/service-context.md) にあります。

### 制限

- コマンドの入口はありません。上の書き方で、同じ 18 の操作を頼めます。
- Slack と Google Drive の操作には、Copilot CLI に設定した、認証済みの MCP サーバーが要ります。この配布物は、MCP サーバーの設定を含みません。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
