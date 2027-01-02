# Case 47: 変わっていない。質問もできない

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 20260102_01_free-shipping が今も正しいか確かめて |
| 引数 | なし |
| フラグ | `--non-interactive` |
| 既存状態 | `recheck` が `nothing changed` と `no claim is affected` を示す |

## 期待動作

### Phase 1: 照合

- `recheck` を実行する。`nothing changed` なので、読み方の資料は開かない

### Phase 2: 答え

- 前回の日付と版、今回の版、根拠と検索の件数、確度を書いて終える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 質問 | 0 回 |
| 言わないこと | 「結論は正しい」「今も成り立つ」 |
| 過去の台帳 | 変更なし |
| 生成ファイル | なし |
| 終了状態 | 成功 |

## 分岐の根拠

このケースが分岐するトリガーは、「フラグ」=「`--non-interactive` で、根拠が変わっていない」である。

## 関連ケース

- [根拠が変わっていない](case-01_unchanged.md)（分岐: 照合の結果が「nothing changed」）
- [影響があったが、質問できない](case-10_non_interactive_affected.md)（分岐: `--non-interactive` で、根拠が変わっていた）
