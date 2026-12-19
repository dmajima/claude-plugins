# HTML 変換の環境構築

Python 3.9 以上と venv を使用する。固定版の [HTML 用依存定義](../../../references/scripts/setup/requirements-html.txt) は Markdown、Pygments、rcssmin、rjsmin、Pillow のみ。初回はパッケージ取得やビルドが必要になる場合がある。取得できなければ不足を報告し、システム環境にインストールしない。

以下で `TASK` は対象プロジェクト内の作業フォルダ、`PLUGIN` は `SKILL.md` のあるディレクトリの 2 階層上の絶対パス。シェル変数は呼び出し側で設定し、値を引用する。再開時は既存の当該タスク用 venv を確認して再利用する。

## PowerShell

```powershell
& chcp.com 65001 | Out-Null; [Console]::InputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8;
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'
bash "$PLUGIN/references/scripts/setup/setup_venv.sh" -WorkDir "$TASK/workspace" -RequirementsPath "$PLUGIN/references/scripts/setup/requirements-html.txt"
```

Windows の Git Bash で作った venv は `$TASK/workspace/.venv/Scripts/python.exe`、Unix は `$TASK/workspace/.venv/bin/python` を `PY` とする。

## Bash

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/references/scripts/setup/setup_venv.sh" -WorkDir "$TASK/workspace" -RequirementsPath "$PLUGIN/references/scripts/setup/requirements-html.txt"
```

PowerShell は `$LASTEXITCODE`、Bash は終了コードを確認し、0 以外なら次の処理を行わない。`PY` はホストに合わせて設定する。中間ファイルは `workspace/`、任意の入力コピーは `inputs/` に置く。venv は引き継ぎ対象外。別の環境では作り直す。
