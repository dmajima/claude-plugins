```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add deep-code-review@dmajima-codex-plugins
```

導入の後、対象のプロジェクトで新しいセッションを開き、目的に合うスキルを選びます。

| 頼むこと | 選ぶスキル |
|---|---|
| ブランチやファイルのレビュー | `$deep-code-review:code-review`。軽く済ませるなら `mode=quick` を付ける |
| PR のレビュー | `$deep-code-review:pr-review` |
| 手元に用意した差分だけのレビュー | `$deep-code-review:local-review` |

PR の取得と投稿を使うときだけ、同じカタログの `connector` を別に導入します。

```sh
codex plugin add connector@dmajima-codex-plugins
```

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 制限

- コマンドの入口はありません。PR レビュー用の作業ツリーは `$deep-code-review:pr-review clear-worktree <作業 ID>` で整理します。
- 13 の役割は、サブエージェントとして登録されません。スキルが役割の本文を読み、許可されたサブエージェントの機能に渡します。
- メンバーどうしが議論するチームレビューの機能が無ければ、同じ役割を個別に動かして結果をまとめます。
