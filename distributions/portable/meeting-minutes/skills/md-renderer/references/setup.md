# 環境構築

## 依存パッケージ

ローカルの VTT・SRT・TXT から Markdown を生成・再開する場合は [local-minutes](../../../references/local-minutes.md) の `workspace/.venv` を使う。[作業 ID を採れないとき](../../../references/work.md#作業-id-を採れないとき)は、[文字起こしの整形](../../transcript-converter/references/setup.md)で準備した `workspace/.venv` を続けて使う。Node.js か Bash を使えず、環境を準備しなかったときは、同じ節のとおり、端末の Python を `PY` にする。どちらも追加のライブラリは不要なので依存を入れずに準備し、以下の個別処理は行わない。

外部取得した会議の出力では[プラグイン共通の依存定義](../../../scripts/setup/requirements.txt)を使う。準備のスクリプトが自動で読む。md-renderer 固有の追加依存はない。

## venv 構築

[共通手順](../../../references/work.md)に従い、同じ作業 ID の `SESSION_DIR`、`PLUGIN`、`SKILL_DIR` を設定する。単独の `connector:ailead` から引き継いだ場合も、委譲で取得した場合も、議事録用の `workspace/meeting-minutes/workspace/.venv` を使う。取得担当の `workspace/.venv` や `workspace/connector/workspace/.venv` は使用・変更・撤去しない。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
MD_WORK="${SESSION_DIR:?}/workspace/meeting-minutes/workspace"
bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" \
  -WorkDir "${MD_WORK:?}" -MinPythonVersion 3.11
```

準備に成功したら `PY` を Windows では `$MD_WORK/.venv/Scripts/python.exe`、Unix では `$MD_WORK/.venv/bin/python` に設定する。主担当は同じ `progress.md` に環境の相対パスを記録する。入力は `$SESSION_DIR/workspace/minutes.json`、出力は `$SESSION_DIR/minutes.md` のままとする。作業 ID を採れないときは、上のコマンドの末尾に `--outside-git` を付ける。

再開時は入力元、作業 ID と進捗を照合し、同じ `MD_WORK` で準備して `PY` を設定し直す。既存環境は所有者と依存を確認して保持する。依存の再導入を明示した場合だけ `--install-existing` を使う。準備や照合に失敗したら停止する。

## venv 削除（今回作成し不要になったもののみ）

同じ `MD_WORK` で対象をプレビューする。今回作成した環境が不要であることと所有印を確認し、削除の承認後にだけ同じコマンドの末尾に `--apply` を付ける。既存の環境、Word 出力や再開に使う環境は保持する。作業 ID を採れないときは `--outside-git` も付ける。

```bash
bash "$PLUGIN/scripts/_shared/venv/teardown_venv.sh" \
  -WorkDir "${MD_WORK:?}"
```
