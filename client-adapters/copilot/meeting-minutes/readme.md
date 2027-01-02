```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install meeting-minutes@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/local-minutes` を選んで、文字起こしのファイルを伝えます。取り込みから出力までを通して頼むときは、`/minutes-composer minutes-md`（Word は `minutes-docx`）に、ファイルのパス、貼り付けた本文、ailead の共有リンクのどれかを続けます。

ailead の共有リンクから取得するときだけ、同じカタログの `connector` も入れます。

```sh
copilot plugin install connector@dmajima-copilot-plugins
```

### 制限

- コマンドの入口はありません。上の 2 つのスキルを使います。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
