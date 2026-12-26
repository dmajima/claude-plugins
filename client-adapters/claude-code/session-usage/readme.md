```text
/plugin marketplace add dmajima/claude-plugins
/plugin install session-usage@dmajima-claude-plugins
```

導入の後、`/session-usage:session-usage` と入力すると、今のセッションの使用量を表示します。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install session-usage@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/session-usage:session-usage [セッション ID]` | 今のセッションか、指定したセッションの使用量。表示の後に、コピー・再集計を選べる |

スキルは `/session-usage:usage-report` と `/session-usage:local-usage` でも起動できます。
