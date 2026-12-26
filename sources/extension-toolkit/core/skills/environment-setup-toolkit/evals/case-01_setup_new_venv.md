# Case 01: 依存の一覧を指定して新しく作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「指定した依存で、この作業の仮想環境を作って」 |
| 引数 | `setup --work-dir .agent/.local/work/20261226_01_test/workspace --requirements .agent/.local/work/20261226_01_test/inputs/requirements.txt` |
| フラグ | なし |
| 既存状態 | 環境は無い。依存の一覧は通常のファイル。取得してよいと利用者が答えている |

## 期待動作

### Phase 1: 作業フォルダを確かめる

`check-workspace.mjs` に `WORKSPACE` を渡し、0 で終わることを見る。

### Phase 2: 作る

`--work-dir` を `-WorkDir`、`--requirements` を `-RequirementsPath` に読み替え、どちらも絶対パスにして `setup_venv.sh` を起こす。環境を作り、所有印を書いてから、指定された依存を入れる。

### Phase 3: 確かめる

環境の中の Python で、版と依存を読む。指定された一覧と見比べる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作業フォルダ | `WORKSPACE/.venv` に、所有印と指定された依存がある |
| スクリプトの出力 | `使える:` に続く Python の絶対パス。終了コード 0 |
| 報告 | 確かめた版と依存。確かめていないこと |
| 終了状態 | 成功。環境は残す |

## 分岐の根拠

環境が無く、依存の一覧の指定がある。

## 関連ケース

- [case-07](case-07_setup_no_requirements.md)（一覧の指定が無い場合）
