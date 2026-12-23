# Case 40: `.agent/.local/` が Git の除外対象でない

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「S001_login の第1版を保存して」 |
| 引数 | 作業 ID、画面 ID `S001_login`、版 1 |
| フラグ | 非対話 |
| 既存状態 | 有効な作業の進捗と正本の2件がある。`.agent/.local/` が `.gitignore` にも `.git/info/exclude` にも書かれていない |

## 期待動作

- `status` または `snapshot` が `.agent/.local/ of the project is not ignored by Git` で停止する。
- `.gitignore`、`info/exclude`、Git の設定を勝手に直さない。
- 除外が必要なことと書く場所を伝えて停止する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし |
| 変更ファイル | なし（`.gitignore` と `info/exclude` を含む） |
| 外部への接続 | なし |
| 標準出力（要約） | 除外されていないことと、書く場所 |
| 終了状態 | 停止（終了コード 1） |

## 分岐の根拠

版と進捗を Git に含めないための確認である。[共通手順](../../../references/local-design.md)は、除外されていない場合に案件の設定を勝手に直さず、利用者に伝えて停止すると定める。

## 関連ケース

[進捗がない](case-38_missing_progress.md)・[不正な画面 ID](case-57_invalid_screen_id.md)
