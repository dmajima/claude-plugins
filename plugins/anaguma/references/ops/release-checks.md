# リリースの前の確かめ（release-checks）

メンテナ向け。このプラグインの守りの一部は、Claude Code の振る舞い（フックの入力・/clear の形・道具の欄）に頼る。リリースの前と、README の「最低版と実機の確認」の表より新しい Claude Code（Claude Desktop に同梱の版を含む）で動作を確かめるときに、この文書の項目を確かめる。利用者は行わなくてよい（利用者には確かめる手段が無い）。

## 1. Claude Code の振る舞いの確かめ

| 項目 | 確かめること | 変わっていたときの影響 |
|---|---|---|
| Desktop の /clear の形 | 背景の作業（サブエージェント）が動いている間の /clear が、セッションの中の clear（前のセッションの SessionEnd の reason と、新しいセッションの SessionStart の source が clear）のままか | 新しいセッションを作る形（reason が other・source が startup）に変わると、前のセッションの封印が clear でない終わり方として外れ、古い session_id のサブエージェントの道具の呼び出しが封印の外になり得る |
| Desktop の新しいセッションを作る形の /clear | 背景の作業が動いていないときの /clear（新しいセッションを作る形）で、前の会話の文脈とサブエージェントの完了の知らせが、新しいセッションに来ないか | 来るなら、その形でも封印の外に前の会話の内容が届く |
| /clear の後のサブエージェントの呼び出しの session_id | CLI の対話と Desktop の Code の面で、/clear の後のサブエージェントの道具の呼び出しと完了の知らせが、新しいセッションの session_id で来るか | 前の session_id で来ると、持ち越した封印が掛からない |
| /clear の前と後の会話の記録のフォルダ | cd の後の /clear で、フックの入力の transcript_path（前のセッションの SessionEnd・新しいセッションの SessionStart・サブエージェントの呼び出し）が、`~/.claude/projects/` の下の同じフォルダを指すか | 別のフォルダになると、cd の後の /clear では封印が結び付かない |
| Desktop の同期の写し | Desktop にアップロードしたプラグインが `~/.claude/plugins/synced/` の下に同期され、CLI のセッションでも有効になるか | 2 つの写しが有効だと、canary check が診断区間を始めずに続ける（「anaguma が 2 つ有効です」の表示。静的・設定・依存の診断は続き、検証環境への動的確認はしない）。振る舞いが変わったら README の「導入手順」の E を直す |
| 道具の欄と回答の形 | Bash・PowerShell・AskUserQuestion・Agent の入力の欄と、AskUserQuestion の回答の形（CLI は「, 」でつないだ文字列・Desktop の Code の面は並び）が、許可名（`../safety/window-allowlist.json`）と合うか | 欄が増えると診断区間の中の呼び出しが止まり、回答の形が変わると ANSWER_NOT_BOUND で止まる（どちらも止める側に倒れる） |
| 作業フォルダへの書き込みと権限モード | auto で作業フォルダ（`~/.claude/.local/plugins/anaguma/work/`）に書けるか。default・acceptEdits での止まり方 | README と固定文 FT-S3 の権限モードの記述を直す |

確かめた結果は、README の「最低版と実機の確認」の表と `limits.md` の確認日に書く。振る舞いが変わっていて、プラグインを直すまでに時間がかかるときは、その版での注意を README と `limits.md` に書く。

## 2. 公開の関門

- 両方の OS（Windows の Git Bash と Linux）で自己試験（`bash references/scripts/entry/bb.sh selftest`）の全件を通す
- 面の表と許可名に、観測の参照の無い値が残っていないことを、環境変数 BB_RELEASE_GATE=1 を付けた `references/scripts/tests/run_all.py --pattern "test_lint_surface_gate.py"` で確かめる（`../scripts/checks/CLAUDE.md` の利用ルール 10）
- 参照資料の点検（`/anaguma:check-refs`）を回し、確認日を改める（`check-refs.md`）
- 出典台帳の人の確認: 0.1.0 は、持ち主の判断で、AI の確認と決定論の検査だけで公開する（拠り所と残ることは `../provenance/provenance.md` の 9 章）。上流から新しく取り込んだ版と、人が確かめた版では、確認者の役割と日付を出典台帳（9 章の表と `../provenance/provenance.json` の `human_review`）に書いてから公開する
