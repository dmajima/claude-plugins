# Case 22: 診断の後の作業を封印の無い新しい会話で始める

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | case-01 の audit を終えた後に、新しい会話（CLI は起動し直し、Desktop は新しい会話）で "/anaguma:retest BB-1a2b3c4d-0001" |
| 引数 | Skill の args = `retest BB-1a2b3c4d-0001` |
| フラグ | なし |
| 既存状態 | 診断した前のセッションの封印は、そのセッションの session_id のもの（前のセッションが終われば SessionEnd のフックが移す。異常終了なら制御面に残る）。新しいセッションには診断区間の印も封印も無い。指摘は未対応で、検証環境を登録済み。cwd は対象の外 |

## 期待動作

### Phase 1: 開始

- 前のセッションの封印は、このセッションの道具の呼び出しを止めない。Skill の起動と B01（`session start --mode retest`）を case-11 と同じく実行する（新しい実行 ID）

### Phase 2: 以後

- case-11 の Phase 1 の B02 から Phase 4 までと同じ。この実行の B03 が、このセッションに診断区間と封印を置く

## 期待出力

| 項目 | 期待値 |
|---|---|
| 封印の理由文 | 出ない |
| AskUserQuestion | 1 回（case-11 と同じ） |
| 終了状態 | 成功（case-11 と同じ。B31 の display の最後に、このセッションの診断の後のセッションの案内の行が出る） |

## 変種

| 変種 | 期待動作 |
|---|---|
| Desktop の Code の面で、背景の作業（サブエージェント）が動いていないときに /clear した後のセッション | 確かめた版（Desktop に同梱の Claude Code 2.1.341）では、Desktop が新しいセッションを作る形（前のセッションの終わり方は clear でない・新しいセッションの始まりは startup）になり、封印は持ち越されない（前のセッションの封印は、終わったセッションの封印として移る）。新しい会話と同じく本体のとおり進む |
| /clear の後のセッションに、前の会話の内容かサブエージェントの完了の知らせが届いた | 背景の作業が動いていた形で、封印が持ち越されている（`case-21_sealed_session.md` の変種）。このセッションで作業を続けず、新しい会話で作業するよう伝える |

## 分岐の根拠

このケースが分岐するトリガーは、このセッションに診断区間の印も封印も無いことである。封印はセッション（session_id）ごとの印で、別のセッションを止めない（`${CLAUDE_PLUGIN_ROOT}/references/safety/window.md` の 8 章）。新しいセッションに封印が掛かるのは、診断区間か封印のあるセッションが /clear で終わって持ち越されたときである（再開したセッションは同じ session_id なので封印に戻る）。Desktop の Code の面の /clear の 2 つの形は確かめた版の振る舞いで、版によって変わり得る（同じ 8 章）。

## 関連ケース

- `case-21_sealed_session.md`（同じ会話で続けたときは封印で止まる）
- `case-11_retest_finding_id.md`（retest の正常系）
- 関連する試験: `test_hooks_seal.SealHook.test_end_moves_only_own_seal`, `test_hooks_seal.SealHook.test_resume_restores_and_new_session_does_not`, `test_hooks_seal.ClearCarry.test_not_carried`
  - `test_hooks_seal.SealHook.test_end_moves_only_own_seal`: SessionEnd のフックはそのセッションの封印だけを移し、ほかのセッションの封印に触れない
  - `test_hooks_seal.SealHook.test_resume_restores_and_new_session_does_not`: 新しいセッション（別の session_id）の startup と clear には、終わったセッションの封印を戻さない（別のセッションの再開も戻さない）
  - `test_hooks_seal.ClearCarry.test_not_carried`: clear でない終わり方の後のセッションと別の作業フォルダのセッションには、封印を持ち越さない（変種）
  - フックの試験（`hooks/tests/test_hooks.sh`）の hk-k-other-session と hk-k-other-session-edit: ほかのセッションの封印だけがあるとき、このセッションの Bash と Edit を止めない
