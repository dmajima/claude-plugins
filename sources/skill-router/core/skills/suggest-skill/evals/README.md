# 手動推薦の評価

[検索範囲・拒否条件の確認](case-01_local.md) はホストごとに独立した合成カタログで実施する。

## ケース一覧

| ケース | 検証内容 |
|---|---|
| [case-01](case-01_local.md) | 対象を限定した手動推薦 |
| [case-02](case-02_command_alias_claude.md) | 操作名による手動検索（claude） |
| [case-03](case-03_command_alias_codex.md) | 操作名による手動検索（codex） |
| [case-04_unknown_host.md](case-04_unknown_host.md) | 対象ホスト不明 |
| [case-05](case-05_mixed_catalog.md) | 参照先の形が混ざったカタログ |
| [case-06](case-06_operation_unavailable.md) | 自動推薦の無い配布先で、その操作を頼まれた |

## ローカルの自動検証

リポジトリのルートを `--scope-root` にして `run_evals.py` を使う。対象は [case-02 操作名による手動検索（claude）](case-02_command_alias_claude.md)、[case-03 操作名による手動検索（codex）](case-03_command_alias_codex.md)。Node.js 24 以上で、指定された検証コマンドだけを実行する。外部の連携操作やユーザー設定の変更は行わない。
