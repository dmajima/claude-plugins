# Codex からの起動

カタログから導入後、新しいセッションで `$convert-doc:doc-convert-html` を選び、入力パスと必要なら再開する作業フォルダ名を指定する。

> $convert-doc:doc-convert-html 「仕様 サンプル.md」を標準デザインの HTML に変換。外部送信なし。

選択された [スキル](../../skills/doc-convert-html/SKILL.md) の実体を基準に共通手順を使う。通常の対話では [共通の CSS と JS 選択](../../skills/doc-convert-html/references/css-js-selection.md) を使う。`convert-html-full` 相当の指定または非対話呼び出しでは CSS と JS を質問せず、指定がなければ標準 CSS・全 JS を使う。入力・出力・タイトルの指定を引き継ぐ。常に `--no-clobber` を付け、図を mermaid.ink に送る今回の明示許可がある場合だけ `--offline` を外せる。
