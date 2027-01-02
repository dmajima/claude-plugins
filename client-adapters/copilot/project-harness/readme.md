```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install project-harness@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめます。コードのあるプロジェクトでは `/harness-init`、これから作るプロジェクトでは `/harness-define` から始めます。

### 制限

- 開始時の自動の通知はありません。作業の始めに「仕様の鮮度を確認」と頼むと、最後の同期からの製品の変更の数を調べます。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
- Windows で検証スクリプトと撮影を使うには、Git Bash が要ります。
