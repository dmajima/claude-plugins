# plugin-updater

[導入手順](../../README.md) を確認し、スキルに続けて `update --dry-run` または `update-all --dry-run` を明示します。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 利用方法

Claude Code では `/maintenance:plugin-updater update --dry-run`、Codex では `$maintenance:plugin-updater update --dry-run` を指定します。

「このプロジェクトで `update --dry-run`」と依頼すると、対象と更新候補を確認できます。変更は適用しません。範囲を限定できない場合は停止します。

[共通の起動条件](SKILL.md) と、[Claude Code](../../references/hosts/claude-code.md) または [Codex](../../references/hosts/codex.md) の手順を確認します。現在のプロジェクトだけに限定する方法がホストによって異なります。対象の拡大や無効化されたプラグインの再有効化は行いません。
