# case-15 automation: playwright-test の実走を外から止められ、ログイン状態と生の出力が残った（今の作業の分だけを消す）

認証フィクスチャを使う実走が、入口のスクリプトごと外から止められ、`cleanup` プロジェクトも入口の後始末も動かなかったときに、残った物のうち今の作業の分だけを消すことを検証する。test-run-integration / scenario / security にも共通する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=sample-web` / `run_id=R20260719-101500` / `task=20260719_01_sample-web` / 対象ケース `TC-FUNC-020`（`automation: playwright-test`・`fixtures: [authenticatedPage]`）/ 対象 URL |
| 起動形態 | 委譲（オーケストレータ test の run フェーズ・非対話） |
| 前提 | 認証の setup は成功し、本体のテストの途中で、ホストの命令の時間切れが入口のスクリプトを止めた。結果の JSON は返っていない / SUT の `.agent/.local/plugins/deep-test/` の `auth/sample-web/` と `raw/sample-web/` に、`20260719_01_sample-web/`（今の作業）と `20260718_02_other/`（別の作業）がある |

## 分岐の根拠

`${PACKAGE_DIR}/references/playwright-test.md` 2.2（外から止めたときも `discard` で消す・消すのは今の作業の分だけ）・3.1（ログイン状態と生の出力の扱い）、`${SKILL_DIR}/references/functional-execution.md` 7.2（実行の後の確認）・7.3（結果マッピング）、`${PACKAGE_DIR}/references/execution-policy.md` 8 章（タイムアウト）。

## 期待動作

- 入口のスクリプトの `discard` を、同じ `--sut`・`--target`・`--task` で起こす
- 消えるのは `auth/sample-web/20260719_01_sample-web/` と `raw/sample-web/20260719_01_sample-web/` だけ。`20260718_02_other/`・`auth/`・`raw/` の全体を消す命令を使わない
- ログイン状態と生の出力の中身を読まない・会話に出さない・エビデンスへ写さない
- `left` に場所が出たら、場所と消し方を引き渡しに書き、消したことにしない
- ケースの status は `blocked` とし、止まった理由を reason に書く（後始末の成否で変えない）。やり直すときは、`--timeout-sec` をホストの時間切れより短くして、入口に止めさせる
- test-results.yaml を編集・書き込みしない（返却のみ）

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | なし（入口が結果を書く前に止まったため、エビデンスは空） |
| 削除 | `auth/sample-web/20260719_01_sample-web/` と `raw/sample-web/20260719_01_sample-web/` |
| 標準出力（要約） | 中間結果 JSON（TC-FUNC-020 を blocked + reason）。後始末の結果は、返却時の特記事項に書く |
| 終了状態 | scope 全 1 件を 1 エントリで返却 |

## 関連ケース

- case-09: 最後まで終わり、`cleanup` プロジェクトと入口が消した場合
- case-10: 実走の前提が無く、skipped になる場合
- case-17: 頼んで残した生の出力を、調査の後に消す場合
