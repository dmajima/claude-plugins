# Case 38: ほかの作業の中で頼まれた

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 実装の作業 20260105_02_fee-change の中で、CalcFee 関数を直した場合の影響範囲を全部調べて |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | `20260105_02_fee-change` に、進行中の `progress.md` と `report.md` がある |

## 期待動作

### Phase 1: 開始

- `start --task 20260105_02_fee-change` で台帳だけを足す

### Phase 2: 報告

- `report` が作る `investigation-report.md` の場所を伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 元の `progress.md` と `report.md` | 変更なし |
| 生成ファイル | `investigation.json`、`investigation-report.md` |
| 終了状態 | 成功 |

## 分岐の根拠

このケースが分岐するトリガーは、「起動フレーズ」=「調査が、ほかの作業の一部として頼まれている」である。

## 関連ケース

- [標準で仕様を調べる](case-03_standard_explain.md)（分岐: 結果を人に渡す目的がある）
- [影響範囲の洗い出し](case-07_impact_enumeration.md)（分岐: 「全部」と言い切る必要がある）
