```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add coding@dmajima-codex-plugins
```

始めるには、対象のリポジトリで新しいセッションを開き、次のどれかを選びます。

| したいこと | 選ぶスキル |
|---|---|
| 実装（6 フェーズ） | `$coding:orchestrator-coding` |
| 設計だけ（4 フェーズ） | `$coding:orchestrator-design` |
| 規約の確認 | `$coding:project-conventions` |
| 1 つの言語の小さな変更 | `$coding:coding-python` など、`coding-<言語>` の 8 つ |

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 制限

- コマンドの入口はありません。上のスキルを使います。
- 実装・レビューの担当は、Codex には登録されません。スキルが同梱の役割の定義を読み、別の担当に渡します。使える操作は定義では制限されないので、依頼の文で絞ります。
