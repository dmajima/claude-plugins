# 窓（window）

窓は、診断の実行中だけ有効なフックの検査期間である。audit・retest の開始（canary の確認の合格）から、報告書の確定（session end）まで続く。許可名の正本は `window-allowlist.json`、判定の実装は `../scripts/hooks/`（guard.sh・guard.py）で、本書と食い違えばそちらが正。

## 1. 窓の印

| 項目 | 内容 |
|---|---|
| 置き場所 | `~/.claude/.local/plugins/bug-bounty/control/{session_id}/window.json`（制御面。作業ディレクトリに依存しない固定のパス） |
| 鍵 | フックの入力の session_id のうち、英数字と「._-」だけの 128 文字以内の値。合わない値は窓の外として扱い、窓を開く処理をしない |
| 期限 | 最終更新 + 3,600 秒。作成から最長 28,800 秒。窓の中の bb.sh の呼び出しが最終更新を延ばす |
| 壊れたとき | 印が読めない・欄が欠ける・期限切れなら、窓なしとして扱う（標準エラーに 1 行） |
| 作業ディレクトリ | 窓の途中で cd や worktree を移っても、窓の規則は変わらない（印は作業ディレクトリを使わない） |

窓を開かない実行: maintain-references（点検）と selftest。

## 2. 窓の外

- フックは入力を読まず、何も出力せずに終わる。診断していないセッションの道具の呼び出しを止めない
- 別のセッションの窓があるときも、自分の session_id の印が無ければ何もせずに終わる

## 3. 窓の中で使える道具

| 道具 | 扱い |
|---|---|
| Read・Grep・Glob | 通す。窓の中の読み取りはこの 3 つで行う |
| Skill・ToolSearch・AskUserQuestion | 通す |
| SubagentHandback・TaskStop | 通す（サブエージェントの報告と、止める側の道具） |
| Agent | `subagent_type` が `bug-bounty:static-reviewer`・`bug-bounty:dependency-analyst`・`bug-bounty:config-auditor`・`bug-bounty:finding-verifier` のどれかと完全一致するときだけ通す。名前空間なし・空・一覧の外は止める |
| Bash・PowerShell | bb.sh の起動の許可形だけ通す。読み取り専用に見えるコマンドも止める。スキルは Bash だけを使う |
| Write | 作業フォルダの `inbox/`（直下で、名前が決まった形のもの）と `workspace/` の配下だけ通す。既存のファイルがリンクなら止める |
| Edit・MultiEdit・NotebookEdit | 常に止める |
| 上記の外（WebFetch・WebSearch・`mcp__*`・CronCreate・RemoteTrigger・EnterWorktree・Monitor・新しく加わった道具） | 止める |

- 許可名は実機で観測した道具名から決め、推測で足さない。新しい道具は、許可名を改めるまで窓の中で止まる
- 進捗の記録の道具は、観測するまで許可名に無い。スキルは窓の中で進捗の記録の道具を使わない
- 止めたときの理由文には「窓の中で使えるのは bb.sh 経由だけ」、窓を閉じる命令（B32）、STOP ファイルの場所が出る

## 4. 窓の中のモデルの作法

1. 読み取りは Read・Grep・Glob で行う
2. bb.sh は、封筒の `next` にある命令の文字列をそのまま実行する。ENTRY（bb.sh の綴り）は B01 の封筒の `data.entry` を使う。`${CLAUDE_PLUGIN_ROOT}` を含む命令は B01 だけに使う
3. 引数・利用者の自由記入・エージェントの最終の応答は、Write で inbox に逐語で書き、`--inbox <名前>` で渡す。命令の文字列に入れない
4. probe を起動する Bash には、`next` の `timeout_ms` を timeout に入れ、背景に回さない
5. Agent は名前空間つきの名前で、同期（`run_in_background: false`）で呼ぶ
6. 封筒の `display` は改変・要約せずに出す

## 5. canary（窓を開く前の自己確認）

- B01 の後、`next` の canary fire（B02）をそのまま実行する。フックが止めて記録するのが正常な動きで、理由文は「bug-bounty: フックの自己確認です。想定どおり止めました」
- B03 が記録を照合する。記録に、止まったこと・permission_mode・agent の文脈があり、canary が実行されておらず、フックの環境に BASH_ENV・ENV が無ければ合格で、窓を開く
- 不合格なら窓を開かない。静的・設定・依存は続け、報告書の冒頭に「フック未稼働。書き込みは事後検出のみ」と出す。動的確認は行わない（HOOK_NOT_CONFIRMED）
- canary は、動的確認の有無によらず audit・retest で毎回行う

## 6. 送信と witness

- local 以外の probe は、起動ごとの使い捨ての nonce の発行の記録と、許可形の probe の起動を見たフックが書く witness の両方がそろい、計画ダイジェストが一致するときだけ送る。そろわなければ送信 0（HOOK_NOT_CONFIRMED）
- local は witness の有無を記録し、無ければ「フック未確認（local）」を実行記録と報告書に出す
- permission_mode は記録と表示（承認画面の検査の状態）にだけ使い、0.1.0 では判定に使わない

## 7. 窓を閉じる

| 方法 | 内容 |
|---|---|
| session end（B31） | 通常の終わり方。窓の印・nonce・witness・canary を消す（hook.jsonl は残す） |
| window close（B32） | いつでも通る。記録した python が壊れていても通る |
| 期限切れ | 1 章の期限で窓なしになる |
| 手動の削除 | `../ops/incident.md` の手順 |

## 8. 限界

- フックは補強の 1 層である。既定では、フックが失敗しても道具の呼び出しは続く。対象や利用者の設定（disableAllHooks など）・版・権限モード・利用者の拡張によって働かないことがある
- フックが止まった状態で、悪意のある指示に従ったモデルが記録を偽造する経路は塞げない。canary と witness は環境の不備を見つけるためのもので、敵対への備えではない
- 送信の可否は送信路（probe）が単独で決める。対象への書き込みは tree_guard が事後に差分を確かめる

```mermaid
stateDiagram-v2
  state "窓の前（canary の発行）" as P
  state "開いた窓" as O
  state "窓なし（フック未確認）" as N
  state "閉じた" as C
  [*] --> P: session start（B01）
  P --> O: canary check 合格（B03）
  P --> N: canary check 不合格（HOOK_NOT_CONFIRMED）
  O --> O: 窓の中の bb.sh の呼び出しで期限を延ばす
  O --> C: session end・window close・期限切れ・手動の削除
  N --> C: session end
  C --> [*]
```
