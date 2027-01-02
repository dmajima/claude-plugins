# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| スキルを呼ぶ・切り替える | Skill ツールで `coding:<スキル名>` を起動する。利用者は `/coding:<スキル名>` と入力できる |
| コマンドの入口 | 実装は `/coding:coding`、設計は `/coding:design` |
| 対話 UI で確認する | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる |
| 担当（`agents/` の役割）に依頼する | Agent ツールで、下の表の登録名を指定して起動する。レビューでは、実装の会話を引き継がない新しいインスタンスを使う |

## 登録済みの担当

| 役割の定義 | 登録名 | 使える操作 |
|---|---|---|
| `code-implementer` | `coding:code-implementer` | 閲覧・検索・編集・コマンドの実行 |
| `impl-reviewer` | `coding:impl-reviewer` | 閲覧・検索 |
| `test-engineer` | `coding:test-engineer` | 閲覧・検索・コマンドの実行 |
| `architect` | `coding:architect` | 閲覧・検索 |

使える操作とモデルは、登録済みの定義で決まる。
`deep-code-review` プラグインにも、同じ名前の `architect` と `test-engineer` がある。責務と起動の場面が違い、`test-engineer` は使える操作も違う。取り違えないように、`coding:` を付けた登録名で指定する。
