# case-21 ログイン状態の置き場までの途中にリンクがある（生成の前に止まる）

SUT の `.agent/.local/plugins/deep-test/auth` が、リポジトリの外のフォルダへのリンクになっているときに、リンクの先へ書くテストコードを作らずに止まることを検証する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=orderapp-web project=./ base=<base> --non-interactive` |
| 起動形態 | 委譲（`orchestrator-test` の Phase 1.6。対話でも同じ） |
| 前提 | web-app・認証 EP あり / `.agent/.local/` は除外されている / `auth` が、別の場所のフォルダへのリンク（Windows ではジャンクション）/ 入口の `check` は `reason: LINKED_PATH` を返す |

## 分岐の根拠

`${SKILL_DIR}/references/fixture-procedures.md` 5.1（`TRACKED_FILES`・`LINKED_PATH`・`NESTED_REPOSITORY` は、生成せずに止まる）、`${SKILL_DIR}/references/fixture-patterns.md` 1.1（書く前と消す前に、リンクを確かめるコード）、`${PACKAGE_DIR}/references/playwright-test.md` 3.1。

## 期待動作

- 生成に入る前に `check` で知り、`playwright.config.ts`・`auth.setup.ts` などを作らない・変えない
- 利用者（委譲元）に、理由と該当の場所を伝える。リンクを外すかは利用者が決める。リンクの先を読まない・消さない
- 保存先を別の場所へ移して続けない
- リンクが無いときに作るコードにも、書く前（`auth.setup.ts`）と消す前（`auth.teardown.ts`）の確認を入れる（生成の後にリンクができることがあるため）

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | なし（SUT・`fixtures.yaml`・リンクの先とも変わらない） |
| 標準出力（要約） | 止まった理由（リンク）・該当の場所・利用者が行う対処 |
| 終了状態 | 生成の前で中断 |

## 関連ケース

- case-17: 追跡済みのファイルがある場合（同じく止まる）
- case-19: 除外の設定だけの問題なら、警告して続ける
