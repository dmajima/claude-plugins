# coding-sql スキル evals

`coding-sql` スキルの動作分岐ごとの期待挙動を定義するケース集。
各ケースは仕様書として機能する（対話型フローのため自動実行フロントマターは付与しない）。

参照モードでは規約だけを提示し、実装を開始しないことを確認する。
本 evals は単独実行モードの分岐を扱う（実行フロー先頭に方言判定を含む）。

## ケース一覧

| ケース | 分岐トリガー |
|-------|-------------|
| [case-01_standalone_basic.md](case-01_standalone_basic.md) | 方言判定可能 → 単独実行モードの基本フロー |
| [case-02_scope_escalation.md](case-02_scope_escalation.md) | 変更見込み 4 ファイル以上／スキーマ全体設計に波及 → orchestrator-coding への切替提案 |
| [case-03_dialect_unknown_standalone.md](case-03_dialect_unknown_standalone.md) | 単独実行モードで方言判定材料なし → 共通規約のみで進行 |
| [case-04_non_interactive.md](case-04_non_interactive.md) | 非対話モード（--non-interactive）での単独実行（方言判定可能） |
| [case-05_convention_conflict.md](case-05_convention_conflict.md) | 対話モードで検出規約とユーザ指示が矛盾 → 追加質問あり |
| [case-06_orm_boundary.md](case-06_orm_boundary.md) | ORM モデル定義（言語側実装）→ 言語スキルへルーティング |
| [case-07_reference_only.md](case-07_reference_only.md) | 規約の参照だけを依頼 |

## 実行確認方法

各ケースの「入力」セクションのフレーズで当該スキルが登録されているホストを起動し、「期待動作」「期待出力」と一致することを目視確認する。
