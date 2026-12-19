# 自動検査の実行と結果の扱い

## 準備

どちらのホストも対象の extension-toolkit のルートを TOOLKIT、対象リポジトリの絶対パスを REPO、対象を TARGET、比較元コミットを BASE とする。WORK は選択した進捗と同じタスクの `workspace`。利用者設定の変更や別ホストの導入は不要。Git、Node.js、Bash、Python 3.11 以上と PyYAML が必要。jq はフック通知用。

初回に限り、作成先と依存を確認してから [セットアップ](../../environment-setup-toolkit/SKILL.md) を実行する。

```bash
bash "$TOOLKIT/references/scripts/setup/setup_venv.sh" -WorkDir "$WORK" -MinPythonVersion 3.11
```

既存環境は保持する。依存を確かめ、不足時は対象と変更内容の承認後にだけ `--install-existing` で補う。通常のレビュー終了時に撤去しない。引継ぎの要否を確認した上で、所有印付き環境に限り撤去プレビューと個別の承認を経る。

## 実行

Bash から呼ぶ。PY は Windows では WORK 内の `.venv/Scripts/python.exe`、それ以外では `.venv/bin/python` の絶対パス。Windows の PowerShell からはジョブ内で Bash を呼ぶ。前回結果と異なる出力名を割り当てる。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
"$PY" -I -B "$TOOLKIT/skills/extension-review/references/scripts/checks/run_checks.py" --target "$TARGET" --scope-root "$REPO" --base "$BASE" --output "$WORK/checks_result.json"
```

マニフェストと配布範囲も検査する。こちらはマーケットプレイス全体が対象。

```bash
node "$TOOLKIT/references/scripts/native/check.mjs" --root "$REPO"
```

## 判定

- 終了値 0 は処理成功。1 は検査エラー、2 は引数不備。JSON 欠落、失敗・省略は合格に数えない。標準エラーの警告も記録する。
- `checks`、`counts`、`version_check` で実施件数と比較範囲を確認。基準未指定時は origin/main、main の順で探索する。解決不能なら明示して再実行する。過去の変更と今回の未コミット差分を分ける。
- `issues` を実ファイルと突合する。YAML と JSON、単体 TOML、明示配置を含むコマンド、8節、文字数、リンク、スクリプト配置・実行例、秘匿情報の候補を確認。値そのものは報告しない。
- 誤検出、対象外、未確認を区別し、根拠を項目別に残す。機械検査だけでは両ホストの探索、権限、成果物、進捗の再開は保証できない。[チェックリスト](checklist-selection.md) と隔離試験を併用する。
