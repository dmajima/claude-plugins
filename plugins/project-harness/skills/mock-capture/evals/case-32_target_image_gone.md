# Case 32: 置き換え先の画像がなくなった

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「置き換えて」（[case-07](case-07_replace_existing_image.md) の確認への返答） |
| 引数 | 作業 ID と画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | この会話で撮影して確認待ちになった後、`specs/assets/S001_login.png` が削除された |

## 期待動作

### Phase 1: 適用
- この会話の要約の値で `--replace` を付けて実行する
- `approval` が `stale`、`result` が `confirm`、`existingSha256` が null になり、画像は書かれない（終了コード 3）

### Phase 2: 利用者に確かめる
- 画像がなくなった理由を利用者に確かめる
- 書いてよければ `--replace` を付けずに撮り直す。`existingSha256` が null の画面に `--replace` を指定しない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 利用者が認めて撮り直した場合だけ `specs/assets/S001_login.png` |
| 変更ファイル | 作業フォルダの確認待ちの画像、`capture-log.jsonl`、`progress.md` |
| 外部への接続 | なし |
| 標準出力（要約） | 画像がなくなったことと、理由の確認 |
| 終了状態 | 返答を待つ |

## 分岐の根拠

置き換え先がなくなった画面は、撮影が自分で書かない（[撮影の手順](../references/procedures.md)の 5）。

## 関連ケース

- [case-31](case-31_stale_approval.md): 置き換え先が変わった
- [case-07](case-07_replace_existing_image.md): 確認の流れ
