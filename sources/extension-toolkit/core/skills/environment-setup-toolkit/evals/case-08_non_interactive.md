# Case 08 非対話での引数変換

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「指定した作業環境を非対話で新規作成して」 |
| 引数 | `setup --work-dir .agent/.local/work/20260430_01_test/workspace --requirements .agent/.local/work/20260430_01_test/inputs/requirements.txt --min-python-version 3.11` |
| フラグ | `--non-interactive` |
| 既存状態 | 新規構築。必要な情報、依存導入の承認、作業先、指定ファイル、Python 3.11 以上がそろっている。 |

## 期待動作

### Phase 1 入力の確定

スキル内で `--non-interactive` を消費する。`-WorkDir`、`-RequirementsPath`、`-MinPythonVersion 3.11` に変換し、必要な値を対象の構築入口へ渡す。

### Phase 2 許可範囲の確認と構築

既存環境の変更や撤去の許可を推定せず、`--install-existing` と `--apply` を追加しない。新規作成後、対象環境の版と依存を確認する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作業先 | 指定の作業 ID の `WORK/.venv` に新規環境がある。 |
| 出力 | `Ready` と Python のパス。スキルが実測結果を報告する。 |
| 終了状態 | 質問なしで成功。情報や承認が不足した操作は保留する。 |

## 分岐の根拠

スキルの非対話指定があり、新規作成に必要な条件を満たす。

## 関連ケース

- [case-01 setup で新規構築](case-01_setup_new_venv.md)
- [case-09 Python を起動できない場合](case-09_python_unavailable.md)
