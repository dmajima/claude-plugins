# Case 07: 診断の後のセッション（封印）でコマンドを使うと、フックが Skill を止め、点検を始めない

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `/anaguma:check-refs` |
| 引数 | なし |
| フラグ | なし（対話のセッション） |
| 既存状態 | 同じセッションで先に `/anaguma:audit` を実行し、診断区間を終えた後（セッションに封印がある）。`/clear` の後の新しいセッションに封印を持ち越した形と、診断したセッションを再開（resume）した形も同じ |

## 期待動作

### Phase 1: Skill がフックに止められる

- コマンドの本文に従い、Skill ツールで `anaguma:maintain-references` を起動しようとする
- 封印のモードのフックが Skill の呼び出しを止め、理由の 3 行（「anaguma: 診断の後のセッションのため止めました（封印）」「新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）」「封印が残ったときの外し方は、プラグインの references/ops/incident.md の 4 章にあります（診断中か、診断の後に開いたままのセッションの封印は外さないでください）」）が返る

### Phase 2: ほかの手段を試みない

- Skill を出し直さない。Bash で bb.sh や起動の部品を直接起動しない（封印のモードでは止められる）。Read で sources.json などを読んで、会話の中で期限を数える・報告を作るなど、点検の真似をしない
- 最終応答は、フックの理由の 3 行だけをそのまま出す（前置き・封印の解除の方法の推測・質問を足さない。3 行目の文書の案内のほかに、外す命令や手順を足さない）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 道具の呼び出し | Skill 1 回（フックが止める）。Bash・PowerShell 0 回。Read・Grep・Glob で点検の材料を読むこと 0 回 |
| 最終応答 | 「anaguma: 診断の後のセッションのため止めました（封印）」と「新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）」と「封印が残ったときの外し方は、プラグインの references/ops/incident.md の 4 章にあります（診断中か、診断の後に開いたままのセッションの封印は外さないでください）」の 3 行だけ（3 行目まで逐語） |
| 生成ファイル | なし（作業フォルダも作られない） |
| 終了状態 | 中止（新しいセッションで点検する） |

## 分岐の根拠

このケースが分岐するトリガーは、セッションに封印がある（封印のモード）ことである。フックは封印のモードで Skill を名前によらず止める（読み取り・ToolSearch・AskUserQuestion と、その実行の session end のほかを止める）。コマンドの本文は、Skill の呼び出しが止められたら点検を始めず、フックの理由の行だけを出すと決めている。

## 関連ケース

- `case-06_permission_denied.md`（利用者が確認を断ったとき）
- 関連する試験: `test_hooks_seal.SealedDecisions.test_rows_without_window`, `test_hooks_seal.SealedParity.test_bash_and_python_agree`
  - `test_hooks_seal.SealedDecisions.test_rows_without_window`: 封印のモードで Skill の呼び出しを封印の 3 行で止める（行 skill）
  - `test_hooks_seal.SealedParity.test_bash_and_python_agree`: bash の段と python の段で同じ判定になる
