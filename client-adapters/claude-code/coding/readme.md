```text
/plugin marketplace add dmajima/claude-plugins
/plugin install coding@dmajima-claude-plugins
```

導入の後、`/coding:coding` と入力し、実装したい内容を答えると始まります。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install coding@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/coding:coding [タスクの説明] [--non-interactive]` | 実装（6 フェーズ）。`orchestrator-coding` を起動する |
| `/coding:design [設計の対象] [--non-interactive]` | 設計だけ（4 フェーズ）。`orchestrator-design` を起動する |

説明を省くと、最初に内容を尋ねます。スキルは `/coding:project-conventions` や `/coding:coding-python` のように、それぞれ直接にも起動できます。

### 登録される担当

下の「役割の定義」の 4 つが、`coding:impl-reviewer` のような名前の担当として登録され、ワークフローから起動されます。`impl-reviewer` と `architect` は、読むことだけができます。

`deep-code-review` プラグインにも、同じ名前の `architect` と `test-engineer` があります。目的が違うので、名前で呼ぶときは `coding:` を付けてください。

### 制限

- 別のカタログの、同じ名前のプラグイン `coding` とは、どちらか一方だけを導入してください。両方を入れると、スキル・担当・コマンドの名前 `coding:*` が重なり、片方が見えなくなります。このプラグインが対象にするのは、下の「対応言語・フレームワーク」にある技術です。
