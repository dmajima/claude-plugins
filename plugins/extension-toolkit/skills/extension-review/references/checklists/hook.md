# フック対象チェックリスト

各ホストのフック設定と `references/scripts/hooks/` 配下の実スクリプトを対象とする。`common.md` の項目と併用し、Claude 固有のシェル・変数・イベントの基準は 実行側だけに適用する。

## H-1. ファイル配置

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-1-1 | High | 両対応では Claude が `./adapters/claude-code.json` を明示し、既定位置を空ける。Claude 専用の既存 `hooks/hooks.json` や依頼された `settings.json` は対象別に検査 | [ホスト別の手順](../../../../references/native.md) |
| H-1-2 | High | フック実スクリプトが `references/scripts/hooks/` 配下に配置されている（ADR-025） | [scripts-policy.md](../../../../references/policies/scripts-policy.md) 節 9 |
| H-1-3 | High | フック実スクリプトが `.sh` で実装されている | [shell-preference.md](https://github.com/dmajima/claude-plugins) |
| H-1-4 | Critical | 両ホストの探索結果と実行結果を区別し、相手のフックを実行しない。未承認・未実行を成功扱いしない | [ホスト別の手順](../../../../references/native.md) |

## H-2. JSON valid

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-2-1 | Critical | 設定ファイルが JSON としてパース可能 | [validation-rules.md](../../../../references/checklists/validation-rules.md) 節 2.6 |

## H-3. イベント名・matcher

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-3-1 | High | [各ホストの既知イベント](../../../../references/scripts/native/hook-events.json)を照合。未掲載は対象版の資料で確認するまで未確認とする | 同上 |
| H-3-2 | High | PreToolUse / PostToolUse の matcher が正規表現として valid | 同上 |
| H-3-3 | Medium | timeout が正の数で指定されている | 同上 |

## H-4. command の安全性（コマンドインジェクション）

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-4-1 | Critical | `command` フィールド内で動的データ（tool_input 等）を **文字列補間していない** | [hook-security-team.md](../../../../references/teams/hook-security-team.md) 節「必須チェック観点」 |
| H-4-2 | Critical | `$(...)` / バッククォート（コマンド置換）の使用が必要最小限である | 同上 |
| H-4-3 | Critical | `eval` / `Invoke-Expression` を使っていない | 同上 |
| H-4-4 | High | 動的データが必要な場合は外部スクリプトに委譲し、引数として安全に受け渡されている | 同上 |
| H-4-5 | Critical | `command` にローカル絶対パスのハードコードがない（[ホスト別対応表](../../../../references/hosts/claude-code.md) の「フックのルート」を使用） | [validation-rules.md](../../../../references/checklists/validation-rules.md) 節 2.6 |
| H-4-6 | High | 同梱 `command` は `bash "<ホストのルート変数>/references/scripts/hooks/例.sh"` 形式。Claude Code 用で `shell` が `bash` なら、先頭を `"$BASH"` か `"$BASH" -p` にした同じ形も可（守りのフックは `-p` の形を推奨。ADR-035）。Codex 用は `bash` の形だけ。変数は H-4-5 の対応表に照合する | [shell-preference.md](https://github.com/dmajima/claude-plugins) |

## H-5. PreToolUse 警告型フック（ADR-026）

H-5〜7 は拡張作成の誘導と版検証を提供するプラグインの該当機能にだけ適用する。対象外の理由は記録する。

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-5-1 | High | 編集前の警告（Claude の Edit/Write/MultiEdit、Codex の apply_patch）は **exit 0**（fail-open、ブロックしない） | [architecture-decisions.md](../../../../references/architecture/decisions-001-010.md) ADR-026 |
| H-5-2 | High | `plugins/{name}/` 配下への直接編集を検知して、対応する `*-toolkit` スキル名を Claude は stderr、Codex は additionalContext に提示する | 同上 |
| H-5-3 | High | `.agent/.local/` `<Claude設定名>/.local/` `.git/` `/tmp/` 配下を無条件で通過する除外ロジックがある | 同上 |

## H-6. Stop フック（バージョン更新検証）

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-6-1 | High | Stop フックは **exit 0**（fail-open） | 同上 |
| H-6-2 | High | git 利用不可・リポジトリ外で **無音 exit 0** | 同上 |
| H-6-3 | High | 基準版と `plugin.json` の不整合を Claude は stderr、Codex は systemMessage で通知する | 同上 |

## H-7. PreToolUse Bash（version 検証ラッパー、ADR-027）

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-7-1 | High | Bash に一致する matcher（Claude では PowerShell 併記可）から、直接または Codex の `codex_advice.sh` 経由で `check_version_bump_on_commit.sh` を呼ぶ | [architecture-decisions.md](../../../../references/architecture/decisions-001-010.md) ADR-027 / [shell-preference.md](https://github.com/dmajima/claude-plugins) |
| H-7-2 | High | tool_input.command に `git commit` を含む場合のみ `check_version_bump.sh` に委譲する | 同上 |
| H-7-3 | Medium | 非対象は exit 0 で即離脱（重い処理は git commit 検出時のみ実行） | 同上 |

## H-8. settings.json 既存エントリの保全

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-8-1 | Critical | `settings.json` への追加は既存エントリをマージで書き戻している（既存設定を破壊していない） | [validation-rules.md](../../../../references/checklists/validation-rules.md) 節 2.6 |

## H-9. レビューエージェント並列起動（フックレビュー時）

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-9-1 | High | `hook-security-team`（3 名: `security-engineer`（リード）/ `implementation-engineer` / `infrastructure-engineer`）または等価のフォールバック構成で並列起動された | [team-selection.md](../team-selection.md) / [hook-security-team.md](../../../../references/teams/hook-security-team.md) |
| H-9-2 | High | リード `security-engineer` が脅威モデリング・コマンドインジェクション観点で評価している | 同上 |
| H-9-3 | High | 攻撃シナリオの相互検証ラウンドが最低 3 回実施されている | 同上 |

## H-10. セキュリティ指摘の取り扱い

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-10-1 | Critical | セキュリティ指摘（Critical / High）は必ずユーザ確認を経ている（`--auto-fix` でも対象外） | [SKILL.md](../../SKILL.md) 節 6 |
| H-10-2 | High | 自動修正の対象外として扱われている | 同上 |

## H-11. Bash 起動形態（shell-preference.md / 移行担保）

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-11-1 | High | 同梱 `command` は H-4-5・6 に従い、ホストのルート変数と引用符の両方が正しい | [shell-preference.md](https://github.com/dmajima/claude-plugins) |
| H-11-2 | High | `references/scripts/hooks/` 配下に `.sh` が配置されている | 同上 |
| H-11-3 | High | `.sh` 内で stdin / stdout / stderr が UTF-8 (no BOM) で扱われている | [console-encoding.md](https://github.com/dmajima/claude-plugins) |
| H-11-4 | Medium | Bash 経由で Python を呼ぶ場合、venv 内 Python の明示パス指定 + `python-encoding-mandatory.md` の必須3点セットを遵守 | [python-encoding-mandatory.md](https://github.com/dmajima/claude-plugins) |

## H-12. shell フィールド明示（MANDATORY / shell-preference.md / 補強）

`bash "..."` で書いていても、Claude Code 側の起動シェルが PowerShell の場合に
引数解釈・PATH 解決でエッジケースが発生しうる。各 hook エントリの `type: "command"` と
同階層に **`"shell": "bash"`** を明示することで、Bash ホストでの起動を一義的に伝える。

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| H-12-1 | High | Claude 用の各 hook エントリに `"shell": "bash"` が **明示** されている（`type: "command"` と同階層） | [hook-events.md](../../../hook-toolkit/references/hook-events.md) 節「shell 指定（MANDATORY）」 |
| H-12-2 | High | `settings.json` の `hooks` セクションに追加するエントリも同様に `"shell"` を明示している | 同上 |
| H-12-3 | Medium | 明示した `"shell"` の値が `"bash"` である。Codex の省略は許容する | 同上 |
| H-12-4 | High | `run_checks.py` の `check_hook_shell_field` （hook の shell フィールド明示）が High 指摘として報告していない | [機械検査の手順](../automated-checks.md) と [検査関数](../scripts/checks/run_checks.py) |
