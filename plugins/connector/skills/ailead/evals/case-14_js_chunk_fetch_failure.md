# case-14: 再抽出用の JS チャンクの取得が失敗

## 入力

```
ailead の共有リンクからデータを取得して
https://dashboard.ailead.app/share/EXAMPLE_ONLY
```

## 前提条件

- [case-02](case-02_hash_outdated.md) と同じく、すべての既知ハッシュが更新対象のエラーになる
- JS チャンクの取得で HTTP エラー、タイムアウトなどの通信エラー、または応答の上限超過を模擬する

## 期待動作

1. HTML に含まれる対象チャンクのパスを確認して GET する。
2. 通信エラーまたは 1,048,576 バイトを超える応答で停止する。GraphQL を再送しない。
3. チャンク取得の失敗を報告する。一時的な通信障害には時間をおいた再実行を案内する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 成果物 | なし |
| stderr | `ERROR: Failed to fetch JS chunk` で始まる診断。応答本文、HTTP の reason 句、URL、例外原文、トレースバックを含めない |
| 終了状態 | 失敗（exit 1）。再抽出後の POST は0回 |

## 分岐の根拠

[オフライン検証](README.md) の S29（HTTP 500）、S30（タイムアウト）、S31（上限超過）で確認する。チャンクのリダイレクトには追従せず、case-10 の抽出失敗として扱う。

## 関連ケース

- [case-10 ハッシュを抽出できない](case-10_js_extraction_failure.md)
- [case-12 既知ハッシュでの呼び出しに失敗](case-12_known_hash_request_error.md)
