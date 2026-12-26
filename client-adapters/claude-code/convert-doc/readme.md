```text
/plugin marketplace add dmajima/claude-plugins
/plugin install convert-doc@dmajima-claude-plugins
```

導入の後、`/convert-doc:convert-html ./要件定義.md` のように入力すると、HTML への変換が始まります。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install convert-doc@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/convert-doc:convert-html <入力MD> [出力HTML]` | Markdown を HTML に変換する。デザインと JS の機能を選べる |
| `/convert-doc:convert-html-full <入力MD> [出力HTML]` | 選択の質問を出さずに、標準のデザインと全ての JS の機能で HTML に変換する |
| `/convert-doc:convert-pdf <入力MD> [出力PDF]` | Markdown を PDF に変換する |
| `/convert-doc:convert-pptx <入力MD> [出力PPTX]` | Markdown を PowerPoint のスライドに変換する |
| `/convert-doc:convert-from-pptx <入力PPTX> [出力MD]` | PowerPoint を Markdown に取り込む |
| `/convert-doc:add-design-html [デザイン名] [要望]` | HTML と PDF 用のデザインを追加する |
| `/convert-doc:add-design-pptx [デザイン名] [要望]` | PowerPoint 用のデザインテーマを追加する |

```text
/convert-doc:convert-html-full ./要件定義.md ./要件定義.html --title "要件定義書"
/convert-doc:convert-pdf ./設計書.md --format A4 --landscape
/convert-doc:convert-pptx ./提案資料.md --aspect 16:9 --subtitle "2026年4月版"
/convert-doc:convert-from-pptx ./受領資料.pptx ./受領資料.md --include-notes
/convert-doc:add-design-html library-blue 青を基調にした、落ち着いたデザイン
/convert-doc:add-design-pptx corp-green 緑を基調にした、社内の報告向けのテーマ
```

スキルは `/convert-doc:doc-convert-html` のように、スキルの名前でも起動できます。ほかのスキルから呼ぶときは、次のように渡します。選択の質問は出ません。

```text
Skill(skill: "convert-doc:doc-convert-html",      args: "<入力MD> <出力HTML> [--title <タイトル>]")
Skill(skill: "convert-doc:doc-convert-pdf",       args: "<入力MD> <出力PDF> [--title <タイトル>]")
Skill(skill: "convert-doc:doc-convert-pptx",      args: "<入力MD> <出力PPTX> [--title <タイトル>]")
Skill(skill: "convert-doc:doc-convert-from-pptx", args: "<入力PPTX> <出力MD> [--include-notes] [--no-mermaid]")
```
