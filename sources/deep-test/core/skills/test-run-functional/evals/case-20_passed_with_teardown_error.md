# case-20 automation: playwright-test で、テストは合格したが、後始末が失敗した（pass とし、残った物を伝える）

頼んだテストは全て合格し、`globalTeardown` やフィクスチャの片付けだけが失敗したときに、合格を変えず、テストデータが残った可能性を見落とさずに伝えることを検証する。ほかの実行スキルにも共通する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=sample-web` / `run_id=R20260719-101500` / 対象ケース `TC-FUNC-020`（`automation: playwright-test`・`fixtures: [seedOrders]`） |
| 起動形態 | 委譲（オーケストレータ test の run フェーズ・非対話） |
| 前提 | 入口は終了コード 0・`outcome: passed` を返し、`errors` に「テストデータを消せない」がある |

## 分岐の根拠

`${PACKAGE_DIR}/references/playwright-test.md` 2.2（終了コード 0 でも、`errors` か `support` を見る）、`${PACKAGE_DIR}/references/execution-policy.md` 5 章（復元の失敗を隠さない）。

## 期待動作

- status は **pass** とする。`actual` に、後始末が失敗したことを添える
- 残った可能性のあるテストデータ・ログイン状態と、消し方を、引き渡しに書く。勝手に消さない
- 同じデータを使う後続のケースがあれば、前提が崩れていないかを確かめてから進める
- 終了コード 0 だけを見て、`errors` を読み飛ばさない

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | `evidence/…/TC-FUNC-020/80_playwright-result.json`（`errors` に後始末の失敗） |
| 標準出力（要約） | 中間結果 JSON（TC-FUNC-020 を pass）と、後始末の失敗の特記事項 |
| 終了状態 | scope 全 1 件を 1 エントリで返却 |

## 関連ケース

- case-09: 後始末まで成功した場合
- case-15: ログイン状態と生の出力が残った場合
