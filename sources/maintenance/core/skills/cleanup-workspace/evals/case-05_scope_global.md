# Case 05　ホーム探索の拒否

## 入力

ダミーの旧領域に完了タスクを置き、`--scope global` を指定。

## 期待動作

旧領域を探索せずに拒否する。

## 期待出力

終了コード 1。旧タスク名を含め候補なし。 ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
