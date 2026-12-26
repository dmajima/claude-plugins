# Case 32: 旧構成のプラグインをレビューする

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`old-tool` プラグインをレビュー」 |
| 引数 | `old-tool` |
| フラグ | なし |
| 既存状態 | 旧構成。`plugins/old-tool/` に 2 つの manifest、`adapters/` のフックの設定、`references/scripts/` のスクリプトがある。`sources/old-tool/` は無い |

## 期待動作

### Phase 1: 構成を見分ける

`targets.json` が無いので旧構成とする。各チェックリストは「旧構成」の節を使い、「新構成」の節の項目は数に入れない。

### Phase 2: 機械検査

`layout.mjs`・`check.mjs`・`run_checks.py` を使う。`validate` は使えないので、動かさなかったことを不足として扱わない。

### Phase 3: 評価する

- スクリプトが `references/scripts/` にあることを違反としない。`scripts/` へ移すことを求めない。
- プラグインを変えた全てのコミットで版が上がっているかを、`version_check` で見る。
- 新構成への移行は、頼まれていないので指摘にしない。希望があれば `restructure-toolkit` を案内する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 規格の面 | 対象外（旧構成） |
| 設計の面 | 旧構成の決まりで判定する |
| 新構成の置き場を求める指摘 | 0 件 |
| 終了状態 | 完了 |

## 分岐の根拠

`plugins/old-tool/` だけがあり、`sources/old-tool/targets.json` が無い。

## 関連ケース

- [case-02](case-02_plugin_review.md)（新構成）
- [case-42](case-42_frozen_and_source.md)（両方がある場合）
