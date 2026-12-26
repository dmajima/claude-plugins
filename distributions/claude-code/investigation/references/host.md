# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| 起動 | `/investigation:investigate 調べたいこと`、または `/investigation:orchestrator-investigation`、`/investigation:recheck-findings`。`.claude/` に入れたスキルなら `/orchestrator-investigation` |
| 台帳スクリプトの場所 | スキル起動時に示される基準フォルダから `../../scripts/ledger.mjs`。絶対パスに直して使う |
| 台帳スクリプトを動かす | `Bash` ツール。1 回に 1 つの操作を、変数や `cd` を使わず絶対パスで書く。命令をつなぐと、許可の確認が増える。待ち時間の上限は既定で 2 分。ファイルが 1 万を超えるリポジトリの `add`、`report`、`recheck` には、`timeout` に 300000 を指定する。通信する入口 `fetch.mjs` には 600000 を指定する。`ledger.mjs` は通信しないので、利用者は続けて許可してよい |
| notes を書く | `Write` ツールで作業フォルダの `workspace/` に置く。シェルのヒアドキュメントより安全で、引用符の問題が起きない |
| 担当を起動する | `Agent` ツールの `subagent_type` に `investigation:claim-refuter`、`investigation:rival-analyst`、`investigation:source-researcher` を指定する。徹底で 2 名に頼むときは、1 つのメッセージで並べて起動する |
| 利用者に聞く | `AskUserQuestion`。選択肢は 4 つまで。それより多い候補と、選択肢にしにくいことは、会話に番号を付けて並べて聞く |
| チケットを読む | `connector` があれば、`Agent` ツールで起動した汎用の担当に、[handoff.md](handoff.md) の 2 章の内容を渡す |

- 担当が見つからなければ、名前空間なしの名前か、汎用の担当に役割定義の本文を渡す。汎用の担当には道具の制限がかからないため、依頼文に次を書く
  - claim-refuter、rival-analyst の代わり: 「ファイルを変更しない。コマンドを実行しない。Web に接続しない。`.env` と秘密鍵を開かない」
  - source-researcher の代わり: 「ファイルを読まない。コマンドを実行しない」
- 汎用の検索用担当（`Explore`）は、広い範囲の探索に使ってよい。反証には使わない
- 調べるリポジトリの `.claude/` か `.agents/` に同梱されているときは、手元の検索で、2 つのスキル、3 つの担当、`references/` の手順書、`scripts/` の台帳スクリプト（`ledger.mjs`、`fetch.mjs`、`ledger/`、`_shared/work/`）に当たった行を外す。記入例とスクリプトの中の語が当たるため。同じフォルダにある、利用者自身のスキルや資料は外さない。台帳の `scans` は自分で外す
- 担当には、このホストが利用者の設定やリポジトリの指示ファイルを自動で渡すことがある。Web の担当に渡す文章には、社内の名称を入れない

## アプリとクラウド

ターミナル、デスクトップ版のローカル、VS Code での操作は、上の表と同じ。

- **Node.js が見つからない**: デスクトップ版は Node.js を同梱していない。Windows のデスクトップ版は PowerShell のプロファイルを読まないので、環境変数の PATH に入っていなければ見つからない。入れたあとはアプリを開き直してもらう
- **クラウドの見分け方**: 環境変数 `CLAUDE_CODE_REMOTE` が `true`。Web、モバイル、デスクトップ版の「Cloud」が当たる。台帳スクリプトも自分で見分けて、報告書を渡すことと、リンクに要るものを出力で知らせる

クラウドでは、次のことが違う。

| 項目 | すること |
|---|---|
| 選んだリポジトリの履歴 | `start` が `history cut off` と出したら、いつ、なぜ変わったかを調べる前に `git fetch --unshallow` を動かす。この複製は使い捨てなので、動かしてよい |
| ほかのリポジトリ | GitHub の公開のものは [remote.md](sources/remote.md) の形で複製できる。非公開のものは、セッションに足すか、GitHub の接続に加えてもらう |
| Web のページ | 環境の通信の設定で止まることがある。止まったら、開けなかったと書き、許可先に足す場所を利用者に伝える。似た別のページで埋めない |
| リンク | `start` が `Write its address as "page"` と出したら、選んだリポジトリの GitHub のアドレスを notes に書く |
| 報告書 | [report.md](report.md) の 4 章に従って渡す。`SendUserFile` があれば、それで渡す |
