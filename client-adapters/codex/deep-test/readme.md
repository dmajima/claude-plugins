```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add deep-test@dmajima-codex-plugins
```

始めるには `$deep-test:orchestrator-test` を選び、テストの対象を伝えます。`$deep-test:orchestrator-test retest ng-only` のように、指定も続けられます（一覧は、下の「指定できること」）。報告書だけを作り直すなら `$deep-test:test-report`、確定した実績とテキストの証跡を確かめるなら `$deep-test:local-report` です。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 制限

- コマンドの入口はありません。スキルに、指定を続けます。
- レビューを受け持つ 9 つの役割は、担当として登録されません。スキルが、同梱の役割定義を委譲の機能に渡します。委譲できない場合、独立したレビューは「未実施」として残ります。
- Playwright MCP の登録は、利用者の設定に書かれます。登録した後は、新しいセッションを始めて `resume` と伝えると、続きから進みます。
