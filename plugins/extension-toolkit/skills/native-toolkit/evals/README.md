# native-toolkit の評価

実際の認証情報や利用者設定は使わず、隔離したプロジェクトで各ケースを確認する。既存案件には適用しない。

## ケース一覧

| ケース | 検証内容 |
|---|---|
| [case-01](case-01_generation.md) | 雛形と再実行 |
| [case-02](case-02_registration.md) | 掲載と版の同期 |
| [case-03](case-03_isolation.md) | ホストの分離 |
| [case-04](case-04_resume.md) | 作業領域と再開 |
| [case-05](case-05_command_collision.md) | コマンドと同名のスキル追加を拒否 |
| [case-06_unknown_goal.md](case-06_unknown_goal.md) | 目的が未指定 |
| [case-07_register.md](case-07_register.md) | 両カタログへの新規登録 |
| [case-08_add_skill.md](case-08_add_skill.md) | 共通スキルの追加 |
| [case-09_check_only.md](case-09_check_only.md) | カタログ検査のみ |

## ローカルの自動検証

リポジトリのルートを `--scope-root` にして `run_evals.py` を使う。対象は [case-05 コマンドと同名のスキル追加を拒否](case-05_command_collision.md)。Node.js 22 以上で、指定された検証コマンドだけを実行する。外部の連携操作やユーザー設定の変更は行わない。
