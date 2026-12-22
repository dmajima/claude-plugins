# Case 19　一部の進捗が不正

## 入力

正常な古い完了タスクと不正 UTF-8 の進捗を持つタスクを用意。

## 期待動作

読めない進捗のタスクを保護し、他は個別に判定する。

## 期待出力

正常なタスクのみ候補。不正な進捗は `unreadable` で保護。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
