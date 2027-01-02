# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| スキルを呼ぶ（`invoke(skill: …, args: …)`） | Skill ツールで `deep-code-review:<スキル名>` を起動する。連携は `connector:<スキル名>`。利用者は `/deep-code-review:<スキル名>` と入力できる |
| 標準・簡易の入口 | `/deep-code-review:code-review-standard [対象]` と `/deep-code-review:code-review-quick [対象]`。モードは決まっているので、尋ねない |
| 作業ツリーの整理の入口 | `/deep-code-review:clear-worktree <作業 ID>` |
| 利用者に尋ねる（`UserChoice(…)`） | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる |
| 担当に委譲する（`delegate(role: …)`） | Agent ツールで、登録済みの `deep-code-review:<役割名>` を起動する。独立した担当は、1 つのメッセージで並べて起動する。モデルと使える道具は、役割の登録に含まれている |
| チームレビュー | 次の節 |
| コマンドの実行の許可 | `Bash(dotnet *)`・`Bash(npm *)` のように、利用者かプロジェクトの設定で許可されたものだけを動かす。許可が無ければ SKIPPED と理由を残す |
| `connector` の操作 | スキルのほかに、`/connector:github-read`・`/connector:github-post`・`/connector:azure-read-pr`・`/connector:azure-post`・`/connector:azure-approve-pr` のコマンドがある |
| シェル | Windows では Git Bash で動かす。Git Bash の無い Windows は対象外 |

## チームレビュー（Step 4-T）

チームを作る道具（`TeamCreate`・`TeamDelete`）があれば使う。無ければ、名前を付けて起こした役割に、`SendMessage` で議論させる。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| チームを作る | `TeamCreate` に、チームの名前と説明を渡す。無ければ、この段は要らない |
| メンバーを起動する | Agent ツールに、メンバーの名前（`name`）と `deep-code-review:<役割名>` を渡す。`TeamCreate` を使ったときは、チームの名前（`team_name`）も渡す |
| タスクを作る・割り当てる | `TaskCreate`・`TaskUpdate`・`TaskList`。無ければ、起こすときの文と `SendMessage` で伝える |
| 議論させる | `SendMessage` で、名前を宛先にして、指摘と反論をやり取りさせる。役割どうしが連絡できなければ、主担当が、それぞれの指摘をほかの役割へ渡して反論を集める |
| 全員に終了を伝える | `SendMessage` で、まだ動いているメンバーごとに `shutdown_request` を送る |
| チームを片付ける | `TeamDelete`。無ければ、全員が終わったことを確かめて終える |

役割に名前を付けて起こせないか、起こした後に続きを頼めなければ、選んだ役割を個別に委譲する。
