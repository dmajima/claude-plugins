# case-02: operationHash 更新 — 既知ハッシュ失敗からの自動復旧

## 入力

```
https://dashboard.ailead.app/share/abc123 のデータを取得して
```

## 前提条件

- 共有リンクが有効
- ailead がデプロイ更新され、既知の operationHash が期限切れ

## 期待される動作

### Phase 1-2: URL確認・準備
- 正常系と同様

### Phase 3: データ取得
- `fetch_share.py` が既知ハッシュで GraphQL を呼び出す
- 既知ハッシュが拒否される（実際の応答は HTTP 400 + `BAD_REQUEST`。HTTP 200 + `CLIENT_CODE_OUT_OF_DATE` / `PERSISTED_QUERY_NOT_FOUND` も同じく扱う）
- stderr に `Hash ... returned BAD_REQUEST, trying next...` が出る
- スクリプトが HTML から JS チャンク URL を抽出
- JS チャンクから新しい operationHash を正規表現で取得
- 新ハッシュで再クエリ → 成功

### Phase 4-5: 報告・クリーンアップ
- 正常系と同様

## 確認方法

外部通信なしのオフライン検証（`references/scripts/evals/verify_offline.py`）の S01〜S03 で確認する（S01: HTTP 400 + `BAD_REQUEST`、S02: HTTP 200 + `CLIENT_CODE_OUT_OF_DATE`、S03: HTTP 200 + `PERSISTED_QUERY_NOT_FOUND`）。実サーバでは、既知ハッシュが失効しているときにだけ再現する。

## 分岐根拠

ailead のデプロイ更新で operationHash が変わった場合の自動リカバリフロー。
`api-spec.md` セクション7の既知ハッシュが古くなった際に発動する。
