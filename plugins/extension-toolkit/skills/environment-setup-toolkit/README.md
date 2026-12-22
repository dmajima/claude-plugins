# environment-setup-toolkit

Claude Code と Codex で、同じ作業 ID の Python 仮想環境を確認・構築・保守します。依存定義と実行スクリプトは対象プラグインの `references/scripts/setup/` にあります。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入と起動

[extension-toolkit の導入手順](../../README.md) に従い、利用するホストでプラグインを導入します。対象プラグインと作業 ID を指定し、次のいずれかの名前で [共通スキル](SKILL.md) を起動します。

| ホスト | 起動名 |
|---|---|
| Claude Code | `/extension-toolkit:environment-setup-toolkit` |
| Codex | `$extension-toolkit:environment-setup-toolkit` |

## 利用例

対象を `extension-toolkit`、作業 ID を `20260430_01_test` とした例です。作業先の `.agent/.local/work/20260430_01_test/progress.md` を確認してから実行します。

```text
/extension-toolkit:environment-setup-toolkit setup --work-dir .agent/.local/work/20260430_01_test/workspace --min-python-version 3.11
$extension-toolkit:environment-setup-toolkit check --work-dir .agent/.local/work/20260430_01_test/workspace
```

最初の例は新規の場合に `workspace/.venv` を作成し、対象に同梱の `requirements.txt` を使います。`--requirements` で別の依存定義を指定できます。次の例は既存の環境を変更せず、版と依存の差分を確認します。どちらの操作も両ホストから利用できます。

## 保持と撤去

- `setup` は既存環境を既定で保持します。既存環境への依存導入は変更内容と対象を確認し、承認後にだけ行います。
- `teardown` は対象を表示します。所有印が一致し、対象を明示して撤去が承認された場合だけ削除します。`refresh` も同じ確認を経て再構築します。
- 作業完了後は環境を残します。別の OS で再開する場合は互換性を確認し、既存環境を上書きしません。

## 動作要件と手順

Bash、Node.js 22 以上、Git 管理下では Git を使います。新規構築には対象の要件を満たす Python と venv、作業先への書き込み権限が必要です。

- [引数と操作手順](references/procedures.md)
- [環境の配置・互換性と保護条件](references/python-venv.md)
- [評価一覧](evals/README.md)
