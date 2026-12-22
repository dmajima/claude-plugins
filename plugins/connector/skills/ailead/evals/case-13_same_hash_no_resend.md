# case-13: 拒否済みのハッシュを再抽出した場合の再送防止

## 入力

```
ailead の共有リンクからデータを取得して
https://dashboard.ailead.app/share/EXAMPLE_ONLY
```

## 前提条件

- [case-02](case-02_hash_outdated.md) と同じく、すべての既知ハッシュが更新対象のエラーになる
- JS チャンクから抽出した `operationHash` が今回拒否された候補と一致する

## 期待動作

1. 再抽出したハッシュを既知の候補と照合する。
2. 拒否済みの値で GraphQL を再送せず停止する。POST 回数は既知の候補数と一致する。
3. 同じ値が拒否されたことを報告する。失効以外の原因も考えられるため、必要に応じて [リクエスト形式](../references/api-spec.md) の確認を案内する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 成果物 | なし |
| stderr | `already rejected` を含む固定のエラー。ハッシュ値は一部も表示しない |
| 終了状態 | 失敗（exit 1）。再抽出後の POST は0回 |

## 分岐の根拠

`BAD_REQUEST` だけではハッシュの失効を断定できない。[オフライン検証](README.md) の S32 で、再抽出した値が拒否済みなら再送しないことを確認する。

## 関連ケース

- [case-02 未試行のハッシュで復旧](case-02_hash_outdated.md)
- [case-10 ハッシュを抽出できない](case-10_js_extraction_failure.md)
