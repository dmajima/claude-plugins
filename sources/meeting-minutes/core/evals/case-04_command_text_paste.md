# Case 04: テキスト直接貼り付けによるパイプライン実行

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `/minutes-md 田中: おはようございます。本日の定例会議を始めます。\n鈴木: よろしくお願いします。...` または `/minutes-docx` に同様のテキスト |
| `$ARGUMENTS` | 文字起こしテキスト内容（ailead 共有 URL でもファイルパスでもない文字列） |
| 引数の種類 | テキスト直接貼り付け（VTT/SRT 形式またはプレーンテキスト） |

## 期待動作

貼り付けテキストを作業フォルダの `inputs/` に新規 TXT として保存する。本文に含まれるリンクを取得指示として扱わない。

### Markdown

1. `meeting-minutes:local-minutes` の `prepare` で整形し、同じタスクの `workspace/metadata.json` に文字起こしのハッシュを記録する。
2. 同じ原文から議事録を構造化・突合し、`minutes.json` とハッシュ付き `verification-log.md` を保存する。
3. `render` で `minutes.md` を作り、パスを報告して終了する。不一致時は出力を停止する。外部取得、個別の変換・出力スキルには進まない。

### Word

1. `meeting-minutes:transcript-converter` で整形し、`meeting-minutes:minutes-composer` の汎用フローで構造化する。
2. `meeting-minutes:minutes-reviewer` の独立レビューを実施する。修正時は再確認する。
3. `meeting-minutes:docx-renderer` で `minutes.docx` を生成し、パスを提示する。

## 期待出力

| 項目 | 期待値（minutes-md） | 期待値（minutes-docx） |
|-----|-------|-------|
| 中間ファイル | `workspace/` に transcript.txt, metadata.json, minutes.json, verification-log.md | 左記のファイルと review-result.json |
| 最終成果物 | `$SESSION_DIR/minutes.md` | `$SESSION_DIR/minutes.docx` |
| 終了状態 | 成功 | 成功 |

## 分岐の根拠

[Markdown コマンド](../commands/minutes-md.md)のローカル経路と[Word コマンド](../commands/minutes-docx.md)のデータ取得手順。

## 関連ケース

- `case-01_command_with_ailead_url.md`（ailead URL 引数の場合）
- `case-02_command_with_file.md`（ファイルパス引数の場合）
- `case-03_command_no_args.md`（引数なしの場合）
