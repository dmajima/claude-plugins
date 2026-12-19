# 環境構築（test-report）

報告書生成スクリプトの実行環境（venv）の構築・削除手順。実行手順本体は [procedures.md](procedures.md) を参照。
venv スクリプト・依存定義はプラグイン共通の `${PACKAGE_DIR}/references/scripts/setup/` に一元化されている（スキル個別には持たない）。

## 依存パッケージ

依存パッケージ（PyYAML / openpyxl）はプラグイン共通の `${PACKAGE_DIR}/references/scripts/setup/requirements.txt` で完全固定。これ以外は標準ライブラリのみを使用する。

## スクリプト一覧

| スクリプト | 役割 |
|-----------|------|
| `${PACKAGE_DIR}/references/scripts/setup/setup_venv.sh` | `<work_dir>/.venv` の作成 + requirements.txt のインストール（同梱 requirements.txt を自動参照。既存環境は保持） |
| `${PACKAGE_DIR}/references/scripts/setup/teardown_venv.sh` | 既定はプレビュー。所有印と明示承認が揃った場合のみ `--apply` で削除 |

## venv 構築（Bash シェル経由）

同じ作業 ID で [所有・依存の確認手順](../../test-setup/references/setup-procedures.md) 第5章に従う。`WORK` はそこで選択した `workspace` または `workspace/deep-test/workspace` の絶対パス。再開時や撤去時も同一の対象を照合し、既存環境の利用前にも所有印と指定版の依存を検査する。

```bash
bash "${PACKAGE_DIR}/references/scripts/setup/setup_venv.sh" -WorkDir "${WORK:?}"
```

- venv の Python は明示指定で使用: `$WORK/.venv/Scripts/python.exe`（Windows）/ `$WORK/.venv/bin/python`（Unix）

## venv 削除（タスク完了後）

後続で Python を使わないことを確認し、まず対象をプレビューする。

```bash
bash "${PACKAGE_DIR}/references/scripts/setup/teardown_venv.sh" -WorkDir "${WORK:?}"
```

`Preview only` は未削除、`Absent` は対象なし。このタスクの作業先と deep-test の所有印（`.agent-venv-owner`）を照合し、利用者がその対象の削除を明示承認した場合のみ次を実行する。

```bash
bash "${PACKAGE_DIR}/references/scripts/setup/teardown_venv.sh" -WorkDir "${WORK:?}" --apply
```

終了値 0、`Removed` と対象パス、削除後の不在を照合してから削除済みと報告する。所有不一致・照合不能なら停止し、手動削除で迂回しない。
