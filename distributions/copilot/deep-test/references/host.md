# ホスト別の補足（GitHub Copilot CLI）

共通の手順のうち、Copilot CLI で読み替えることだけを書く。

| 共通の手順の言い方 | Copilot CLI での行い方 |
|---|---|
| スキルを呼ぶ（`invoke(skill: …, args: …)`） | `/<スキル名>` に `args` の文字列を続ける。`/skills list` で、読み込まれたスキルを確かめる |
| コマンドの入口 | 無い。全工程は `/orchestrator-test` に [対象・レベル・引数](test-arguments.md) を渡す。再テストは、[モードの表](test-retest-arguments.md) のとおり `retest full`・`retest ng-only`・`retest ids=TC-...`・`resume` を渡す |
| 役割の担当に委譲する（`delegate(role: …, prompt: …)`） | 登録された担当は無い。`agents/<役割>.md` の本文と、限った作業範囲を、許可された委譲の機能に渡す |
| 利用者に確認する | 会話で尋ねる |
| シェル | `.sh` は Bash で動かす。Windows では、Git の導入先にある `bin\bash.exe` を絶対パスで起こす |

## Playwright MCP

| 共通の手順の言い方 | Copilot CLI での行い方 |
|---|---|
| 登録の一覧 | 利用者に `/mcp` の画面で、登録名と起動の命令を確かめてもらう |
| ツールの名前 | 登録名の付け方は、このホストの表記に従う。`browser_snapshot` などの名前で見分ける |
| 読み込まれているかを確かめる | 今のセッションで使えるツールの一覧で、`browser_snapshot` を探す。引数の定義が分かれば使える |
| 新しいセッションでの再開 | 新しいセッションを始め、`/orchestrator-test resume` を選ぶ |

登録は、[登録の条件](playwright-mcp.md) を満たし、本人が個別に許可したときだけ、利用者が `/mcp` の画面で行う。名前は `playwright`、起動の命令は次のとおり。`$SESSION_DIR` は、今の作業フォルダの絶対パスに置き換えて伝える。

```text
npx @playwright/mcp@latest --headless --ignore-https-errors --output-dir "$SESSION_DIR/workspace/deep-test/playwright"
```

Windows で `npx` を直接起動できないときは、`npx` の部分を `cmd /c npx` に替える。
