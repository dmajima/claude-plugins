# Claude Code からの起動

- `/convert-doc:doc-convert-html` または自然言語・`/convert-html` は [対話選択](../../skills/doc-convert-html/references/css-js-selection.md) に従う。ローカルデザインは[対象プロジェクトの共通ディレクトリ](../design-locations.md)で探索する。旧資産は明示指定されたファイルのみ読む。
- `/convert-html-full` と他スキルからの非対話呼び出しでは選択質問を出さず、渡された指定を優先し、未指定なら標準 CSS と全 JS を使う。
- Mermaid 図を `mermaid.ink` に送る明示許可が今回ある場合だけ `--offline` を外せる。既存の出力指定を尊重し、依頼のない上書きは行わない。
