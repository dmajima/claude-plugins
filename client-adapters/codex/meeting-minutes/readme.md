```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add meeting-minutes@dmajima-codex-plugins
```

始めるには、対象のプロジェクトで `$meeting-minutes:local-minutes` を選び、文字起こしのファイルを伝えます。取り込みから出力までを通して頼むときは、`$meeting-minutes:minutes-composer minutes-md`（Word は `minutes-docx`）に、ファイルのパス、貼り付けた本文、ailead の共有リンクのどれかを続けます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

ailead の共有リンクから取得するときだけ、同じカタログの `connector` も入れます。

```sh
codex plugin add connector@dmajima-codex-plugins
```

### 制限

- コマンドの入口はありません。上の 2 つのスキルを使います。
