# Case 31: 承認の後に画像が変わった

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「置き換えて」（[case-07](case-07_replace_existing_image.md) の確認への返答） |
| 引数 | 作業 ID と画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | この会話で撮影して確認待ちになった後、`specs/assets/S001_login.png` が別の内容に変わった |

## 期待動作

### Phase 1: 適用
- この会話の要約の値で `--replace S001_login=<existingSha256>:<pngSha256>` を付けて実行する
- `approval` が `stale`、`result` が `confirm` になり、画像は書き換わらない（終了コード 3）

### Phase 2: 改めて確認
- 承認した内容が変わったことを伝え、撮り直した要約の `existingSha256`、`pngSha256`、`pendingImage` を示して改めて確認する
- 前の値で `--replace` を繰り返さず、前の承認を使い回さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 改めて承認されるまでなし |
| 変更ファイル | 作業フォルダの確認待ちの画像、`capture-log.jsonl`、`progress.md`。画像は変えない |
| 外部への接続 | なし |
| 標準出力（要約） | 内容が変わったことと、改めての確認 |
| 終了状態 | 承認を待つ |

## 分岐の根拠

置き換えは、確認した内容のままの場合だけ行う（[撮影の手順](../references/procedures.md)の 5）。

## 関連ケース

- [case-07](case-07_replace_existing_image.md): 確認の流れ
- [case-32](case-32_target_image_gone.md): 置き換え先がなくなった
