```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install skill-router@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめます。手動の検索は `/suggest-skill` を選び、対象のリポジトリと「議事録 Markdown」のような短い用途語を伝えます。

### 制限

- 使えるのは、手動の検索（`suggest-skill`）だけです。自動推薦と、それを操作する `skill-router` スキルは含みません。
- 検索できるのは、Claude Code 用と Codex 用のカタログです。どちらを検索するかを指定します。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
