# ホスト別の補足（GitHub Copilot CLI）

共通の手順のうち、GitHub Copilot CLI で読み替えることだけを書く。

| 共通の手順の言い方 | GitHub Copilot CLI での行い方 |
|---|---|
| スキルを呼ぶ・切り替える | `/<スキル名>` を使う。`/skills list` で、読み込まれたスキルを確かめる |
| コマンドの入口 | 無い。実装は `/orchestrator-coding`、設計は `/orchestrator-design` |
| 対話 UI で確認する | 会話で尋ねる |
| 担当（`agents/` の役割）に依頼する | 登録された担当は無い。[agents/](../agents/) の `<役割>.md` の本文と、限った作業範囲を、許可された委譲の機能に渡す |

役割の定義では、使える操作を制限できない。依頼に、その役割に必要な権限だけを書く。レビューの担当（`impl-reviewer`・`architect`・`test-engineer`）には、コードを書き換えないことを明記する。
