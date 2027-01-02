# 環境構築

## 依存パッケージ

| パッケージ | 用途 |
|-----------|------|
| `python-docx` | Word ファイル生成 |

プラグイン共有の[依存の一覧](../../../scripts/setup/requirements.txt)を使用する。準備のスクリプトが自動で読む。

## venv 構築

[共通手順](../../../references/work.md)の `SESSION_DIR`、`PLUGIN`、`SKILL_DIR` を設定する。`WORD_WORK` はこの作業で `meeting-minutes` が所有する環境の作業先とする。外部取得した会議や他プラグインからの引き継ぎでは [Markdown](../../md-renderer/references/setup.md) と同じ `$SESSION_DIR/workspace/meeting-minutes/workspace` を使う。ローカル入力の単独作業なら `$SESSION_DIR/workspace` を使える。再開時は記録した同じ場所を照合する。取得用の環境は使用・変更・撤去しない。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" \
  -WorkDir "${WORD_WORK:?}" -MinPythonVersion 3.11
```
`$SESSION_DIR` は対象プロジェクトの `.agent/.local/work/{yyyyMMdd_nn_summary}/`。再開時は指定された進捗を使う。[作業 ID を採れないとき](../../../references/work.md#作業-id-を採れないとき)は、その節で決めた作業先のフォルダを使う。作業先がリポジトリの外のときだけ、上のコマンドの末尾に `--outside-git` を付ける。Node.js か Bash を使えなければ、準備できないので Word は作れない。同じ節のとおり進める。

成功後、`$WORD_WORK/.venv` 内の Python を `PY` に設定し、`python-docx` を読み込めることを確認する。失敗時は停止する。整形やローカルの Markdown のために、依存を入れずに（`--no-packages`）準備した環境が同じ作業に残っているときは、上のコマンドの末尾に `--install-existing` を付けて依存を入れる。

## venv 削除（今回作成し不要になったもののみ）

同じ `WORD_WORK` で対象をプレビューする。今回作成した環境が不要であることと所有印を確認し、削除の承認後にだけ同じコマンドの末尾に `--apply` を付ける。既存の環境、Markdown 出力や再開に使う環境は保持する。作業先がリポジトリの外なら、`--outside-git` も付ける。

```bash
bash "$PLUGIN/scripts/_shared/venv/teardown_venv.sh" \
  -WorkDir "${WORD_WORK:?}"
```
