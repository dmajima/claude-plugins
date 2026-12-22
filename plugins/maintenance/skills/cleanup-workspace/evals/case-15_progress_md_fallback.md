# Case 15　進捗が欠落・不明

## 入力

古いタスクで進捗なし、旧書式、コードフェンス内にのみ完了行がある場合を試す。

## 期待動作

フォルダ日時などで代替判定しない。

## 期待出力

順に `missing-progress`、`unknown-status`、`unknown-status` として保護。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
