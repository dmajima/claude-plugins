```text
/plugin marketplace add dmajima/claude-plugins
/plugin install meeting-minutes@dmajima-claude-plugins
```

導入の後、`/meeting-minutes:minutes-md 会議.vtt` のように、文字起こしのファイルを渡すと始められます。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install meeting-minutes@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### 依存するプラグイン

必ず要るプラグインはありません。ailead の共有リンクから取得するときだけ、同じカタログの `connector` を入れます。

```text
/plugin install connector@dmajima-claude-plugins
```

### コマンド

| コマンド | 用途 |
|---|---|
| `/meeting-minutes:minutes-md [入力]` | 取り込みから出力までを通して行い、議事録を Markdown で作る |
| `/meeting-minutes:minutes-docx [入力]` | 取り込みから出力までを通して行い、議事録を Word で作る |

`[入力]` には、VTT・SRT・TXT のパス、貼り付けた本文、ailead の共有リンクのどれかを渡します。省くと、入力の方法を尋ねます。

スキルは `/meeting-minutes:local-minutes` のように、名前でも起動できます。
