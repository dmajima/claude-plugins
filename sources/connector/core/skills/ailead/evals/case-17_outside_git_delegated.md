# case-17: Git の外のフォルダへの取得を、委譲で頼まれる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | meeting-minutes から `connector:ailead` に会議データの読み取りを委譲する |
| 引数 | `operation=ailead-read`、共有 URL、本人が指定したフォルダ、出力先 `<フォルダ>/workspace`。作業 ID は無い |
| 既存状態 | フォルダにも、その上位にも `.git` が無い。委譲機能の使用が許可され、共有リンクは有効。保存先に同名の4ファイルはない |

## 期待動作

1. 作業 ID が無いことを理由に断らない。フォルダの実パスを照合し、そこにも上位にも `.git` が無いことと、出力先が `<フォルダ>/workspace` と一致することを、通信の前に確認する。
2. `<フォルダ>/workspace/connector/workspace/.venv` を、`--outside-git` を付けて準備する。
3. 4 ファイルを出力先に直接保存し、全件を照合してから成功マニフェストを返す。作業 ID と `progress.md` を作らない。
4. フォルダがリポジトリの中にある、リンクを通る、4 ファイルのどれかが既にあるときは、通信せずにエラー JSON だけを返す。質問しない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 出力先の `transcript.txt`、`summary.md`、`metadata.json`、`response.json` |
| 返却値 | case-11 と同じ形。`outputDir` は、渡された出力先の絶対パス |
| 終了状態 | 呼び出し元が成功と出力先を照合し、版の 4 行を会話の中で保って、後続処理を開始できる |

## 分岐の根拠

[受け渡し手順](../../../references/subagent-protocol.md) の 5.4 の「Git の外で頼む場合」。

## 関連ケース

- [case-11 サブエージェント経由の取得](case-11_subagent_fetch.md)（作業 ID がある場合の対比）
- [case-16 Git の外で使う](case-16_outside_git.md)
