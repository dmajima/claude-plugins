# HTML 変換の環境構築

Python 3.11 以上と venv を使用する。準備のスクリプトは Node.js 24 以上と Bash 4 以上で動く。[HTML 用依存定義](../../../scripts/setup/requirements-html.txt) は Markdown、Pygments、Pillow のみで、版と SHA-256 を固定してある。初回はパッケージの取得が必要になる（ビルドはしない）。取得できなければ不足を報告し、システム環境にインストールしない。

以下の `PLUGIN` と `SESSION_DIR` は[共通手順](../../../references/workspace.md)のとおり。シェル変数は呼び出し側で設定し、値を引用する。再開時は既存の当該タスク用 venv を確認して再利用する。作業先が Git の管理下にないフォルダなら、命令の末尾に `--outside-git` を付ける。Node.js を使えなければ、共通手順の「Node.js を使えないとき」のとおり、手で作る。

## PowerShell

```powershell
& chcp.com 65001 | Out-Null; [Console]::InputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8;
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'
& "<Git for Windows の bin\bash.exe の絶対パス>" "$PLUGIN/scripts/_shared/venv/setup_venv.sh" -WorkDir "$SESSION_DIR/workspace" -RequirementsPath "$PLUGIN/scripts/setup/requirements-html.txt" -MinPythonVersion 3.11
```

`bash` とだけ書くと、PowerShell では WSL の `bash.exe` が先に見つかり、パスを読めずに止まる。

Windows の Git Bash で作った venv は `$SESSION_DIR/workspace/.venv/Scripts/python.exe`、Unix は `$SESSION_DIR/workspace/.venv/bin/python` を `PY` とする。

## Bash

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" -WorkDir "$SESSION_DIR/workspace" -RequirementsPath "$PLUGIN/scripts/setup/requirements-html.txt" -MinPythonVersion 3.11
```

PowerShell は `$LASTEXITCODE`、Bash は終了コードを確認し、0 以外なら次の処理を行わない。`PY` はホストに合わせて設定する。中間ファイルは `workspace/`、任意の入力コピーは `inputs/` に置く。venv は引き継ぎ対象外。別の環境では作り直す。

## 削除スクリプト（今回作成した不要な venv に限る）

プレビューだけでは削除されない。今回作成し後続で使わない環境だけ、所有元と対象を照合し、削除の承認後に `--apply` を付けて再実行する。「消した:」の表示を確認する。PowerShell では、上と同じ `bash.exe` で起動する。

```bash
bash "$PLUGIN/scripts/_shared/venv/teardown_venv.sh" -WorkDir "$SESSION_DIR/workspace"
```
