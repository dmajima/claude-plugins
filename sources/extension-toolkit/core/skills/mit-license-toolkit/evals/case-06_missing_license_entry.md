# Case 06: 指定した登録が無い

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`bar-toolkit` にライセンスを設定して」 |
| 引数 | `--non-interactive --license-id unknown` |
| 既存状態 | 新構成。`license-info.json` の登録は `personal` の 1 件 |

## 期待動作

### Phase 1: 止まる

- 登録が 1 件しか無くても、`personal` で代えない
- 使える id として `personal` を示す。著作権者の氏名は、示す必要が無いので出さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | なし |
| 報告 | 指定した id、登録されている id |
| 終了状態 | 失敗（終了コード 1） |

## 分岐の根拠

`--license-id` に一致する登録が 0 件である。

## 関連ケース

- [case-07](case-07_duplicate_id.md)（2 件ある場合）
