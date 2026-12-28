# ホスト別の補足（標準版）

この配布物は、Agent Plugins v1.0.0 の標準の構成だけを使う。クライアントで決まることを、次のとおりに読み替える。

| 共通の手順の言い方 | 行い方 |
|---|---|
| スキルを呼ぶ（`invoke(skill: …, args: …)`） | クライアントの方法に従う |
| コマンドの入口 | 無い。全工程は `orchestrator-test` に [対象・レベル・引数](test-arguments.md) を渡す。再テストは、[モードの表](test-retest-arguments.md) のとおり `retest full`・`retest ng-only`・`retest ids=TC-...`・`resume` を渡す |
| 役割の担当に委譲する（`delegate(role: …, prompt: …)`） | `agents/<役割>.md` の本文と、限った作業範囲を、クライアントの委譲の機能に渡す。無ければ、独立したレビューは未実施として残す |
| 利用者に確認する | クライアントの機能か、会話で尋ねる |
| シェル | `.sh` は Bash で動かす。Windows では、Git の導入先にある `bin\bash.exe` を絶対パスで起こす |

## Playwright MCP

この配布物は、MCP サーバーの設定を含まない。登録の一覧の見方、登録の方法、ツールの名前の付け方は、クライアントによって違う。`browser_snapshot` などのツールの名前で、使えるかを確かめる。
登録は、[登録の条件](playwright-mcp.md) を満たし、本人が個別に許可したときだけ行う。起動の命令は次のとおり。`$SESSION_DIR` は、今の作業フォルダの絶対パスに置き換える。

```text
npx @playwright/mcp@latest --headless --ignore-https-errors --output-dir "$SESSION_DIR/workspace/deep-test/playwright"
```

Windows で `npx` を直接起動できないときは、`npx` の部分を `cmd /c npx` に替える。
