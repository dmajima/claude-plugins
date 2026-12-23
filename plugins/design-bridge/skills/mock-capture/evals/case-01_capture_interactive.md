# Case 01: 撮影（対話、既存の画像なし）

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「S001_login のモックを画像で確認したい」 |
| 引数 | 作業 ID と画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | 撮影環境があり、`verify` が通る。作業 ID `20261223_01_login` の `progress.md`、`specs/screens/S001_login.md`、`mocks/S001_login.html`（`mocks/` 内の CSS と画像だけを参照）がある。`specs/assets/` に画像はない |

## 期待動作

### Phase 1: 対象と機密の確認
- `progress.md` の目的と対象を確かめる
- モックと参照する CSS と画像に共有できない内容がないかを確かめる

### Phase 2: 撮影
- `run_via_job.sh` に案件の絶対パス、作業 ID、`--screen S001_login` を渡して実行する
- Python を直接起動しない

### Phase 3: 報告
- 書いた画像の相対パス、返した要求と止めた要求の件数、切り詰めの有無を伝える
- `progress.md` に画像と結果を記録する
- 設計書に画面イメージの参照がなければ、追加する差分を示して確認する

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `specs/assets/S001_login.png` |
| 変更ファイル | 作業の `progress.md`、`capture-log.jsonl`（1 行追記）。承認された場合だけ設計書 |
| 外部への接続 | なし |
| 標準出力（要約） | 書いた画像と件数 |
| 終了状態 | 成功（終了コード 0） |

## 分岐の根拠

撮影環境の確認が通り、出力先に画像がないので、確認を挟まずに書く（[撮影の手順](../references/procedures.md)の 3 と 6）。

## 関連ケース

- [case-02](case-02_capture_non_interactive.md): 同じ状態の非対話
- [case-07](case-07_replace_existing_image.md): 既存の画像がある場合
