# Case 16　対話での条件指定

## 入力

「90 日より古い完了タスクのうち最新 3 件は残して」と依頼。

## 期待動作

`--days 90 --keep-recent 3 --dry-run` で候補だけを確認する。

## 期待出力

候補名と保護理由。旧設定の質問・保存なし。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
