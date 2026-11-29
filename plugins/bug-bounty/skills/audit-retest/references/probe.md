# probe の起動（B25・B26）

retest の動的な再現確認（検証環境への GET・HEAD）の起動の作法を定める。送るかどうか・何を送るかは送信路（probe）が単独で決め、本スキルは B25 の next の命令をそのまま起動するだけである。送信路の規則の正本は `${CLAUDE_PLUGIN_ROOT}/references/scripts/probe/`（probe_net.py・witness.py・breaker.py）、作法は `${CLAUDE_PLUGIN_ROOT}/references/safety/nondestructive.md`・`breakers.md` で、本書と食い違えばスクリプトが正。段の中の位置は [procedures.md](procedures.md) の 5 章。

## 1. 前提

- B12（step=retest）の data.approved が true であること。承認は計画ダイジェストに束縛され、作成から 600 秒で失効し、probe が使うと使い捨てになる（承認の後に手間取らない）
- B25 が発行する nonce は 300 秒で失効する。B25 と B26 の間で利用者の返事を待たない・ほかの道具を挟まない
- local 以外は、窓の中のフックが B26 の起動を見て書く witness が要る。フック未確認（窓なし）の local 以外は送られない（HOOK_NOT_CONFIRMED）

## 2. probe prepare（B25）

`bash "<ENTRY>" probe prepare --run <R>` を実行する（B12 の next は空なので、この形で組み立てる）。

| B25 の結果 | 動作 |
|---|---|
| 終了コード 0・data.prepared が true・next に `probe run …`（B26） | display をそのまま出し、3 章で B26 を起動する |
| 終了コード 0・data.prepared が false（送れない理由の 3 要素。NOT_APPROVED・HOOK_NOT_CONFIRMED・NO_ENV・PROD_UNSUPPORTED など） | display を出し、B26 を実行せずに next の `retest version --run <R>` へ |
| 終了コード 0・data.prepared が false・data.detail が cowork_dynamic（Cowork。OUT_OF_RELEASE_SCOPE） | display をそのまま出し、B26 を実行せずに next の `retest version --run <R>` へ。この場合は停止ファイルが残っていても終了コード 13 にならない |
| 終了コード 13（停止ファイルが残っている〔display に消し方〕・記録の書き込みの失敗など） | display を出して `audit-retest: 停止（終了コード 13）`。停止ファイルを消すのは利用者で、本スキルは消さない |
| 終了コード 1・2・12 | display を出して停止（[procedures.md](procedures.md) の 1.2） |

Cowork では B26 も最初に同じ確かめをし、送信 0（data.sent が 0・data.detail が cowork_dynamic）で返す。Cowork の計画には動的確認が無いので、ふつうは B25 に届かない。

準備ができたときの display（そのまま出す）:

- 1 行目: 区分（ローカル・検証環境）・ホスト・GET / HEAD の件数・最長の秒数と、「次の命令は Bash の timeout を T ミリ秒にして、背景に回さずに実行します」
- 停止ファイルの案内: 全セッション共通とこのセッションだけの 2 か所のパスと、OS ごとの作り方（Git Bash・PowerShell・cmd）
- 補助の止め方（PID ファイル）・フック未確認（local）の注記・権限モードが auto・bypassPermissions のときの注記（該当するときだけ）

## 3. probe run（B26）の起動

1. B25 の display を出し終えたら、同じ応答の中で続けて Bash を 1 回だけ呼ぶ
2. command は B25 の next の command の文字列のまま（`bash "<ENTRY>" probe run --run <R> --plan-hash <H> --nonce <N>`）。plan_hash と nonce を写し直さない・組み立て直さない
3. Bash の timeout には next の timeout_ms（1〜600000 の整数）をそのまま入れる。省略しない・短くしない・長くしない
4. run_in_background を指定しない（背景に回すと、承認の後も上限まで送り続け得る）
5. 命令の前後にコマンドを付けない（`&&`・`;`・`|`・リダイレクト・環境変数の前置・`cd`）

- 窓の中のフックは、B26 の形・timeout・背景の有無・発行の記録を照合し、合えば witness を書いて通す。合わなければ止める（`audit-retest: 停止（フックが止めた）`。形を変えて試し直さない）
- probe は自分の期限（予定所要 + 60 秒。上限 540 秒）で、Bash の timeout より先に終わる。終わるまで次の道具を呼ばない

## 4. probe run の結果

| B26 の結果 | 動作 |
|---|---|
| 終了コード 0（送信と照合・遮断器で停止〔BREAKER_TRIPPED〕・停止ファイルで停止・期限・送信 0〔理由の 3 要素〕を含む） | display をそのまま出し、next の `retest version --run <R>` へ |
| 終了コード 13（停止ファイルが残っている・同じ対象の動的確認が実行中・記録の書き込みの失敗） | display を出して `audit-retest: 停止（終了コード 13）` |
| 終了コード 2（Bash の timeout が next の timeout_ms より短い） | `audit-retest: 停止（終了コード 2）`。timeout を直して再実行しない（新しい実行で始め直す） |
| 終了コード 1 | `audit-retest: 停止（終了コード 1）` |

- display の照合の行（計画・送信・応答・計画外 0・停止理由）・所有確認の結果・前段の WAF・CDN の手掛かり・導出値のファイルのパスは、スクリプトの集計である。件数を数え直さない・言い換えない
- 応答の本文は probe が保存も出力もしない。導出値のファイル（probe-results.json）を開いて要約しない
- 他者のデータらしき応答で止めたときは、display に固定文 G が出る。本文を求められても出さない（保存されていない）
- 遮断器や停止ファイルで止まった後は、自動では再開しない。再開は利用者が停止ファイルを消し、新しい実行で行う

## 5. 承認画面と送る値

- 送る値（反射の目印・リダイレクト先の `.invalid` の宛先・ヘッダの行・型の合わない値・比較の値・上の階層をたどる相対の経路）は、B24 が実行の nonce から作って計画に入れる。モデルは送る値を作らない・足さない・変えない
- 承認画面（B14 の display と、承認の問の本文）の 2 行目の内容に、要求ごとの経路・パラメータ・確認のクラス・件数が出る。送る値は出ない。利用者はこれを確かめて承認する。まとめた表示（確認のクラスごとの件数）のときは、要求ごとの経路とパラメータは plan.json の dynamic.requests にあり、利用者が開く（場所は B14 の data.plan_file）
- 能動の確認（入力値を送る確認）が計画に入るのは、検証環境・自身と自社・副作用が無いと静的レビューで確かめた経路だけ（スクリプトが決める）。公開アドレスでは、計画の先頭の所有確認の GET に通らなければ、入力値を送る確認を probe が送らない
- POST などが要る指摘は計画に入らない（NEEDS_STATE_CHANGE）。手動確認の手順は報告書に出る

## 6. 停止ファイル

- 実行中の送信を止める手段は停止ファイルである。全セッション共通（`~/.claude/.local/plugins/bug-bounty/control/STOP`）とセッションごと（`control/{session_id}/STOP`）の 2 か所で、どちらでも止まる。作り方は B25 の display にある
- 作るのは利用者（別のターミナルからでよい）。本スキルは停止ファイルを作らない・消さない
- probe は各要求の前に両方を確かめ、最長で送信の間隔 + 10 秒で止まる
- Esc は応答を止める操作で、実行中の送信が止まるとは限らない（計画本文の中断の文 FT-B3）。Esc・TaskStop・Bash の打ち切りは、probe の処理を止めない（停止ファイルで止める）
- 停止ファイルが残っていると、次の実行の B25 は始めない（display に消し方が出る）。手順の全体は `${CLAUDE_PLUGIN_ROOT}/references/ops/incident.md`

```mermaid
sequenceDiagram
  participant M as audit-retest
  participant B as bb.sh
  participant H as フック（窓）
  participant P as probe（B26）
  M->>B: B25 probe prepare
  B-->>M: display（停止ファイル）・next（B26・timeout_ms）
  M->>H: Bash（B26 の command・timeout = timeout_ms・背景なし）
  H-->>H: 形と発行の記録を照合し witness を書く
  H->>P: 通す
  P-->>M: 照合の display・next（retest version）
```
