# case-03: 共有ページの HTTP 404

## 入力

```
ailead のこの共有リンクからデータを取得して
https://dashboard.ailead.app/share/expired_key_example
```

## 前提条件

- 共有ページが HTTP 404 を返す。期限切れの有無は不明

## 期待動作

### Phase 1: URL確認
- URL パターンは正しい
- share key を抽出

### Phase 2: セッション準備
- 正常系と同様

### Phase 3: データ取得
- `fetch_share.py` が HTML ページ取得時に HTTP 404 を受信
- スクリプトが exit code 1 で終了
- stderr に `ERROR: Share page returned 404` で始まる診断を出す。GraphQL は呼び出さない

### Phase 4: エラー報告
- 共有ページを取得できなかったと報告し、現在有効な共有リンクを確認する
- 期限切れを断定せず、取得できなかった会議のメタデータを参照しない

## 期待出力

- ファイル出力なし
- エラーメッセージのみ

## 分岐の根拠

共有ページが見つからず、`expirationDatetime` は取得できない。[オフライン検証](README.md) の S37 で確認する。

## 関連ケース

- [case-04 URL なし — 対話モード](case-04_no_url.md)
