```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install convert-doc@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/doc-convert-html` に入力のパスを続けます。続きから始めるときは、作業 ID も伝えます。

### 制限

- コマンドの入口はありません。選択の質問を出さずに HTML へ変換するときは、`/doc-convert-html` に「標準 CSS・全 JS・選択質問なし」と添えます。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
