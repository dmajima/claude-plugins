# case-10: JS チャンクから operationHash を再抽出できない

## 入力

```
ailead の共有リンクからデータを取得して
https://dashboard.ailead.app/share/EXAMPLE_ONLY
```

## 前提条件

- [case-02](case-02_hash_outdated.md) と同じく、すべての既知ハッシュが更新対象のエラーになる
- HTML に JS チャンクのパスがない、チャンク取得時にリダイレクトされる、またはチャンク内に対象ハッシュがない

## 期待動作

1. 共有ページの取得と既知ハッシュでの問い合わせ後、JS チャンクからの再抽出に移る。
2. チャンクのパスがなければ追加の GET を行わない。リダイレクト先には追従しない。
3. ハッシュを取得できなければ GraphQL を再送せずに停止する。
4. 再抽出の失敗を報告する。必要に応じて [API 仕様](../references/api-spec.md) のチャンク特定手順と抽出パターンの確認を案内する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 成果物 | なし |
| stderr | `ERROR: Could not extract operationHash from JS chunk.` |
| 終了状態 | 失敗（exit 1） |

## 分岐の根拠

`extract_operation_hash_from_js` がハッシュを返せない場合は再送しない。[オフライン検証](README.md) の S26（ハッシュなし）、S27（パスなし）、S28（HTTP 302）で確認する。

## 関連ケース

- [case-02 未試行のハッシュで復旧](case-02_hash_outdated.md)
- [case-14 JS チャンクの取得エラー](case-14_js_chunk_fetch_failure.md)
