# case-21　認証情報入り URL の拒否

## 入力

`sync-map-set` に合成の利用者名を含む `https://user@example.invalid/team/config` を渡す。

## 期待動作

登録前に拒否する。入力した URL を進捗に残さない。

## 期待出力

認証情報を含まない URL の指定を案内。保存と取得はない。

## 分岐の根拠

登録できるのは対応形式で認証情報を含まない URL。

## 関連ケース

[case-27](case-27_invalid_url_branch_b.md)
