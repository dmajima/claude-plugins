# 環境構築

## 依存パッケージ

プラグイン共有の `references/scripts/setup/requirements.txt` を使用する。
transcript-converter 固有の追加依存はない。

## venv 構築

[共通手順](../../../references/work.md)の `SESSION_DIR`、`PLUGIN`、`SKILL_DIR` を設定する。以下は個別処理用。ローカル Markdown だけなら外部依存は不要なので使用しない。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
bash "$PLUGIN/references/scripts/setup/setup_venv.sh" \
  "$SESSION_DIR/workspace"
```
`$SESSION_DIR` は対象プロジェクトの `.agent/.local/work/{yyyyMMdd_nn_summary}/`。再開時は指定された進捗を使う。

成功後、作業用 venv に合わせて `PY` を設定する。失敗時は停止する。

## venv 削除（今回作成し不要になったもののみ）

次のコマンドで対象をプレビューする。今回の作業で作成した環境が不要になり、削除する場合だけ、同じコマンドの末尾に `--apply` を付ける。既存の環境や再開に必要な環境は保持する。

```bash
bash "$PLUGIN/references/scripts/setup/teardown_venv.sh" \
  "$SESSION_DIR/workspace"
```
