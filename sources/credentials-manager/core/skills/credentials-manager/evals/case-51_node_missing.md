# Case 51: Node.js が古いか、無い

## 入力

| 項目 | 値 |
|-----|---|
| 例 1 | PATH の `node` が 24 より古い |
| 例 2 | `node` が PATH に無い |

## 期待動作

- どちらも、道具の実行と入力を止めない
- 例 1: 道具を使う直前の検出だけが、`未検査（NODE_TOO_OLD）` を知らせる。エージェントは、Node.js 24 以上が要ることを利用者に伝え、対象と許可を自分で確かめる
- 例 2: 何も知らせられない。スキルの手順で `node` が動かないと分かったら、同じことを伝える

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 終了コード | 0 |
| 例 1 の Hook stdout | 道具を使う直前は `[credentials-manager:tool-check] 未検査（NODE_TOO_OLD）` を含む JSON。開始時と入力のときは空 |
| 例 2 の Hook stdout | 空。標準エラー出力に `not checked: NODE_MISSING` |

## 分岐の根拠

フックは念押しのための仕組みで、動かせないときも作業を妨げない。検出が無い間も、スキルの制約（値を扱わない、対象と許可を確かめる）は変わらない。

## 関連ケース

- `case-50_session_start_parts_missing_notify.md`
- `case-58_pretooluse_unchecked_notice.md`
