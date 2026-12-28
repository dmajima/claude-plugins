# ホスト別の補足（Codex）

共通の手順のうち、Codex で読み替えることだけを書く。

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| スキルを呼ぶ（`invoke(skill: …, args: …)`） | `$deep-test:<スキル名>` に `args` の文字列を続ける |
| コマンドの入口 | 無い。全工程は `$deep-test:orchestrator-test` に [対象・レベル・引数](test-arguments.md) を渡す。再テストは、[モードの表](test-retest-arguments.md) のとおり `retest full`・`retest ng-only`・`retest ids=TC-...`・`resume` を渡す |
| 役割の担当に委譲する（`delegate(role: …, prompt: …)`） | 登録された担当は無い。`agents/<役割>.md` の本文と、限った作業範囲を、許可された委譲の機能に渡す |
| 利用者に確認する | 質問の機能があればそれを使い、無ければ会話で尋ねる |
| シェル | Windows では PowerShell が使われる。`.sh` を動かすときは、Git の導入先にある `bin\bash.exe` を絶対パスで起こす |

## Playwright MCP

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| 登録の一覧 | `codex mcp list` |
| ツールの名前 | `mcp__<登録名>__browser_*`。登録名が `playwright` なら `mcp__playwright__browser_snapshot` など |
| 読み込まれているかを確かめる | 今のセッションで使えるツールの一覧か検索で、`mcp__playwright__browser_snapshot` を探す。引数の定義が分かれば使える |
| 新しいセッションでの再開 | 新しいセッションを始め、`$deep-test:orchestrator-test resume` を選ぶ |

登録は、[登録の条件](playwright-mcp.md) を満たし、本人が個別に許可したときだけ行う。

```bash
codex mcp add playwright -- npx @playwright/mcp@latest --headless --ignore-https-errors --output-dir "$SESSION_DIR/workspace/deep-test/playwright"
```

Windows で `npx` を直接起動できないときは、`npx` の部分を `cmd /c npx` に替える。登録の範囲を選ぶ指定は無く、利用者の設定に書かれる。その変更が許可されていなければ登録しない。
