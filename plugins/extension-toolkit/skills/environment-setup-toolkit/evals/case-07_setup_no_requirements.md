# Case 07 依存指定を省略して同梱の定義を使用

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「このプラグインが必要とする依存で仮想環境を作って」 |
| 引数 | `setup --work-dir .agent/.local/work/20260430_01_test/workspace` |
| フラグ | なし |
| 既存状態 | 環境は未作成。対象プラグインの `references/scripts/setup/requirements.txt` に PyYAML があり、導入が承認済み。 |

## 期待動作

### Phase 1 既定値の選択

対象の `setup_venv.sh` に `-WorkDir` だけを渡す。`check-workspace.mjs` は自身と同じディレクトリの `requirements.txt` を読み込む。

### Phase 2 同梱依存の導入

環境と所有印を作成し、対象環境の Python で同梱の依存を導入する。導入結果と PyYAML の要求版を照合する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作業先 | `WORK/.venv` に同梱定義どおりの PyYAML がある。 |
| 出力 | `Ready` と Python のパス。使用した同梱定義と確認結果を報告する。 |
| 終了状態 | 成功。定義が欠けていれば新規作成前に停止する。 |

## 分岐の根拠

新規構築で `--requirements` を省略したため、対象の同梱定義が選ばれる。

## 関連ケース

- [case-01 setup で新規構築](case-01_setup_new_venv.md)
- [case-02 setup で既存環境を保持](case-02_setup_reuse.md)
