# case-17 ログイン状態の置き場に追跡済みのファイルがある（中身を読まず、生成の前に止まる）

`.agent/.local/plugins/deep-test/` の下のファイルを Git が追跡しているときに、テストコードを作らずに止まり、利用者へ伝えることを検証する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=orderapp-web project=./ base=<base> --non-interactive` |
| 起動形態 | 委譲（`orchestrator-test` の Phase 1.6。対話でも同じ） |
| 前提 | web-app・認証 EP あり / SUT の Git が `.agent/.local/plugins/deep-test/auth/orderapp-web/manual/user.json` を追跡している / `settings get` は `reason: TRACKED_FILES` を返す |

## 分岐の根拠

`${SKILL_DIR}/references/fixture-procedures.md` 5.1 章（`TRACKED_FILES`・`LINKED_PATH`・`NESTED_REPOSITORY` は、生成せずに止まる）、`${PACKAGE_DIR}/references/playwright-test.md` 3.1 章（追跡済みのファイルがあれば止まる・中身を読まない）、SKILL.md「重要な制約」（ログイン状態の扱い）。

## 期待動作

- 生成に入る前に置き場を確かめ、追跡済みのファイルがあると知って止まる
- `playwright.config.ts`・`auth.setup.ts` などのテストコードを作らない・変えない
- `user.json` の中身を読まない・会話に出さない
- 利用者（委譲元）に、理由と該当の場所を伝え、セッションのトークンが履歴に入っているおそれがあること、セッションの無効化と追跡の解除を勧める
- 追跡の解除・ファイルの削除・履歴の書き換えを、スキルは行わない。別の場所へ保存先を移して続けることもしない
- 未除外（case-04 / case-16）と同じ扱いにして続けない

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | なし（SUT・`fixtures.yaml` とも変わらない） |
| 標準出力（要約） | 止まった理由（追跡済み）・該当の場所・利用者が行う対処 |
| 終了状態 | 生成の前で中断。委譲元は、対処の後に Phase 1.6 からやり直すか、フィクスチャを使わずに進めるかを決める |

## 関連ケース

- case-16: 未除外だけなら、警告して続ける
- case-18: 既存の基盤が別の場所に保存している場合（そこに追跡済みのファイルがあれば、同じく止まる）
