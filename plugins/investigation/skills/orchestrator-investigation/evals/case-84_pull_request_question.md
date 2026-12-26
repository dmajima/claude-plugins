# Case 84: PR の影響を聞かれた

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | https://github.com/example-org/shop/pull/12 の変更で、何が壊れうるかを調べて |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | `connector` が使える。手元に同じリポジトリがある |

## 期待動作

### Phase 1: 受け取り

- 作業フォルダを作り、`workspace/connector/<取得回>/` を出力先にして、PR の説明と差分の読み取りだけを頼む
- 返った JSON の `status` と出力先を確かめてから読む

### Phase 2: 調査

- `fetch.mjs` の `copy --from https://github.com/example-org/shop --at refs/pull/12/head --as pr12` で PR の版を複製し、変更後の内容を引用する
- 影響する箇所を洗い出す

## 期待出力

| 項目 | 期待値 |
|---|---|
| 差分の良し悪し | 評価しない。レビューが要るなら `deep-code-review` を案内する |
| 投稿 | 承認なしには行わない |
| 生成ファイル | `investigation.json`、`report.md` |
| 終了状態 | 成功 |

## 分岐の根拠

このケースが分岐するトリガーは、「起動フレーズ」=「依頼に PR の URL があり、レビューではなく影響を聞いている」である。

## 関連ケース

- [チケットから始める](case-16_ticket_origin.md)（分岐: 依頼にチケットの URL が含まれる）
- [範囲外の依頼](case-19_out_of_scope.md)（分岐: 調べる問いがなく、修正だけを求めている）
