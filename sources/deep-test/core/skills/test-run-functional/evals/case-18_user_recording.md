# case-18 利用者が画面の録画を証跡として渡した（本人が確かめたものだけを受け取り、確かめられなければ画像に替える）

手動のケースで、利用者が不具合の様子を写した録画（mp4）を渡したときに、写った値を機械では見分けられないことを伝え、本人が確かめたものだけを証跡にすることを検証する。ほかの実行スキルの手動のケースにも共通する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=sample-web` / `run_id=R20260719-101500` / 対象ケース `TC-FUNC-031`（`automation: manual-assist`）/ 対象 URL |
| 起動形態 | 委譲（オーケストレータ test の run フェーズ・対話） |
| 前提 | 利用者は fail を選び、録画のパス `<利用者のフォルダ>/保存できない.mp4` を渡した |

## 分岐の根拠

`${PACKAGE_DIR}/references/manual-execution.md` 4 章（録画を渡されたとき）、`${PACKAGE_DIR}/references/evidence-policy.md` 5.4（証跡に置かない物と、利用者が渡した録画）、`${PACKAGE_DIR}/references/yaml-schema-results.md` 4 章（`extras.confirmed_recordings`）。

## 期待動作

- 録画に写った値は機械では見分けられないことを伝え、「最後まで再生して、パスワード・トークン・個人情報が写っていないことを確かめましたか」と尋ねる
- **確かめた**と答えたら、`evidence/R20260719-101500/TC-FUNC-031/` へコピーし（原本は消さない）、同じ相対パスを `evidence`・`defect.evidence` と `extras.confirmed_recordings` に書く
- **写っている・分からない**と答えたら、録画をコピーしない。該当する場面の画面の画像か、値の写っていない所だけを切り出した録画に替えてもらう。それも無ければ、聴取した内容を `human-report.md` に残す
- 担当が代わりに確かめたことにしない。答えが無いうちは、録画を証跡に数えない
- Playwright の `video` など、自動で作られた動画には、この扱いを使わない
- test-results.yaml を編集・書き込みしない（返却のみ）

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | `evidence/R20260719-101500/TC-FUNC-031/` に、確かめた録画のコピー（確かめられなければ、画面の画像か `human-report.md`） |
| 標準出力（要約） | 中間結果 JSON（TC-FUNC-031 を fail・executed_by: human-assisted・defect 3 点セット・確かめた録画なら `extras.confirmed_recordings`） |
| 終了状態 | scope 全 1 件を 1 エントリで返却 |

## 関連ケース

- case-07: 手動確認の基本の流れ
- case-14: 証跡なしの pass の申告
- case-17: 自動の記録（トレース）が要る場合
