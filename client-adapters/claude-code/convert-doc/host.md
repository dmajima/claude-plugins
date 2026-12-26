# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| スキルの名指し | 利用者は `/convert-doc:<スキル名>` と入力する |
| 別スキルを呼ぶ | Skill ツールで `convert-doc:<スキル名>` を起動し、入力・出力・オプションを引数で渡す |
| コマンドの入口 | 次の節の 7 つ |
| 対話 UI | AskUserQuestion。選択肢が多いときは、番号付きの一覧を会話で示す |
| 範囲ごとの分担 | Agent ツールで、範囲ごとに担当を起動する |
| シェル | Windows では Git Bash で動かす。PowerPoint を扱うスクリプトを、PowerShell から直接起動しない |

## コマンドの入口

| コマンド | 担当のスキル | 選択の質問 |
|---|---|---|
| `/convert-doc:convert-html` | `doc-convert-html` | CSS と JS の機能を尋ねる |
| `/convert-doc:convert-html-full` | `doc-convert-html` | 出さない。渡された指定を優先し、未指定なら標準 CSS と全 JS を使う |
| `/convert-doc:convert-pdf` | `doc-convert-pdf` | 追加デザインがあれば尋ねる |
| `/convert-doc:convert-pptx` | `doc-convert-pptx` | 追加テーマがあれば尋ねる |
| `/convert-doc:convert-from-pptx` | `doc-convert-from-pptx` | 足りない指定だけを尋ねる |
| `/convert-doc:add-design-html` | `doc-add-design-html` | 足りない要件だけを尋ねる |
| `/convert-doc:add-design-pptx` | `doc-add-design-pptx` | 足りない要件だけを尋ねる |
