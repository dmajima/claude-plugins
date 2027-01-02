# Evals: meeting-minutes の通し手順

`minutes-composer` に操作名 `minutes-md`・`minutes-docx` を渡して、取り込みから出力までを通す場合の動作分岐の期待挙動を例示する。Claude Code では、同じ名前の[コマンド](../../../../client-adapters/claude-code/meeting-minutes/commands/minutes-md.md)からも始まる。各ケースは、そのコマンドの書き方で記す。ほかの配布先での始め方は、ホスト別の補足（`client-adapters/<対象>/meeting-minutes/host.md`）にある。

どちらの操作も取得元を同じ基準で判定する。外部取得時はどちらも独立査読を行う。ローカル入力では Markdown は `local-minutes`、Word は文字起こしの整形・構成・独立査読を経て出力する。Markdown も独立査読の依頼がある場合は出力前に行う。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|--------|------|-------------|
| case-01_command_with_ailead_url | ailead 共有 URL を引数に渡した場合に connector:ailead を起動する | ailead URL 引数 |
| case-02_command_with_file | ファイルパス指定時に Markdown は local-minutes、Word は transcript-converter を使う | ファイルパス引数 |
| case-03_command_no_args | 引数なしの場合にユーザーに入力方法を確認する | 引数なし |
| case-04_command_text_paste | 貼り付けテキストを入力にして出力形式ごとの手順を実行する | テキスト引数 |
| case-05_without_task_id | 作業 ID を採れない場所で、記録をせずに Word を作る。リポジトリの中では、尋ねずに作るフォルダに、Git の外では、指定されたフォルダか会話で渡す | 作業 ID を採れない |

## 実行確認方法

各ケースの「入力」セクションのフレーズで通し手順を始め、「期待動作」「期待出力」と一致することを目視確認する。

## ケース追加ルール

新しいデータソースや引数パターンを追加した場合は、対応するケースファイルを必ず追加する。
