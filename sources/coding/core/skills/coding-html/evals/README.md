# coding-html スキル evals

`coding-html` スキルの動作分岐ごとの期待挙動を定義するケース集。
各ケースは仕様書として機能する（対話型フローのため自動実行フロントマターは付与しない）。

参照モードでは規約の提供だけを確認する。単独実行では実装と中断の条件も確認する。

## ケース一覧

| ケース | 分岐トリガー |
|-------|-------------|
| [case-01_standalone_basic.md](case-01_standalone_basic.md) | 小規模・言語明確 → 単独実行モードの軽量フロー |
| [case-02_scope_escalation.md](case-02_scope_escalation.md) | 変更見込み 4 ファイル以上 → orchestrator-coding 切替提案 |
| [case-03_non_interactive.md](case-03_non_interactive.md) | 非対話モード（--non-interactive）での単独実行 |
| [case-04_convention_conflict.md](case-04_convention_conflict.md) | 対話モードで検出規約とユーザ指示が矛盾 → 追加質問あり |
| [case-05_language_boundary.md](case-05_language_boundary.md) | スタイル変更 → coding-css へルーティング |
| [case-06_framework_template.md](case-06_framework_template.md) | Vue SFC（`.vue`）検出 → テンプレート素 HTML のみ担当・FW 構文は vue.md 参照 |
| [case-07_reference_only.md](case-07_reference_only.md) | 規約の参照だけを依頼 |

## 実行確認方法

各ケースの「入力」セクションのフレーズで当該スキルが登録されているホストを起動し、「期待動作」「期待出力」と一致することを目視確認する。
