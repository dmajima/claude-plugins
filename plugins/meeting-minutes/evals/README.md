# Evals: meeting-minutes コマンド

`commands/minutes-md.md` および `commands/minutes-docx.md` のフルパイプラインコマンドの動作分岐の期待挙動を例示する。

両コマンドは取得元を同じ基準で判定する。外部取得時はどちらも独立査読を行う。ローカル入力では Markdown は `local-minutes`、Word は文字起こしの整形・構成・独立査読を経て出力する。Markdown も独立査読の依頼がある場合は出力前に行う。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|--------|------|-------------|
| case-01_command_with_ailead_url | ailead 共有 URL を引数に渡した場合に connector:ailead を起動する | ailead URL 引数 |
| case-02_command_with_file | ファイルパス指定時に Markdown は local-minutes、Word は transcript-converter を使う | ファイルパス引数 |
| case-03_command_no_args | 引数なしの場合にユーザーに入力方法を確認する | 引数なし |
| case-04_command_text_paste | 貼り付けテキストを入力にして出力形式ごとの手順を実行する | テキスト引数 |

## 実行確認方法

各ケースの「入力」セクションのフレーズで `/minutes-md` または `/minutes-docx` コマンドを起動し、「期待動作」「期待出力」と一致することを目視確認する。

## ケース追加ルール

新しいデータソースや引数パターンを追加した場合は、対応するケースファイルを必ず追加する。
