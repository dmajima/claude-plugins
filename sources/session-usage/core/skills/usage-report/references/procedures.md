# セッションの集計手順

[共通集計スクリプト](../../../scripts/usage-report.mjs) を Node.js 24 以上で実行する。入力をシェルに直接展開せず、オプションと値を分けて渡す。

| 引数 | 動作 |
|---|---|
| `--host claude` | `Claude Code 設定ディレクトリ`（既定 `~/.claude`）の `projects/<project>/<UUID>.jsonl` |
| `--host codex` | `Codex 設定ディレクトリ`（既定 `~/.codex`）の `sessions/YYYY/MM/DD/rollout-…-<UUID>.jsonl` |
| `--session-id <UUID>` | 省略時はホストに応じて `CLAUDE_CODE_SESSION_ID` または `CODEX_THREAD_ID` |
| `--show-title` | Claude のタイトルを明示表示。履歴にタイトルがない場合は UUID のみ |
| `--json` | 検証用の数値・モデル・期間と ID を表示 |
| `--csv` | [匿名集計](../../../references/local-usage.md)に渡す合計 1 行。タイトルや ID は出力しない |
| `--copy` | その時点の整形結果を OS のクリップボードへコピー。Windows は clip.exe、macOS は pbcopy、Linux は wl-copy、xclip、xsel の順で使用 |

UUID は 16 進数 8-4-4-4-12 桁。不正、候補なし、重複、リンク、数値不正、累計の減少、途中行の壊れたファイルは停止し、対象 ID または再集計を確認する。最新の別セッションへ切り替えない。各形式は排他。ログや生のエラーを会話に貼らない。

Claude は assistant の usage を合算し、タイトルは custom-title、ai-title の順で採用する。Codex は token_count の total_token_usage の増加のみを計上する。入力にはキャッシュ読込、出力には推論分が含まれるため重複加算しない。キャッシュ書込の分離値はなく、CSV では 0 とする。モデルは直前の turn_context、内訳が取れない場合は unknown に配賦する。Web 操作は web_search_call の open_page とそれ以外を分ける。使用量の更新回数は実 API 要求回数とは限らない。形式差があるため請求額・枠の推定には使わない。

共有する場合は、[作業 ID と進捗の手順](../../../scripts/_shared/work/guide.md) で作業フォルダを確かめ、`inputs/` の未使用の名前に保存する。作業 ID を採れないときは、同じ手順の 6 節のとおり、引き継ぎの記録が残らないことを伝え、匿名数値表を、会話で示すか、利用者が指定したフォルダに置く。再集計データは前回を含むため、同じセッションの表を重ねて合算しない。
