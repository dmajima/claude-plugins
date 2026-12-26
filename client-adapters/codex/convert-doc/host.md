# ホスト別の補足（Codex）

共通の手順のうち、Codex で読み替えることだけを書く。

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| スキルの名指し | `$convert-doc:<スキル名>` |
| 別スキルを呼ぶ | `$convert-doc:<スキル名>` に、入力・出力・オプションを続ける |
| コマンドの入口 | 無い。`$convert-doc:doc-convert-html` に「標準 CSS・全 JS・選択質問なし」（`convert-html-full` に当たる）と指定されたら、CSS と JS を尋ねない |
| 対話 UI | 質問の機能があればそれを使い、無ければ会話で尋ねる |
| 範囲ごとの分担 | 許可された委譲の機能に、範囲と出力先を渡す。使えなければ、範囲を順に処理する |
| シェル | Windows では PowerShell が使われる。`.sh` を動かすときは、Git for Windows の `bin\bash.exe` を絶対パスで起動する。PowerPoint を扱うスクリプトを、PowerShell から直接起動しない |
