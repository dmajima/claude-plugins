# Case 01 setup で新規構築

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「指定した依存でこの作業の仮想環境を作って」 |
| 引数 | `setup --work-dir .agent/.local/work/20260430_01_test/workspace --requirements .agent/.local/work/20260430_01_test/inputs/requirements.txt` |
| フラグ | なし |
| 既存状態 | 作業先を確認済み。環境は未作成。指定の通常ファイルと必要な Python があり、依存導入が承認済み。 |

## 期待動作

### Phase 1 引数の変換

`--work-dir` を `-WorkDir`、`--requirements` を `-RequirementsPath` に変換し、対象の `setup_venv.sh` にそれぞれの絶対パスを渡す。

### Phase 2 作成と検証

配置確認後に仮想環境を新規作成する。再検証後に所有印を作り、指定ファイルを使って仮想環境へ依存を導入する。対象の Python で版と依存を確認する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作業先 | `WORK/.venv` に所有印と指定した依存がある。 |
| 出力 | `Ready` と仮想環境の Python のパス。確認した版と依存はスキルから報告する。 |
| 終了状態 | 成功。自動撤去しない。 |

## 分岐の根拠

新規作成で依存定義の明示指定がある。

## 関連ケース

- [case-02 setup で既存環境を保持](case-02_setup_reuse.md)
- [case-07 依存指定を省略して同梱の定義を使用](case-07_setup_no_requirements.md)
