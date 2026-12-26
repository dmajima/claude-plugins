```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install deep-test@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/orchestrator-test` を選んで、テストの対象を伝えます。再テストは `/orchestrator-test retest ng-only`、中断した試験の続きは `/orchestrator-test resume`、確定した実績の報告は `/local-report` です。

### 制限

- コマンドの入口はありません。`/orchestrator-test` に、`design-only` や `retest full` などの指定を続けます。
- レビューを受け持つ 9 つの役割は、担当として登録されません。スキルが、同梱の役割定義を委譲の機能に渡します。委譲できない場合、独立したレビューは「未実施」として残ります。
- 画面の試験に使う Playwright MCP は、`/mcp` の画面で、利用者が登録します。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
