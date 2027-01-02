# usage-report の評価

合成したログだけを用いて両ホストの集計と停止条件を検証する。利用者の履歴や実端末のクリップボードには触れない。

## ケース一覧

| ケース | 検証内容 |
|---|---|
| [case-01](case-01_interactive_report.md) | 対話で表示して終了 |
| [case-02](case-02_non_interactive_report.md) | 非対話で累計を集計 |
| [case-03](case-03_unknown_session.md) | ID 不明で停止 |
| [case-04](case-04_malformed_id.md) | 不正なセッション識別子 |
| [case-05](case-05_anonymous_handoff.md) | 匿名化して引き継ぐ |
| [case-06](case-06_copy_explicit.md) | 利用者によるコピーの明示選択 |
| [case-07](case-07_recalculate.md) | 同一セッションの再集計 |
| [case-08](case-08_decreasing_counter.md) | 減少する累計値 |
| [case-09](case-09_title_opt_in.md) | タイトルの明示選択 |
| [case-10](case-10_other_host.md) | 記録の無いホストで、今のセッションを頼まれる |

## ローカルの自動検証

リポジトリのルートを `--scope-root` にして `run_evals.py` を使う。対象は [case-04 不正なセッション識別子](case-04_malformed_id.md)。Node.js 24 以上で、指定された検証コマンドだけを実行する。外部の連携操作やユーザー設定の変更は行わない。
