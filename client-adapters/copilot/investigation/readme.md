```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install investigation@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、調べたいリポジトリで `/orchestrator-investigation 送料無料になる条件` のように始めます。過去の調査を確かめるときは、`/recheck-findings 20260102_01_free-shipping` のように作業 ID を添えます。

### 制限

- コマンドの入口はありません。上の 2 つのスキルを使います。
- 反証などを行う 3 つの担当は、スキルが役割定義の本文を渡して起動します。道具の制限はかからず、依頼文での指示になります。委譲の機能がなければ、反証は未実施となり、確度は有力までになります。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
