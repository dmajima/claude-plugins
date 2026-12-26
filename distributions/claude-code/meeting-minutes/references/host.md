# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| スキルの呼び方 | Skill ツールで `meeting-minutes:<スキル名>` を起動する。外部取得を頼む相手は `connector:ailead`。利用者は `/meeting-minutes:<スキル名>` と入力できる |
| 通し手順の入口 | `/meeting-minutes:minutes-md` と `/meeting-minutes:minutes-docx`。どちらも `minutes-composer` に、同じ操作名と引数を渡す |
| 利用者への質問 | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる |
| 作成者から独立した担当 | Agent ツールで、作成の会話を引き継がない新しいエージェントを起こし、`minutes-reviewer` の手順に従わせる |
| シェルの選び方 | Windows では Git Bash で動かす |
