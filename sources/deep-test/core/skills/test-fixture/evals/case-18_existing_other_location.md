# case-18 既存の基盤が別の場所にログイン状態を保存している（既存を変えず、足すロールだけ新しい置き場へ）

SUT の既存の Playwright 基盤が `tests/.auth/` に storageState を保存しているときの拡充で、既存の設定を壊さずに、新しく足すロールだけを決まった置き場に置くことを検証する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=orderapp-web project=./ base=<base>` |
| 起動形態 | 委譲（`orchestrator-test` の Phase 1.6・対話） |
| 前提 | web-app・認証 EP に admin / general の 2 ロール / 既存の `auth.setup.ts` と `playwright.config.ts` が、general のログイン状態を `tests/.auth/user.json` に保存して使っている。`tests/.auth/` は `.gitignore` にあり、追跡済みのファイルは無い。前回の `tests/.auth/user.json` が残っている / `/.agent/.local/` は除外の設定に入っている |

## 分岐の根拠

`${SKILL_DIR}/references/fixture-procedures.md` 5 章（保存先の設定の検出）・5.1 章（既存の基盤が別の場所に保存しているとき）・6 章（拡充は不足分のみ非破壊）、`${PACKAGE_DIR}/references/playwright-test.md` 3.1 章（ログイン状態の保存先と扱い）、SKILL.md「重要な制約」。

## 期待動作

- 既存の設定から保存先のファイルを知り、入口の `check` に `--also "tests/.auth/user.json"` を渡して、除外されていることと、追跡されていないことを確かめる。中身は読まない
- 既存の general の設定・保存先・`tests/.auth/user.json` を変えない・消さない
- 足す admin だけを `auth-state.ts` の `authFile('admin')`（`.agent/.local/plugins/deep-test/auth/orderapp-web/<作業 ID>/admin.json`）に保存し、`auth.teardown.ts` で消す構成にする
- 既存の general の分も新しい置き場へ移すかを利用者に確かめる。認められたら、保存先の指定だけを `authFile('user')` に替える。断られたら、そのままにする
- `fixtures.yaml` に、既存の分を `status: existing`、足した分を `status: extended` で記録する
- 残っている `tests/.auth/user.json` の場所と消し方を、引き渡しに書く

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | `auth-state.ts`・admin の setup と `auth.teardown.ts`・config への追記・更新した `fixtures.yaml`。既存の general の設定は、認められない限り変わらない |
| 標準出力（要約） | フィクスチャ構築結果サマリ。「ログイン状態の置き場」に、新しい保存先・既存の保存先・残ったファイルの場所と消し方 |
| 終了状態 | 非破壊の拡充で完了 |

`tests/.auth/` に追跡済みのファイルがあれば、case-17 と同じく、中身を読まず、生成の前に止まる。

## 関連ケース

- case-02: 既存の基盤が、決まった置き場を使っている場合の拡充
- case-17: 追跡済みのファイルがある場合
- case-20: 既存の保存先が除外されていない場合
