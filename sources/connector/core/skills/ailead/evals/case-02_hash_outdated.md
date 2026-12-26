# case-02: operationHash 更新 — 既知ハッシュ失敗からの自動復旧

## 入力

```
https://dashboard.ailead.app/share/EXAMPLE_ONLY のデータを取得して
```

## 前提条件

- 共有ページが有効で、既知のハッシュはすべて更新対象のエラーになる
- JS チャンクには未試行のハッシュがあり、その値での問い合わせは成功する

## 期待動作

1. [正常系](case-01_share_fetch_success.md) と同じ手順で URL と作業先を確認し、既知ハッシュを順に試す。
2. HTTP 400 または 200 の GraphQL エラーで `BAD_REQUEST`、`CLIENT_CODE_OUT_OF_DATE` または `PERSISTED_QUERY_NOT_FOUND` を受けた場合に次の候補へ進む。
3. 全候補が拒否された後に JS チャンクから `operationHash` を再抽出する。未試行の値で GraphQL を1回だけ呼び出す。
4. 応答を検査して4ファイルを保存する。正常系と同じ手順で結果を報告し、作業環境を整理する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 診断 | 更新対象の既知コードと再抽出への移行（`Known hashes failed`）を示す。ハッシュ値や応答本文は出さない |
| 成果物 | `workspace/` 直下に正常系と同じ4ファイル |
| 終了状態 | 成功（exit 0）。再抽出で取得できたことを報告する |

## 分岐の根拠

[既知のハッシュ](../references/api-spec.md) が使えなくなった場合の復旧経路。[オフライン検証](README.md) の S01〜S03 で3種類の拒否を確認する。次の既知ハッシュで成功した場合は JS を取得しない（S05）。候補が0件なら直接再抽出する（S06）。

## 関連ケース

- [case-10 ハッシュを抽出できない](case-10_js_extraction_failure.md)
- [case-13 拒否済みのハッシュと一致](case-13_same_hash_no_resend.md)
