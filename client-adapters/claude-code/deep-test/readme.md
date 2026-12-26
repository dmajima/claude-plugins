```text
/plugin marketplace add dmajima/claude-plugins
/plugin install deep-test@dmajima-claude-plugins
```

導入の後、`/deep-test:test` と入力すると、テスト対象の確認から始まります。この時点では、テストを実行しません。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install deep-test@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/deep-test:test [対象の説明] [指定]` | 全工程。設計、レビュー、実行、結果のレビュー、報告の順に進む。指定の例は `/deep-test:test design-only`。一覧は、下の「指定できること」 |
| `/deep-test:test-retest [full・ng-only・ids=…・resume]` | 再テストと、中断した試験の再開。例は `/deep-test:test-retest ng-only`。指定を省くと、どれにするかを尋ねる |

スキルは、`/deep-test:test-report` や `/deep-test:local-report` のように、それぞれ直接にも起動できます。

### 制限

- Playwright MCP を新しく登録した後は、Claude Code の起動し直しが要ります。起動し直して `resume` と伝えると、続きから進みます。
