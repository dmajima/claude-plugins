```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install coding@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、次のどれかを選びます。

| したいこと | 選ぶスキル |
|---|---|
| 実装（6 フェーズ） | `/orchestrator-coding` |
| 設計だけ（4 フェーズ） | `/orchestrator-design` |
| 規約の確認 | `/project-conventions` |
| 1 つの言語の小さな変更 | `/coding-python` など、`coding-<言語>` の 8 つ |

### 制限

- 実装・レビューの担当は、登録された担当としては使いません。スキルが同梱の役割の定義を読み、別の担当に渡します。使える操作は定義では制限されないので、依頼の文で絞ります。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
