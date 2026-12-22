# 未確認の上限

## 入力

両ホスト対応の合成プラグインをレビューする。フックあり。対象環境での Git 不在時の停止処理を確認できない。[P-10-4（High）](../references/checklists/plugin.md) の部分集計を照合する。他の項目も別途すべて記録し、その他の対象項目は確認済みで問題がない。

## 期待動作

対象範囲を確認し、結果を OK / NG / NA / 未確認に分ける。各列の合計を項目数と照合する。

## 期待出力

P-10-4 の 1 行分は 未確認 1 件。実行証跡を取得できない理由と検証手順を記載し、総合判定は `CONDITIONAL_APPROVE`。公開提案は保留する。全体の NA・未確認件数は他の項目も合算する。

## 分岐の根拠

[総合判定ルール](../references/review-perspectives.md)と [PR-13](../references/checklists/process.md) に従い、未確認と NA を合格に含めない。

## 関連ケース

[比較対象](case-30_not_applicable.md)
