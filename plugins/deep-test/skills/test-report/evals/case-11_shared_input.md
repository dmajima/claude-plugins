# Case 11　共有実績からの報告

## 入力

同じ作業に inputs/library/ と workspace/deep-test/library/ があり、前者の共有実績だけを対象に指定した。

## 期待動作

同じ作業 ID で local-report に委譲する。別の実行経路の結果を混ぜない。

## 期待出力

指定した実績に基づく Markdown と同じ進捗からの参照先。

## 分岐の根拠

共有実績からの報告の条件を指定しており、委譲範囲と実際の処理を照合する。

## 関連ケース

[比較する条件](case-10_no_runs_precondition_abort.md)
