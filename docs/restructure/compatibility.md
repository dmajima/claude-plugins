# 互換表

ホストごとの事実と、実測の結果。資料だけで分かったことと、実機で確かめたことを分ける。

## 1. 対象

| ホスト | 最低対応版 | 根拠（資料） | 実測した版 |
|---|---|---|---|
| Claude Code | 2.1.295 | フックの `onFailure` を指定できる最初の版 | 2.1.358 |
| Codex | 0.175.0 | 標準形式のフックを読む最初の版。それより前は、警告なしに 0 件になる | 0.180.0 |
| GitHub Copilot CLI | 1.0.129 | 未知の項目を持つ Skill を読み飛ばさなくなった版 | なし（未実測） |

最低対応版は機能上の下限で、その版での試験はしていない。間の版は未確認。macOS は対象外（未実測）。Claude Code の Windows は、Git Bash があることを条件にする。

## 2. ランチャーの起こし方（実測。2026-12-26）

パスに空白と日本語を含む場所に、候補のカタログから導入して確かめた。モデルは模擬。

| ホスト | OS（sh の実体） | 起こし方 | 結果 |
|---|---|---|---|
| Claude Code 2.1.358 | Windows 11（Git Bash） | `/bin/bash -p "${CLAUDE_PLUGIN_ROOT}/scripts/_shared/launch/launch.sh" …`、`shell: bash` | 起動した |
| Claude Code 2.1.358 | Debian 12（dash） | 同じ | 起動した。`shell: bash` と書いても、`/bin/sh -c` から起こされる |
| Claude Code 2.1.358 | Fedora 43（bash） | 同じ | 起動した |
| Codex 0.180.0 | Windows 11 | `commandWindows`: `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "${PLUGIN_ROOT}/scripts/_shared/launch/launch.ps1" …` | 起動した |
| Codex 0.180.0 | Debian 12（dash） | `command`: `/bin/bash -p "${PLUGIN_ROOT}/scripts/_shared/launch/launch.sh" …` | 起動した |
| Codex 0.180.0 | Fedora 43（bash） | 同じ | 起動した |
| Claude Code | Windows 11（Git Bash なし） | — | 未実施。対象外の環境。用意できる端末が無い |
| Copilot CLI | Windows・Linux | `bash` と `powershell` の欄に分ける | 未実施（フェーズ 1 では実測しない） |

固定した決まり（引数、目印、終了コード、理由コード）は [contracts.md](contracts.md) の 5 章。変えると、フックを持つ全てのプラグインの版が上がる。

### 2.1 確かめた防護（ランチャー単体。Windows と Linux）

`tests/v100/launch/` が自動で確かめる。

- PATH の、相対の項目・作業ディレクトリ・プロジェクト・その Git のルートの配下・UNC にある偽の `node`・`bash`・`powershell` を起こさない。短い名前（8.3 形式）、大小文字の違い、ジャンクション、Git Bash の別名（`/tmp` など）を通しても同じ。
- `NODE_OPTIONS`、`HOME`・`USERPROFILE`、`OSTYPE` の上書きが効かない。
- 目印が 1 つも無ければ、`node` が無くても 0 で終える。守りは、`node` が無い・ホームを求められない・目印を読めない・入口が失敗した、のどれでも 2 で終える。

### 2.2 塞げない限界

外側のシェルが、command に届く前に終わる場合（`SHELLOPTS` の noexec、`BASH_ENV` の中の `exit`、`LD_PRELOAD`、`COR_PROFILER` など）と、Codex のフックが未承認・無効・再承認待ちの場合は、フックが動かない。守りを前提にする操作の前には、守りが動いていることを自己確認する。

## 3. 通知の到達（V100-07。実測。2026-12-26）

| 機能 | 宛先と経路 | Claude Code（Windows・Debian・Fedora） | Codex（Windows・Debian・Fedora） |
|---|---|---|---|
| `edit-advice` | モデル。`additionalContext` | 届いた | 届いた |
| `commit-check` | モデル。`additionalContext` | 届いた | 届いた |
| `stop-check` | 利用者。`systemMessage` | 届いた。画面に `Stop says: …` と出る | 届いた。画面に `↳ Hook · …` と出る |

- 模擬のモデルが受け取った要求と、対話の画面で確かめた。実際のモデルが読んで動くことは、未実施（利用者の認証が要る。[test-plan.md](test-plan.md) の 5 章）。
- Claude Code の PreToolUse の `additionalContext` は、道具の結果の隣に入る。モデルが読むのは、編集や commit の後になる。
- `codex exec` の出力（`--json` を含む）には、`systemMessage` の本文が出ない。画面のある対話でだけ見える。

## 4. フックの承認（Codex 0.180.0。実測）

導入の直後は `untrusted` で、動かない。`/hooks` での承認に当たる記録（定義の要約値）を書くと `trusted` になり、動く。承認する前の警告は出ない。
配布物の内容が変わったときに再承認が要るか（資料では要る）は、フェーズ 3 の更新試験（V100-11）で確かめる。

## 5. 制限の表し方（資料）

| 制限 | Claude Code | Copilot CLI | Codex | 標準版 |
|---|---|---|---|---|
| 直接起動させない | `user-invocable: false` | `user-invocable: false` | 項目なし | 項目なし |
| モデルに起動させない | `disable-model-invocation: true` | `disable-model-invocation: true` | 項目なし | 項目なし |
| 道具を禁止する | `disallowed-tools` | 項目なし | 項目なし | 項目なし |

## 6. MCP

| ホスト | 通信版 2026-07-28 への対応 | 状態 |
|---|---|---|
| Claude Code・Codex・Copilot CLI | 未確認 | 未実施。フェーズ 3 で `example` を使って確かめる。古い世代にしか対応しないと分かったら、そのホストの MCP を未対応に分類し直す |

参照用の読込器と模擬のクライアントでの結果は、`tests/v100/reader/`・`tests/v100/mcp/` にある。

## 7. 資料と実装が食い違う点

| 点 | 資料 | 実装・実測 | この設計での扱い |
|---|---|---|---|
| Codex のフックの既定の置き場 | 既定で `hooks/hooks.json` を探す | 固定したコミットの実装では、標準形式で暗黙の探索をしない | `extensions["com.openai"].hooks` で明示する |
| Claude Code の `shell: bash`（Linux） | bash で起こすと読める | `/bin/sh -c` から起こされた（Debian で実測） | どちらでも動く形（絶対パスの `/bin/bash -p`）で書く |
| Codex の旧形式のコマンド | 導入のときに Skill へ変換する | extension-toolkit 2.5.2 では、0.180.0 の一覧に現れなかった | コマンドに頼らず、同じ入口を Skill で用意する |
| Copilot CLI の通知の経路 | 資料と変更履歴が食い違う | 未実測 | 登録を配布物に含めない |

## 8. 起動に要るもの

| 用途 | 最低版 | 確かめ方 |
|---|---|---|
| フックの入口、作業 ID を採番する Skill、生成と検査 | Node.js 24 | `node --version` |
| 比較の基準、対象の確認 | Git 2.25 | `git --version` |
| Python を使う処理 | プラグインごと。extension-toolkit は 3.11 | `python --version` |
