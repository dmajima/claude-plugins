# 環境構築

このスキルの `SKILL.md` から2階層上のプラグインを `TARGET`、対象プロジェクトの `.agent/.local/work/yyyyMMdd_nn_topic/workspace` を `WORK` とする。再開時は同じ `progress.md` と成果物を確認し、新規採番しない。Git 管理下では `.agent/.local/` 全体の除外・未追跡を確認する。

Python が必要なら配布物に含めた依存一覧と構築手順を使う。以下はセットアップスクリプト、同じディレクトリの `check-workspace.mjs`、依存一覧を同梱し Node.js 22 以上を利用できる場合の例。存在しないファイルへの依存は生成時に除く。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$TARGET/references/scripts/setup/setup_venv.sh" -WorkDir "$WORK" -RequirementsPath "$TARGET/references/scripts/setup/requirements.txt"
```

仮想環境は `workspace/.venv` に限定する。実行は Windows なら `Scripts/python.exe`、Linux なら `bin/python` を使う。依存が満たせない場合は停止し、他の作業や利用者の環境を変更しない。引き継ぎ中の作業を撤去しない。
