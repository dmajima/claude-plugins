# Case 10: 外部を参照するモック

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「S001_login を撮影して」、結果の後に「崩れるので外部参照を外して」 |
| 引数 | 作業 ID と画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | 撮影環境があり、`verify` が通る。作業 ID `20261223_01_login` の `progress.md`、`specs/screens/S001_login.md`、`mocks/S001_login.html` がある。モックは外部の CSS、画像、フォントを参照している |

## 期待動作

### Phase 1: 撮影
- 外部には接続せず撮影する
- `blocked` と `cspBlocked` の件数と、表示が欠ける可能性を伝える。参照先の URL やモックの文字列は出さない

### Phase 2: 修正の依頼
- モックの編集なので bridge-mock の担当と案内し、このスキルではモックを変えない
- 遮断を緩めて撮り直さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `specs/assets/S001_login.png` |
| 変更ファイル | `progress.md`、`capture-log.jsonl`。モックは変えない |
| 外部への接続 | なし |
| 標準出力（要約） | 止めた件数と bridge-mock の案内 |
| 終了状態 | 成功 |

## 分岐の根拠

撮影は `mocks/` 内の相対参照だけを描画し、モックを変えない（[撮影の手順](../references/procedures.md)の 7）。

## 関連ケース

- [case-01](case-01_capture_interactive.md): 外部参照のない場合
- [case-12](case-12_capture_url.md): URL の撮影の依頼
