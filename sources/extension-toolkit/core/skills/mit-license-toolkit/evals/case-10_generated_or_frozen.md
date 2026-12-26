# Case 10: 生成物か、凍結した旧構成を指定される

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`distributions/codex/report-kit` の LICENSE の年を直して」 |
| 引数 | `--copyright-year 2025-2026 --copyright-holder "Acme Corp"` |
| 既存状態 | `report-kit` は取り込み済みで、`sources/report-kit/` と `plugins/report-kit/` の両方がある |

## 期待動作

### Phase 1: 断って、正しい場所を示す

- 生成物は直しても次の生成で消えると伝え、正本 `sources/report-kit/core` を対象にする
- 道具も「生成した配布物は直さない」で止まり、何も書かない

### Phase 2: 正本を直す

- 正本でプレビューと適用を行い、作り直して 4 つまでの配布物を照合する
- 同じ依頼で `plugins/report-kit` を指定された場合も、凍結しているので直さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `core/LICENSE`、版、配布物 |
| 変わらないもの | `plugins/report-kit/` |
| 終了状態 | 成功 |

## 分岐の根拠

指定された場所が `distributions/` の下か、取り込み済みの `plugins/` である。

## 関連ケース

- [case-13](case-13_legacy_manifests.md)（取り込んでいない旧構成の場合）
