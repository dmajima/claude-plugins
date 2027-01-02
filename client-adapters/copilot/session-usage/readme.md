```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install session-usage@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/usage-report` か `/local-usage` を選びます。

### 制限

- 集計できるのは、Claude Code と Codex のセッションの記録だけです。Copilot CLI のセッションは集計できないので、`/usage-report` には、記録のホストとセッション ID を指定します。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
