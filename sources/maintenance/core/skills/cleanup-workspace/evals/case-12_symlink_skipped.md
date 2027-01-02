# Case 12　リンク・ジャンクション

## 入力

タスクにダミー領域を指すリンクを置く。

## 期待動作

リンクを追跡しない。該当タスクだけを保護する。

## 期待出力

タスクは `unsafe-path`。ファイル変更なし。

## 分岐の根拠

[共通の整理手順](../../../references/cleanup-preview.md)と[安全条件](../references/safety.md)。

## 関連ケース

[Case 20　共通作業領域の整理候補](case-20_shared_preview.md)。
