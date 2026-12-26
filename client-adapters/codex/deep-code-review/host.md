# ホスト別の補足（Codex）

共通の手順のうち、Codex で読み替えることだけを書く。

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| スキルを呼ぶ（`invoke(skill: …, args: …)`） | `$deep-code-review:<スキル名>` を使う。連携は `$connector:<スキル名>` |
| 標準・簡易の入口 | コマンドは無い。PR なら `$deep-code-review:pr-review`、ほかは `$deep-code-review:code-review` に、`mode=standard` か `mode=quick` を付ける |
| 作業ツリーの整理の入口 | `$deep-code-review:pr-review clear-worktree <作業 ID>` |
| 利用者に尋ねる（`UserChoice(…)`） | 質問の機能があればそれを使い、無ければ会話で尋ねる |
| 担当に委譲する（`delegate(role: …)`） | 登録された担当は無い。`agents/<役割名>.md` の本文、要る参照の絶対パス、限った作業範囲を、許可されたサブエージェントの機能に渡す |
| 役割ごとの道具 | `linter-static-analysis`・`test-runner`・`dependency-safety` の 3 役は、読み取り・検索と、許可されたコマンドの実行。ほかの 10 役は、読み取りと検索だけ。委譲の文に書いて守らせる |
| チームレビュー | チームの作成・メンバーどうしの連絡・終了の機能がそろっていなければ使わない。選んだ役割を個別に委譲し、親が結果を照合して統合する |
| コマンドの実行の許可 | 今のセッションの承認とサンドボックスの設定で動かせるものだけ。動かせなければ SKIPPED と理由を残す |
| シェル | Windows では PowerShell が使われる。`.sh` を動かすときは、Git の導入先にある `bin\bash.exe` を絶対パスで起こす。`REVIEW_TASK_ID=… bash …` のように変数を前に付けた命令は、全体をその `bash.exe` の `-c` に渡し、中の引用符は一重引用符にする。または、`$env:REVIEW_TASK_ID` などを決めてから、`bash.exe <スクリプトの絶対パス> <引数>` で起こす |
