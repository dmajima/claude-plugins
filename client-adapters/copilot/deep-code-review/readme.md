```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install deep-code-review@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、`/code-review`・`/pr-review`・`/local-review` から選びます。軽く済ませるなら、`/code-review mode=quick` のように付けます。

PR の取得と投稿を使うときだけ、同じカタログの `connector` を別に導入します。

```sh
copilot plugin install connector@dmajima-copilot-plugins
```

### 制限

- コマンドの入口はありません。PR レビュー用の作業ツリーは `/pr-review clear-worktree <作業 ID>` で整理します。
- 13 の役割は、サブエージェントとして登録されません。スキルが役割の本文を読み、許可された委譲の機能に渡します。
- メンバーどうしが議論するチームレビューの機能が無ければ、同じ役割を個別に動かして結果をまとめます。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
