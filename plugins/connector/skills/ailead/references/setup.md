# 環境構築

## venv 構築

Bash、Git、Node.js 22 以上と Python 3.9 以上を用意する。

[実行条件と作業先](../../../references/service-context.md)に従い、対象プロジェクト、明示したタスク ID と `progress.md`、スキルとプラグインの配置を先に確認する。以下の変数はこの確認で解決した絶対パスを使う。

単独なら `FETCH_WORK` に `$SESSION_DIR/workspace` を指定する。別プラグインと分担する場合は `$SESSION_DIR/workspace/connector/workspace` を指定し、主担当だけが同じ進捗に相対パスを残す。再開でも同じ作業先を使う。

```bash
bash "${PACKAGE_DIR}/references/scripts/setup/setup_venv.sh" -WorkDir "${FETCH_WORK:?}" -MinPythonVersion 3.9
```

- venv は `$FETCH_WORK/.venv/` に作成される。成功時に表示された Python を使う
- 新規作成時は[共通の依存定義](../../../references/scripts/setup/requirements.txt)を使う。既存環境は所有者と依存を照合し、再導入するときだけ `--install-existing` を指定する。他の作業やプラグインが作成した環境は使用・変更しない

## 依存パッケージ

| パッケージ | バージョン | 用途 |
|-----------|----------|------|
| `requests` | `>=2.31.0,<3.0.0` | HTTP リクエスト（HTML取得・GraphQL API呼び出し） |

## venv 削除

以下は削除対象を表示するだけである。今回作成した venv であることと、後続工程で使わないことを確認する。削除の承認後に `--apply` を加えて再実行し、`Removed` を確認する。

```bash
bash "${PACKAGE_DIR}/references/scripts/setup/teardown_venv.sh" -WorkDir "${FETCH_WORK:?}"
```
