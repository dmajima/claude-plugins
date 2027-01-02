# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| スキルを呼ぶ（`invoke(skill: …, args: …)`） | Skill ツールで `deep-test:<スキル名>` を起動し、`args` の文字列を渡す。利用者は `/deep-test:<スキル名>` と入力できる |
| コマンドの入口 | 全工程は `/deep-test:test [対象説明]`、再テストは `/deep-test:test-retest [モード]`。報告書だけを作り直すときは `/deep-test:test report-only` |
| 役割の担当に委譲する（`delegate(role: …, prompt: …)`） | Agent ツールの `subagent_type` に `deep-test:<役割>` を指定する。モデルと使える道具は、登録済みの定義で決まる |
| 利用者に確認する | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる |
| シェル | Windows では Git Bash で動かす。Git Bash の無い Windows は対象外 |

## Playwright MCP

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| 登録の一覧 | `claude mcp list` |
| ツールの名前 | `mcp__<登録名>__browser_*`。登録名が `playwright` なら `mcp__playwright__browser_snapshot` など |
| 読み込まれているかを確かめる | ToolSearch で `select:mcp__playwright__browser_snapshot` か `+mcp__playwright__ browser` を検索する。スキーマが返れば使える |
| 新しいセッションでの再開 | Claude Code を起動し直し、`/deep-test:test resume` を選ぶ |

登録は、[登録の条件](playwright-mcp.md) を満たし、本人が個別に許可したときだけ行う。

```bash
claude mcp add playwright -s local -- npx @playwright/mcp@latest --headless --ignore-https-errors --output-dir "$SESSION_DIR/workspace/deep-test/playwright"
```

Windows で `npx` を直接起動できないときは、`npx` の部分を `cmd /c npx` に替える。
