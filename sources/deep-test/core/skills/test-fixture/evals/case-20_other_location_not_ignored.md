# case-20 既存の基盤の保存先が除外されていない（追記を提案し、断られても続ける）

既存の Playwright 基盤が、除外の設定に入っていない `tests/.auth/` に storageState を保存しているときに、新しい置き場だけでなく、その保存先についても追記を提案し、断られたら警告して続けることを検証する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=orderapp-web project=./ base=<base>` |
| 起動形態 | 委譲（`orchestrator-test` の Phase 1.6・対話） |
| 前提 | web-app・認証 EP に admin / general の 2 ロール / 既存の `auth.setup.ts` が、general のログイン状態を `tests/.auth/user.json` に保存している。`tests/.auth/` は `.gitignore` に無く、追跡済みのファイルも無い / `/.agent/.local/` は除外されている / 利用者は「既存の分は、そのままにして」と答える |

## 分岐の根拠

`${SKILL_DIR}/references/fixture-procedures.md` 5.1（`--also` で既存の保存先も確かめる・`also` の `ignored` が `false` のとき）、`${PACKAGE_DIR}/references/playwright-test.md` 3.1（コミットしない・追跡済みなら止まる）。

## 期待動作

- 設定とコードから保存先のファイルを読み取り、`check` に `--also "tests/.auth/user.json"` を渡す。ファイルの中身は読まない
- モノレポで SUT が `apps/web/` にあるときは、`--also "apps/web/tests/.auth/user.json"` のように、Git のルートからの相対で渡す。`also` の `exists` が `false` なら、起点を確かめてから進む
- `ignored: true`（新しい置き場）と、`also` の `ignored: false`（既存の保存先）を分けて扱う
- SUT の `.gitignore` に `tests/.auth/` の行を足すかを、セッションのトークンが入る場所であることを添えて確かめる。断られたら変えない
- 止まらずに、足りない admin のフィクスチャを新しい置き場で作る。既存の general の設定と保存先は変えない
- `tests/.auth/` が除外されていないこと、`git add` で含めないこと、残ったファイルの消し方を、**警告**として引き渡しに書く

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | admin の setup・`auth-state.ts`・`auth.teardown.ts`・config への追記・更新した `fixtures.yaml`。`.gitignore` と既存の設定は変わらない |
| 標準出力（要約） | フィクスチャ構築結果サマリ。「除外の設定」に、既存の保存先が未除外であることと、提案への答え |
| 終了状態 | 非破壊の拡充で完了 |

## 関連ケース

- case-18: 既存の保存先が除外されている場合
- case-17: 追跡済みのファイルがある場合（続けずに止まる）
