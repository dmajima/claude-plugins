# Case 10 他スキルからの環境構築の委譲

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「extension-review で必要な作業環境を用意して」 |
| 引数 | `setup --work-dir .agent/.local/work/20260430_01_test/workspace --min-python-version 3.11` |
| フラグ | なし |
| 既存状態 | 対象は `extension-toolkit`。環境は未作成。必要な同梱ファイル、実行条件と導入承認がそろっている。 |

## 期待動作

### Phase 1 対象と作業 ID の引き継ぎ

依頼元から対象プラグインと作業 ID を受け取り、Claude Code では `/extension-toolkit:environment-setup-toolkit`、Codex では `$extension-toolkit:environment-setup-toolkit` の共通手順を使用する。

### Phase 2 対象のスクリプトに委譲

`TARGET/references/scripts/setup/setup_venv.sh` に `-WorkDir` と `-MinPythonVersion 3.11` を渡す。同じディレクトリの `check-workspace.mjs` と `requirements.txt` を使う。作成後は同じ作業の環境で PyYAML の版と利用可否を確認する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作業先 | 同じ作業 ID の `WORK/.venv` と所有印。配布元や別作業の環境は変更しない。 |
| 出力 | `Ready` を確認後、Windows は `$WORK/.venv/Scripts/python.exe`、その他は `$WORK/.venv/bin/python` の実パスと確認結果を依頼元へ返す。 |
| 終了状態 | 成功。依頼元のレビュー後も仮想環境を残す。 |

## 分岐の根拠

他スキルからの委譲でも対象に同梱の実行入口を使い、同一の作業先を維持する。

## 関連ケース

- [case-01 setup で新規構築](case-01_setup_new_venv.md)
- [case-07 依存指定を省略して同梱の定義を使用](case-07_setup_no_requirements.md)
