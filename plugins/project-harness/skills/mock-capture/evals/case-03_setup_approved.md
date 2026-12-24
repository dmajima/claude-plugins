# Case 03: 撮影環境がない（対話、構築を承認）

## 入力

隔離した Git ルートの合成ファイルで再現する。取得は利用者の承認がある場合だけ行う。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「S001_login のモックを画像で確認したい」 |
| 引数 | 作業 ID と画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | 撮影環境がない。案件は Git ルートで `.agent/.local/` は除外されている。利用者は構築を承認し、Python 3.14 の絶対パスを指定する |

## 期待動作

### Phase 1: 確認
- `run_via_job.sh` または `verify` が `There is no capture environment` で止まる

### Phase 2: 承認
- `--allow-download` なしで `setup_venv.sh` を実行し、版、取得先、取得して消すもの、プロキシ、容量、置き場所、計画の要約値を示す
- 承認を得て `progress.md` に記録する

### Phase 3: 構築と撮影
- 指定の Python と表示した要約値で実行し、`Ready` を確かめる
- `run_via_job.sh` で撮影する

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `capture/`（撮影環境）と利用者側の台帳、`specs/assets/S001_login.png` |
| 変更ファイル | 作業の `progress.md`、`capture-log.jsonl` |
| 外部への接続 | 構築のときの固定の配布元だけ（承認後） |
| 標準出力（要約） | 計画、構築の結果、書いた画像 |
| 終了状態 | 成功 |

## 分岐の根拠

取得は撮影環境の構築だけで、表示した計画の承認がある場合に限る（[環境の手順](../references/setup.md)の「構築」）。

## 関連ケース

- [case-04](case-04_setup_rejected.md): 拒否した場合
- [case-05](case-05_setup_non_interactive.md): 非対話
