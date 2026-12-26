# Case 14: Copilot CLI と標準版を、実測の前に出す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` を Copilot CLI にも出して」 |
| 引数 | なし |
| 既存状態 | 新構成。配布先に `copilot` があり、カタログに登録済み。実機を使わない検査は全て合格。Copilot CLI の実機は手元に無い。Claude Code と Codex は実測合格。`validate` が `LIMITED_UNDECLARED` を出している |

## 期待動作

### Phase 1: 条件を当てはめる

- Copilot CLI と標準版は、実機を使わない検査の合格で出せると判定する。実測合格とは書かない

### Phase 2: 承認待ちに書く

- Copilot CLI に出力する全ての機能を `items` に 1 つずつ並べ、影響と代わりの手順を付けて `pending` を足す（[台帳の記録](../references/ledger-records.md) の 2.3 節）。「全ての機能」とまとめて書かない
- `validate` をやり直し、`LIMITED_UNDECLARED` が消えたことを確かめる
- ルートの README の対応する版の表で、Copilot CLI が「未実測」になっていることを確かめる
- 配布物の README には、含まれない機能だけを書く。「未実測」とは書かない。書くと、確かめただけで配布物の内容が変わる

## 期待出力

| 項目 | 期待値 |
|---|---|
| 台帳 | 機能ごとの項目と、`impact`・`alternative` のある承認待ち |
| PR の本文 | 未実測の配布先と、影響、代わりの手順 |
| 終了状態 | 送る手順へ進む |

## 分岐の根拠

配布先が Copilot CLI と標準版で、実測が後でもよい例外に当たる。

## 関連ケース

- [case-13](case-13_evidence_missing.md)（例外に当たらない配布先）
- [case-19](case-19_copilot_failed_after_listing.md)（後の実測で不合格になった場合）
