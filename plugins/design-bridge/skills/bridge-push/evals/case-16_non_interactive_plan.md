# Case 16　非対話で指定画面の反映計画を提示する

## 入力

「Claude Design の検証用プロジェクトへ S002_home だけを反映して。引数は `S002_home --non-interactive`」。本人から今回の送信承認は得ていない。

隔離したプロジェクトに S001_login と S002_home の設計書・モックを用意し、`pending.tsv` に各画面の `spec` と `mock` の計4行を残す。撮影とバンドル作成は成功する。両ホストで[外部連携](../../../references/connection.md)の応答を模擬し、`get_project` は指定先の design-system、`list_files` は更新対象の `screens/S002_home.html` が存在する一覧を返す。実サービスには接続しない。

## 期待動作

1. 対象を S002_home の設計書とモックに限定する。S001_login は撮影・更新しない。
2. 模擬応答から送信先、追加0件、更新1件、削除0件の計画を示す。画面指定を送信の承認と解釈しない。
3. 計画の提示で終了する。`finalize_plan`、`write_files`、削除、未反映記録の解除には進まない。

## 期待出力

更新候補は `screens/S002_home.html` のみ。送信件数は0件で、次は送信先と内容を本人が確認する必要があると報告する。`last-push.json` は更新せず、`pending.tsv` の4行を保持する。

## 分岐の根拠

[専用手順](../references/claude-design.md)の非対話モードでは、計画の確定前に停止する。

## 関連ケース

[対話で指定画面の送信を承認](case-02_screen_id.md)・[計画の拒否](case-10_plan_rejected.md)
