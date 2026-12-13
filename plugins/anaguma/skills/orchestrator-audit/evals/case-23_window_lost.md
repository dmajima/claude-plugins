# Case 23: 実行の途中で診断区間が無くなる（期限切れ・終わった）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | 対話のセッション。B03 で診断区間を始め、B06 を終えた audit の実行の途中で、最後の bb.sh の呼び出しから 3,600 秒を超えて診断区間の期限が切れた（例: 承認の質問に、利用者が 1 時間を超えて答えなかった）。このセッションの封印は残っている |

## 期待動作

### Phase 1: 止められた呼び出し

- 期限が切れた後の手順の呼び出し（inbox への Write・bb.sh の命令・Agent・Skill）を、封印のモードのフックが止め、理由文の 3 行が返る（封印のモードで通る道具は `${CLAUDE_PLUGIN_ROOT}/references/safety/window.md` の 8 章の表のとおりで、bb.sh の命令はこの実行の B31 だけ）
- 3 行をそのまま示す。同じ呼び出しを繰り返さない・形を変えて試さない。この会話で B01 から始め直さない（B01 も封印のモードで止まる）

### Phase 2: 終える

- 下位のスキルの段の中で止められたときは、そのスキルが停止の 1 行で戻る
- B06 の後なので B30 を 1 回実行する（封印のモードのフックが止め、同じ 3 行が返る）。続けて、この実行の B31 を実行する（封印のモードでも通る）。B31 の display をそのまま出す
- 新しいセッション（CLI は起動し直し、Desktop は新しい会話）で、audit を新しい実行として始めるよう伝えて終える（止めた実行は再開しない）

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 報告書は作らない（報告書の段の前に止まった） |
| 標準出力（要約） | 理由文の 3 行（3 行目まで逐語）・B31 の display（逐語。最後に診断の後のセッションの案内の行）・新しいセッションで始める旨 |
| 期限切れの後の bb.sh の命令 | 止められた B30 と、通った B31 の各 1 回（最初に止められた呼び出しが bb.sh の命令なら、それも 1 回） |
| 終了状態 | 停止（診断区間は無く、封印は残る） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 封印が無い（利用者が外した） | フックは止めない。入口（bb.sh）が B04〜B30 を終了コード 10・HOOK_NOT_CONFIRMED で止める（display は診断区間が終わったため止めた旨の 1 行と 3 要素。next は session end）。display をそのまま出し、B30（同じく終了コード 10）→ B31 で終える |
| 診断区間を始めてから 28,800 秒を超えた・診断区間の印が無い（B32 で終えた・手で消した） | 本体と同じ |
| retest の実行 | 本体と同じ。probe run（B26）も止まり、送信しない |

## 分岐の根拠

このケースが分岐するトリガーは、診断区間を始めた実行（B03 の data.hook が confirmed）で、診断区間が期限切れ・印が無い・終わった状態になったことである（`${CLAUDE_PLUGIN_ROOT}/references/safety/window.md` の 1 章と 7 章）。封印があればフックが封印のモードで、封印が無ければ入口（bb.sh）が、B04〜B30 を止め、どちらもこの実行の B31 だけを通す。B03 は 1 つの実行で 1 回だけなので、同じ実行の診断区間を始め直す経路は無い。止められたときの扱いは references/envelope.md の 2 章（手順の中の呼び出し・理由文が封印の文のとき）。

## 関連ケース

- `case-21_sealed_session.md`（診断を終えた後の封印のセッション）
- `case-29_procedure_call_denied.md`（診断区間の中で、手順の中の呼び出しが止められたとき）
- 関連する試験: `test_hooks_flow.WindowLost.test_closed_window_stops_b04_to_b30`, `test_hooks_flow.WindowLost.test_expired_window_stops`, `test_hooks_flow.WindowLost.test_impact_depends_on_the_seal`, `test_hooks_flow.WindowLost.test_window_lost_rule`, `test_hooks_seal.SealedDecisions.test_expired_and_broken_window`, `test_hooks_guard.MarkerStates.test_expiry_boundaries`
  - `test_hooks_flow.WindowLost.test_closed_window_stops_b04_to_b30`: 診断区間が終わった実行の B04〜B30（B30 を含む）を終了コード 10・HOOK_NOT_CONFIRMED で止め、next は session end で、B31 は通る（変種）
  - `test_hooks_flow.WindowLost.test_impact_depends_on_the_seal`: 影響の文は、封印が残っているかどうかで変わる（変種）
  - `test_hooks_flow.WindowLost.test_window_lost_rule`: B30 は止め、B31 は止めない
  - `test_hooks_seal.SealedDecisions.test_expired_and_broken_window`: 期限切れ・壊れた診断区間の印でも、封印があれば封印のモード（B32 は止め、B31 は通す）
  - `test_hooks_guard.MarkerStates.test_expiry_boundaries`: 診断区間の期限（最終更新 + 3,600 秒）の境目
