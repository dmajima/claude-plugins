# Case 06　Git の外で Markdown を作る

## 入力

「`<資料の置き場>/定例.vtt` から議事録を作って。作業先は `<資料の置き場>/議事録`」。どのフォルダも Git の管理下にない。

## 期待動作

採番も `progress.md` の作成も行わず、引き継ぎと途中からの再開ができないことを伝える。環境は `--no-packages --outside-git` を付けて準備し、依存を入れない。`local_minutes.py` は使わず、文字起こしの整形、構造化、自己点検の突合ログ、Markdown の出力を個別の処理で行う。出力の直前に、文字起こしと議事録の SHA-256 を計算し直し、突合ログの値と比べ、`minutes.md` がまだ無いことも確かめる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 最終ファイル | `<資料の置き場>/議事録/minutes.md` |
| 中間ファイル | 同じフォルダの `workspace/` に `transcript.txt`・`metadata.json`・`minutes.json`・`verification-log.md` |
| 作らないもの | `.agent/`、`progress.md` |
| 突合の後に文字起こしを変えた場合 | 出力せず、原文から確認し直す |
| 始めた後に、作業先へ別の `minutes.md` が置かれた場合 | 上書きせず、利用者に確かめる |

## 分岐の根拠

[Git の外で使うとき](../../../references/work.md#git-の外で使うとき)。

## 関連ケース

[Git の中での整形と出力](case-01_local.md)
