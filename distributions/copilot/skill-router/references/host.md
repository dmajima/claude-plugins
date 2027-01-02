# ホスト別の補足（GitHub Copilot CLI）

共通の手順のうち、GitHub Copilot CLI で決まることだけを書く。

| 共通の手順の言い方 | GitHub Copilot CLI での行い方 |
|---|---|
| 対象ホスト（`HOST`） | 利用者が指定した `claude` か `codex`。検索できるのは、この 2 つのカタログだけ。Copilot CLI のカタログは扱えない |
| スキルを呼ぶ | `/suggest-skill` |
| 質問機能 | 会話で尋ねる |

## 自動推薦は無い

この配布物は、自動推薦のフックと、それを操作する `skill-router` スキルを含まない。
入力に合うスキルを自動で知らせることも、その操作（`router-status`・`router-rebuild`・`router-toggle`・`router-embedding-cache`）もできない。頼まれたら、そのことを伝えて終わる。同じ端末に Claude Code か Codex の自動推薦があっても、ここから代わりに操作せず、それぞれの版で操作するよう案内する。
用途に合うスキルを探すことは、`suggest-skill` でできる。
