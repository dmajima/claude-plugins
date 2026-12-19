# case-12: 既知ハッシュでの GraphQL 呼び出しが失敗

## 入力

```
ailead の共有リンクからデータを取得して
https://dashboard.ailead.app/share/EXAMPLE_ONLY
```

## 前提条件

- 共有ページを取得でき、既知ハッシュで GraphQL を呼び出す
- タイムアウト、接続失敗、リダイレクト、応答上限超過、想定外の HTTP エラーまたは不正な応答形式を模擬する。例として HTTP 400 で HTML が返る場合や HTTP 200 で JSON 配列が返る場合を含む

## 期待動作

1. 受信したデータが 1,048,576 バイトを超える場合は、更新対象のコードを含む HTTP 400 でも再抽出しない。
2. 通信・形式エラーでは次の既知ハッシュを試さず、JS チャンクの GET も行わない。HTTP 429 でも自動再送しない。
3. 失敗した処理と判別できた原因の区分だけを報告する。一時的な通信障害には時間をおいた再実行を案内する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 成果物 | なし |
| stderr | `ERROR: GraphQL query failed` で始まる診断。応答本文、HTTP の reason 句、URL、例外原文、トレースバックを含めない |
| 終了状態 | 失敗（exit 1）。再抽出に進まない |

## 分岐の根拠

[オフライン検証](README.md) の分類 B で確認する。HTTP 400 で有効な GraphQL エラー配列があればエラーコードで判定する。対象外のコードなら `ERROR: GraphQL returned errors` で停止する（S21）。再抽出後に通信エラー等が起きた場合も `ERROR: GraphQL query failed` で終了し、再度の抽出は行わない（S34〜S36）。

## 関連ケース

- [case-02 更新対象のエラーから復旧](case-02_hash_outdated.md)
- [case-10 ハッシュを抽出できない](case-10_js_extraction_failure.md)
- [case-14 JS チャンクの取得エラー](case-14_js_chunk_fetch_failure.md)
