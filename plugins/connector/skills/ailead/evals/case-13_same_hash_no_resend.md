# case-13: 再抽出したハッシュが拒否済みの既知ハッシュと同じ（再送しない）

## 入力

```
ailead の共有リンクからデータを取得して
https://dashboard.ailead.app/share/<有効な share-key>
```

## 前提条件

- 共有リンクが有効（期限内）
- 既知ハッシュが、再抽出の対象のコード（`BAD_REQUEST`（HTTP 400）、`PERSISTED_QUERY_NOT_FOUND` または `CLIENT_CODE_OUT_OF_DATE`）で拒否される
- JS チャンクから抽出した operationHash が、拒否された既知ハッシュと同じ（ハッシュは失効しておらず、別の理由で拒否されている）

## 期待される動作

### Phase 1-2: URL 確認・作業領域準備
- 通常通り実行

### Phase 3: データ取得
- stdout に `Known hashes failed. Extracting from JS chunk...` と `New hash: <ハッシュ>` が出る
- stderr に `ERROR: The operationHash in the JS chunk (<先頭 16 文字>...) is the same as a known hash that was already rejected. The cause is likely not a stale hash.` を出力する
- 同じハッシュで再送せず（GraphQL の呼び出しは既知ハッシュの分だけ）、exit 1 で終了する

### Phase 4: 結果報告
- ハッシュの失効ではない理由で拒否されている可能性が高いことを報告する（ailead 側のリクエスト形式・API 仕様の変更など）
- 既知ハッシュの更新では解決しないため、`references/api-spec.md` のリクエスト形式の見直しが必要になりうることを伝える

## 期待される出力

| ファイル | 期待値 |
|---------|-------|
| `workspace/` 配下 | なし（エラーのため出力しない） |
| stderr | `ERROR: The operationHash in the JS chunk (...) is the same as a known hash that was already rejected. ...` |
| 終了状態 | 失敗（exit 1） |

## 確認方法

実サーバでは意図して起こせないため、外部通信なしのオフライン検証（`references/scripts/evals/verify_offline.py`）の S32 で確認する。

## 分岐根拠

`fetch_share.py` の `main()` は、JS チャンクから再抽出したハッシュが `KNOWN_HASHES` に含まれる場合、拒否されたハッシュと同じ値で再送しても同じ結果になるため、再送せずに `sys.exit(1)` で終了する。
`BAD_REQUEST` はハッシュの失効以外の理由でも返りうるため、この分岐で無駄な再送を防ぐ。

## 関連ケース

- `case-02_hash_outdated.md`（再抽出したハッシュが新しく、取得に成功するケース）
- `case-10_js_extraction_failure.md`（再抽出そのものに失敗するケース）
