# 環境構築

## 依存パッケージ

プラグイン共有の[依存の一覧](../../../scripts/setup/requirements.txt)を使用する。準備のスクリプトが自動で読む。
transcript-converter 固有の追加依存はない。

## venv 構築

[共通手順](../../../references/work.md)の `SESSION_DIR`、`PLUGIN`、`SKILL_DIR` を設定する。以下は個別処理用。[ローカル Markdown](../../../references/local-minutes.md) だけなら、その手順で環境を用意するので使用しない。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" \
  -WorkDir "$SESSION_DIR/workspace" -MinPythonVersion 3.11
```
`$SESSION_DIR` は対象プロジェクトの `.agent/.local/work/{yyyyMMdd_nn_summary}/`。再開時は指定された進捗を使う。[Git の外](../../../references/work.md#git-の外で使うとき)では利用者が指定したフォルダで、上のコマンドの末尾に `--outside-git` を付ける。

成功後、作業用 venv に合わせて `PY` を設定する。失敗時は停止する。ただし、整形と Markdown の出力は標準ライブラリだけで動くので、依存の導入だけが失敗したときは、作られた環境で続けてよい。

## venv 削除（今回作成し不要になったもののみ）

次のコマンドで対象をプレビューする。今回の作業で作成した環境が不要になり、削除する場合だけ、同じコマンドの末尾に `--apply` を付ける。既存の環境や再開に必要な環境は保持する。Git の外では `--outside-git` も付ける。

```bash
bash "$PLUGIN/scripts/_shared/venv/teardown_venv.sh" \
  -WorkDir "$SESSION_DIR/workspace"
```
