```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install maintenance@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/cleanup-workspace` か `/sync-settings` を選びます。

### 制限

- プラグインの更新はできません。`plugin-updater` が対応しているのは、Claude Code と Codex だけです。GitHub Copilot CLI のプラグインは、`copilot plugin` の命令で更新します。
- 設定の同期の対象は、Claude Code と Codex の設定だけです。どちらの設定かを、依頼に書きます。GitHub Copilot CLI の設定は同期できません。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
