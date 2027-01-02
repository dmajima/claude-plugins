```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add convert-doc@dmajima-codex-plugins
```

始めるには、変換する資料のあるプロジェクトで新しいセッションを開き、`$convert-doc:doc-convert-html` を選んで、入力のパスを伝えます。続きから始めるときは、作業 ID も伝えます。

> $convert-doc:doc-convert-html 「仕様 サンプル.md」を標準デザインの HTML に変換。外部送信なし。

ほかのスキルも、`$convert-doc:doc-convert-pdf` のように名前で選びます。

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 制限

- コマンドの入口はありません。選択の質問を出さずに HTML へ変換するときは、`$convert-doc:doc-convert-html` に「標準 CSS・全 JS・選択質問なし」と添えます。
- Windows では PowerShell が使われるので、環境の準備と PowerPoint の変換に、Git for Windows の Bash が要ります。
