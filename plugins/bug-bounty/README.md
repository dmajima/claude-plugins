# bug-bounty

自社が管理するサービス、または書面の承諾がある受託開発先の顧客の環境について、コード・依存関係・設定を診断し、根拠付きの指摘・修正案・修正後の再確認結果を報告書にまとめる防御用のプラグインです。本版（0.1.0）は本番と顧客の環境の動的確認に未対応です（本番は 0.2.0 で追加予定。予定であり約束ではありません）。

名称にかかわらず、報奨金制度（バグバウンティ）とは無関係です。自社の資産、または書面の承諾がある受託開発先の顧客の環境を対象にした防御目的の診断専用で、それ以外の第三者の資産への利用は想定していません。
診断結果は安全の証明ではありません。未検出は問題が無いことを意味せず、検出が誤りの場合もあります。
実行時の承認や入力は記録であり、診断の権限を与えるものではありません。管理者の承諾は利用者が別に得てください。
範囲外の宛先への送信は、プラグインの送信路が拒否します。それ以外の検査（対象への書き込みなど）は Claude Code のフックに依存し、設定・版・権限モードによっては働きません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code がスキル動作中に参照することはありません。

## 提供機能

| 機能 | 種別 | 説明 |
|-----|------|------|
| `/bug-bounty:audit` | コマンド | 診断一式。範囲と承諾の確認 → 静的レビュー → 依存と公開 CVE の照合 → 設定監査 → 指摘の検証 → 報告書（要約と詳細の 2 ファイル） |
| `/bug-bounty:retest` | コマンド | 修正後の再確認。版確認・静的の再検査と、自身・自社の検証環境（local・staging）への GET・HEAD だけの再現確認 |
| `orchestrator-audit` | スキル | audit と retest の入口。封筒の `next` に従って各段を進める |
| `audit-scope` | スキル | 資産の区分・範囲・承諾・動的環境の登録 |
| `audit-static` | スキル | 静的レビュー（IPA「安全なウェブサイトの作り方」・健康診断・10 大脅威・事案に基づく観点） |
| `audit-config` | スキル | 設定監査（IaC・CI/CD・Web サーバと TLS・BaaS など） |
| `audit-deps` | スキル | lockfile の依存と OSV・GitHub Advisory・KEV・EPSS の照合 |
| `audit-report` | スキル | 報告書の生成と表示 |
| `audit-retest` | スキル | 修正後の再確認の手順 |
| `maintain-references` | スキル | 知識資産と出典の鮮度の点検（月次の運用向け） |
| `static-reviewer` | エージェント | 静的レビュー（packet ごと） |
| `config-auditor` | エージェント | 設定監査（packet ごと） |
| `dependency-analyst` | エージェント | 照会の結果の解釈（到達性・適用の可否） |
| `finding-verifier` | エージェント | 指摘の候補の検証（7 問の関門） |
| `hooks/hooks.json` | フック | 診断の窓の中と、診断したセッションの封印のモードで道具の呼び出しを検査する（それ以外は bash の組み込みだけで即終了。mcp__workspace__bash の名前の道具の呼び出しでは毎回 guard.sh が起動し、自己確認の命令のときだけ判定する） |

範囲・承諾・宛先・重大度・状態・理由コードの判定は、モデルではなくスクリプト（`references/scripts/`。Python の標準ライブラリだけ）が行います。

```mermaid
flowchart LR
  A["/bug-bounty:audit"] --> S["範囲と承諾"]
  S --> P["静的・設定・依存"]
  P --> V["指摘の検証"]
  V --> R["報告書（要約・詳細）"]
  R --> F["利用者が修正"]
  F --> T["/bug-bounty:retest"]
  T --> J["版確認・静的の再検査・検証環境への GET/HEAD"]
  J --> R
```

## 導入手順

### 使える面

| 面 | 扱い |
|----|------|
| Claude Code（CLI） | 対象 |
| Claude Desktop の Code の面（Local のセッション） | 対象。CLI と同じ手順・同じ保存先で動きます |
| Claude Desktop の Cowork とチャット | 対象の外。今の Claude Desktop では、Cowork とチャットは 1 つの形で、クラウドで動き、フォルダの許可で手元のファイルに触れます。0.1.0 では、開始の時（session start）か canary check が止めます（SURFACE_UNSUPPORTED）。対応は 0.2.0 の予定です（予定であり約束ではありません） |
| クラウドのセッション（CLAUDE_CODE_REMOTE が true） | 対象の外。開始の時に止まります（SURFACE_UNSUPPORTED） |
| ほかの面（IDE の拡張・Code の面の SSH のセッションなど、確かめていない面） | 対象の外。入口の値（CLAUDE_CODE_ENTRYPOINT）が cli・sdk-cli・claude-desktop のどれでもない（値が無いときを含む）と、開始の時か canary check で止まります（SURFACE_UNSUPPORTED） |
| Code の面の WSL のセッション | 対象の外（プラグインを使えません） |
| シェルの道具（Bash・PowerShell・mcp__workspace__bash）が無い面 | 対象の外。診断を始めず、この面では診断を実行できない旨の固定文だけを出します（ほかの名前のシェルは数えません） |

止まったときは、表示の「次の手段」のとおり、使える面の新しいセッションで始めてください。Cowork とチャットで止まることと、そこでの入口の値は、まだ実機で確かめていません（「限界と未確認の点」の節）。

CLI の対話と Code の面（対話のセッション）では、診断のサブエージェントは背景で動きます（`-p` は前景で動きます）。完了を待つ間の注意は「限界と未確認の点」の節にあります。

### 前提

| 要件 | 必須 | 用途 |
|------|------|------|
| Claude Code | 必須 | 最低版の扱いは「最低版と実機の確認」の節 |
| bash | 必須 | 入口のスクリプト（`bb.sh`）とフック。Windows は Git Bash（Windows のホーム側の基点は USERPROFILE の下だけを使い、HOME の値は使いません。USERPROFILE が無いと開始の時に止まります） |
| Python 3.9 以上（標準ライブラリのみ。venv の部品つき） | 必須 | 診断のスクリプト。実行のたびにプラグインが作業フォルダに venv を作り、終わると消す（パッケージは入れない）。Debian 系では python3-venv が要る |
| git 2.38 以上 | 必須 | 対象リポジトリの読み取り（読み取りの決まった呼び出しだけ）。2.38 より古いか版を読めないときは git を呼ばず、診断は進みません（safe.bareRepository=explicit が 2.38 より前の版では黙って効かないため） |
| sha256sum か shasum | 必須 | 記録した python の確かめ。どちらも無ければ、開始の時に止まります |

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install bug-bounty@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

```bash
git clone https://github.com/dmajima/claude-plugins <local-path>
cd <local-path>
git checkout main
```

```text
/plugin marketplace add <local-path>
/plugin install bug-bounty@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、セッション起動時に自動更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "type": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    }
  }
}
```

`autoUpdate: false` の場合は `/plugin update` で最新化します。

顧客の環境を診断するときは、自動更新を有効にせず版を固定し、更新は内容を審査してから展開してください（`references/ops/env-guide.md` の 3 章と同じ扱い）。更新で外部への通信や保存の挙動が変わると、承諾書の前提が変わることがあります。版を固定するには、B のローカル複製で、審査したコミットを checkout して使う方法があります。

### D. 依存関係のインストール

依存関係なし（`plugin.json` の `dependencies` は空）。

### E. Claude Desktop で入れる

- Desktop の Customize > Plugins から、マーケットプレイスを追加する（GitHub の `dmajima/claude-plugins`）か、プラグインのフォルダ・.zip をアップロードして入れます。Code の面は、プロンプト欄の「+」の Add plugins からも入れられます（公式の文書の経路です）
- Desktop にアップロードしたプラグインは、CLI の Claude Code には出ませんでした（Windows・Desktop 6.28899.6。確認日 2026-11-30）。CLI で使うときは、CLI に別に入れてください
- 同じプラグインの 2 つの写し（Desktop から同期した写しと CLI で入れた写しなど）が同時に有効になると、診断の窓を開かずに止まります（表示に「bug-bounty が 2 つ有効です」）。どちらか片方だけを有効にしてください
- Windows の Code の面では Git for Windows（Git Bash）が要ります。無いと Bash の道具の代わりに PowerShell になり、bb.sh を起動できない旨の固定文を出して止まります
- 顧客の環境を診断するときは、CLI と同じく審査した版を使ってください（「C. 自動更新の有効化」の注意）

### 動作確認（自己試験）

プラグインのルートで次を実行すると、単体・結合の試験と lint とフックの試験を、順序を変えた 2 回を並列で回します（Windows・Git Bash で約 8 分、Linux で約 2 分）。

```bash
bash references/scripts/entry/bb.sh selftest
```

結果は 1 行の JSON（件数・各回の所要時間・未実施の試験の ID と理由・python と Claude Code の版）で、終了コード 0 が全件成功です。Windows では、シンボリックリンク・FIFO・POSIX の権限を作れない試験が「未実施（環境）」になります。

## 使い方

### スラッシュコマンド

```text
/bug-bounty:audit target="<対象の絶対パス>"
/bug-bounty:retest target="<対象の絶対パス>" [指摘 ID]
```

推奨の起動は、作業領域（対象とは別のディレクトリ）を作業ディレクトリにして Claude Code を起動し、対象を絶対パスで指定する形です。初回は資産の区分（自身・自社・顧客）と範囲を確かめ、顧客の資産では承諾の記録を入力します。

診断は新しいセッションで始めてください。同じ会話で先に対象を読ませると、範囲を登録する段の前にモデルが対象の文言に触れ、範囲の判断が影響を受け得ます（スクリプトが「対象を読んだ」と数えるのは bb.sh の段だけです。「限界と未確認の点」の節）。

retest も audit と同じく `target=` で対象を指定します。指摘 ID・`ids=`・`report=` と併せて使え、その対象の指摘から選びます（指摘を指定しなければ、最新の報告の未解消の指摘から選びます）。別の対象の指摘 ID・報告 ID を併せると、どちらも捨てずに引数の誤りとして止まります。`target=` を省くと、指摘 ID か報告 ID の対象、どちらも無ければ作業ディレクトリの Git のルートが対象になり、そこに範囲が登録されていなければ、`target=` で対象を指定する手順を表示します。

### Claude Desktop（Code の面）

- Code の面（Local のセッション）では、CLI と同じく、作業領域を作業ディレクトリにした新しいセッションで同じコマンドを使います
- Code の面で、Claude Code の対話の印（CLAUDE_CODE_SESSION_ATTENDED）が無いときは、対話か非対話かを「確認中」として始め、最初の確認への回答で決めます（「Claude Desktop での振る舞い」の節）
- Cowork とチャットでは使えません（「使える面」の節）

### 自然言語

| 発話例 | 起動 |
|-------|-----|
| 「このリポジトリをセキュリティ診断して」 | `orchestrator-audit`（audit） |
| 「直したので再確認して」 | `orchestrator-audit`（retest） |
| 「参照資料の鮮度を点検して」 | `maintain-references` |

## 安全機能の前提

送信路（probe）は、承諾と範囲の記録・計画ダイジェスト・承認・フックの witness がそろったときだけ、自身・自社の検証環境へ GET・HEAD を送ります。それ以外の層は補強であり、次の前提と限界があります。

- 送信とフック: 送信路を通らない送信と対象への書き込みの検査は Claude Code のフックに依存し、利用者や対象リポジトリの設定・版・権限モードによって無効になることがあります。フックが止まった状態で、悪意のある指示に従ったモデルが記録を偽造する経路は、プラグインでは塞げません。
- 承認: 実施の承認は Claude Code の確認の仕組みで表示されます。利用者が導入した拡張や設定で、確認が出ない・自動で承認されることがあり、検出できません。画面の承認は AI が表示するため、AI の誤動作や対象内の文言による省略・偽装を、技術的には防げません。補うのは、送信路の拒否と、承認と実施の事後の照合です。
- 権限モード: 権限モードが auto・bypassPermissions でも、本版は検証環境（staging）の動的確認を行います。ただし、モデルが承認の質問を経ずに送信路を起動した場合に、Claude Code の権限の確認で人が止める経路が、auto・bypassPermissions ではありません（残余のリスク）。承認画面に権限モードを毎回表示します。人の確認を確実に挟みたいときは、権限モードを default または acceptEdits にして実行してください。静的・依存・設定の診断は、どのモードでも実行できます。
- 中断: Esc などの中断では、実行中の送信が直ちに止まるとは限りません。送信は件数・速度・時間の上限で自動停止します。
- 対象リポジトリ: 推奨の起動は、作業領域を作業ディレクトリにして、対象を絶対パスで指定する形です。対象リポジトリを作業ディレクトリにする場合は、開始前に対象の設定（.claude/・.mcp.json・.claude-plugin/ など）を検査して示します。顧客の資産は、非対話では開始せず、対話でも対象の設定が見つかれば開始しません。自身・自社の非対話は、対象の設定が対話で確認した基準と一致するときだけ続行します。対象の設定が PATH などの危険な環境変数を上書きしている場合は、対話・非対話とも開始しません。対象リポジトリの設定（フック・MCP など）は Claude Code の仕組みで診断側で動くことがあり、プラグインでは止められません。
- 誤用の抑止と本版の範囲: 第三者の資産への誤用を抑止する仕組み（範囲の確認・承諾の記録・所有確認）を持ちますが、実行できないことは保証しません。本版は本番と顧客の環境の動的確認に未対応です。
- 動作要件: 動的確認の前に、フックの自己試験で拒否が効くことを確かめます。確かめられない場合は、版にかかわらずローカル以外の動的確認を実行しません。実機で動作を確認した Claude Code は 2.1.317（確認日 2026-11-22）。作業ディレクトリ外への書き込みの拒否設定（公式文書で 2.1.314 以降）を推奨します。

### フックが働かないときの振る舞い

- フックのスクリプト（`guard.sh`）が見つからない・起動できないとき、フックの command は終了コード 127 などで終わります。Claude Code はこれを止める合図として扱わないので、道具の呼び出しはそのまま進みます（素通り）。このとき witness が残らないので、送信路はローカル以外への送信を 0 件にします。
- フックの判定（python の段）は 20 秒で打ち切り、窓の中と封印のモードでは道具の呼び出しを止める側に倒します（窓を開く前の自己確認は窓を開かない側、回答の記録は記録しない側）。`hooks.json` の timeout は 30 秒（SessionStart・SessionEnd は 10 秒）です。Claude Code の打ち切り（道具の呼び出しの続行）が起きるのは bash の段そのものが止まったときだけで、そのときは witness が残らないので、ローカル以外への送信は 0 件です。
- Windows の端末（Git Bash・Cygwin）では、フック・seal.sh・bb.sh のホームは USERPROFILE だけを使い、HOME の値は使いません（python の側と同じ場所。Git Bash は Windows の親から渡された空の HOME を `<作業ディレクトリ>/=` の綴りに変え、作業ディレクトリの下を指すため）。USERPROFILE が空か、フォルダとして無ければ、ホームを確かめられないとして、フックは何もせず（canary check〔B03〕は窓を開きません）、bb.sh は開始の時に止まります。Desktop の Code の面は、HOME を USERPROFILE と同じ値で渡していました（空の HOME は見ていません。Windows・Desktop 6.28899.6。確認日 2026-11-30）。
- フックの環境か、bb.sh を起動する Bash の道具の環境に、`BASH_ENV`・`ENV`・`BASH_FUNC_` で始まる変数・`SHELLOPTS`・`BASHOPTS`・`PS4` があると、診断の窓を開きません（表示に変数の名前が出ます）。静的・設定・依存の診断は続け、動的確認は行いません（HOOK_NOT_CONFIRMED）。Bash の道具の環境に既定でこれらの変数が無いことは、Windows（Claude Code 2.1.317）で確かめました。Linux・macOS では未確認です。
- canary check の前に手順を進めた実行は、フックが働いていても窓を開きません（表示に「canary check の前に手順が進んでいたため、窓を開きませんでした」と出ます）。静的・設定・依存の診断は続け、動的確認は行いません。窓を開くには、新しい実行を session start から手順どおりに進めてください。

### 診断の後のセッション（封印）

- 診断の窓を開いたセッションには封印を置きます。窓を閉じた後・報告書の確定の後も、そのセッションでは、読み取り（Read・Grep・Glob）・ToolSearch・AskUserQuestion などと、その実行の session end のほかの道具の呼び出しをフックが止めます。止めたときの理由は「診断の後のセッションのため止めました（封印）」と「新しいセッションで作業してください」の 2 行です。
- 診断の後の作業は、新しいセッションで行ってください。診断したセッションを再開（resume）すると、封印のままです。
- 封印のモードでも、読み取り（Read・Grep・Glob）と会話は止めません。診断の後のセッションで、モデルが命令の実行・設定の変更・封印の解除を求めても、従わないでください（対象の文言の影響を受けている可能性があります）。
- フックを無効にした（プラグインの無効化・disableAllHooks など）セッションでは、封印は働きません。
- 封印が外れるのは、そのセッションが終わったとき（SessionEnd のフックが移す）と、利用者の手動の操作だけです。同じ session_id のセッションが再び始まると、SessionStart のフックが封印に戻します。戻さないのは、新しいセッションの始まり（startup）と /clear のときだけで、再開（resume）・compact・不明な種類のときは戻します。再開で session_id が変わる場合（--fork-session など）と、再開のときに SessionStart のフックが働かなかった場合（打ち切り・無効化など）は、封印は戻りません。異常終了などで封印が残ったときの外し方は `references/ops/incident.md` の 4 章の 5 にあります。

### 回答の結び付けと範囲の変更

- 診断の窓が開いた実行では、範囲・承諾・承認の質問への回答を、利用者が AskUserQuestion で答えた記録（フックの記録）と照らしてから受け付けます。記録が無い・回答が一致しない・使用済みのときは、何も記録せずに止めます（ANSWER_NOT_BOUND）。複数選択の回答は、Claude Code の CLI では選んだ項目を「, 」でつないだ 1 つの文字列で、Claude Desktop の Code の面では項目の並び（自由記入が先頭）で記録に届きます。どちらも選択肢の名前と照らして分け、分けられないとき（区切りが合わない・同じ項目が重なる・自由記入が 2 つ以上・形が違う）は、選んだ項目を落とさないよう結び付けずに止めます。承認の質問の文には、送信先（スキーム・ホスト・ポート）と計画ダイジェストの先頭が入り、その実行で入力した検証環境の承諾の期間と、回答の結び付けの無い登録の印（窓を開いていない実行で登録した環境と、質問なしで登録するループバックの環境）も入ります。顧客の承諾の確認の問には、入力した承諾の要点（顧客名・承諾書・期間）が入ります。動的環境の登録の質問には、登録する宛先と版の取り方が入ります。AI がこれを省くと、承認にも登録にもなりません。
- 回答の記録は、AskUserQuestion の呼び出しの前の判定（フック）が通した呼び出しだけに作ります。呼び出しの前の判定が打ち切られた・働かなかったときは記録せず、ask record が止まります（ANSWER_NOT_BOUND）。窓の中の AskUserQuestion には、問と選択肢の決まった欄（question・header・options・multiSelect、label・description）のほかを入れられません（入れた呼び出しは止まります）。診断の窓を開くとき、そのセッションに前から置かれた回答の記録は消します。同じ質問を出し直したときは、前の質問への未使用の記録を使用済みにします。
- 窓が開いていない実行（フック未確認）は照らせないので、回答は AI が書いた申告のまま受け付け、実行記録に answer_binding: none を残します。このとき、ローカル以外への送信は 0 件です。
- 範囲（動的環境）・資産区分・承諾・所有確認のトークンを変えられるのは、その実行で bb.sh の対象を読む段より前の対話（scope-only と、audit・retest の範囲の確定・動的環境の登録の段）だけです。その段の後は、スクリプトが変更を受け付けません（SCOPE_CHANGE_AFTER_READ）。範囲は `/bug-bounty:audit target="<対象の絶対パス>" scope-only` で登録し直します。

### Claude Desktop での振る舞い（Code の面）

- 確認中: Code の面で CLAUDE_CODE_SESSION_ATTENDED が無いときは、対話か非対話かを「確認中」として扱います（診断の窓が開いた実行だけ）。最初の確認（audit は ①、retest は計画の承認か動的環境の登録の問）への回答がフックの記録と結び付いたときに対話になります。結び付かなければ ANSWER_NOT_BOUND で止まり、確認中のあいだ 2 回目の質問は出しません（MODE_UNDETERMINED）。対話に上がった後も、判定のたびに回答の記録・使用済みの印・窓を照らし、外れたら確認中に戻して止めます。CLAUDE_CODE_SESSION_ATTENDED が 0 のときは確認中にしません。観測した Code の面のセッションでは、この印は 1 でした（対話。Desktop 6.28899.6。確認日 2026-11-30）
- 範囲の持ち越し: 確認中の Code の面の audit では、範囲を登録した後でも毎回 ① と ② の 2 回の確認が出ます。前回からの差分の確認は ① と同じ呼び出しで出ます
- 権限のモード: Code の面のセッションの権限のモードの既定は、利用者の設定の既定のモードです（観測では auto でした。Desktop 6.28899.6。確認日 2026-11-30）。auto のときの扱いと残余のリスクは「安全機能の前提」の「権限モード」のとおりです

### 限界と未確認の点

- フックが動かない実行（フック未確認）では、モデルが作業フォルダの実行の状態（state.json）を書き換えられるので、対象を読んだ後の範囲の変更を止める判定を外せます。この実行は回答も結び付けません（answer_binding: none）。ローカル以外への送信は、witness が無いので 0 件のままです。
- 対象を読んだかどうかは、対象を読む bb.sh の段（在庫の走査から事後の確認まで）を実行したかで判定します。手順の外の読み取り（窓の中で、モデルが先に Read を使うなど）・診断を始める前の同じ会話での読み取り・作業ディレクトリが対象のときに起動の時点で読み込まれる対象の設定（CLAUDE.md など）は数えません。範囲の確定の質問にも、対象の中の文字列（リモート・受容の理由）が入ります。範囲の登録は利用者の回答で行いますが、その前にモデルが対象の文言に触れていないことは確かめません。診断は新しいセッションで、作業ディレクトリを対象の外にして始めてください。
- 入力を書き換えるほかのフック（updatedInput）と併用しないでください。照合した命令・回答と、実行される命令・記録される回答の一致は保証しません。ほかのフックが updatedInput で AskUserQuestion の回答を入れると、質問は人に示されずに、その回答で答えたことになりました（Windows の CLI。確認日 2026-11-30）。
- フックより前に Claude Code 自身がパスを解決する場合、UNC などのネットワークの場所の綴りへの通信は、フックの検査の前に起き得ます。
- Windows でない OS では、/net の自動マウントの場所も、窓の中のパスの欄の検査・対象の中のリンク・git の値で止めます。/net は、綴りの先頭のほか、. と .. を字句どおりに解いた綴りでも判定します（/./net/…・/usr/../net/… と、/net/<ホスト>/../.. のように途中で /net を通って戻る綴りを含みます）。対象の中のリンクの文字列は、リンクのあるフォルダと結んでから解きます（../../net/… も止まります）。窓の中のパスの欄の相対の綴りは、フックの入力の作業ディレクトリ（cwd）と結んでから解きます（作業ディレクトリが分からないときは、. や .. を含む相対の綴りを止めます）。窓の中のパスの欄（Read の file_path・Grep の path・Glob の path と pattern・Write の file_path）の値が ~ で始まるとき（~ だけ・~/…・~<名前>/…。前後の空白などを除いた後の形）も止めます。Claude Code が ~ をホームに展開して開くかを確かめていないためです（名前の途中の ~ は止めません）。Glob の pattern は、path を基点にしても解きます（path が相対なら作業ディレクトリと結んだもの。作業ディレクトリも分からなければ、path のある Glob を止めます）。基点と結んで解いた経路で根の直下に来る部分にワイルドカード（* ? [ ]）・波括弧・逃がし（\）・extglob の括弧（@(…)・+(…)・!(…) など）がある pattern と、波括弧の選択肢が .. を含むか / で始まる pattern も止まります。path の側も同じく見ます。path と pattern を / でつないだ綴り（path が相対なら作業ディレクトリと結んだもの）を 1 つの式として、根の直下に来る部分にワイルドカード・波括弧・逃がし・extglob の括弧があるか、波括弧の選択肢が .. を含むか / で始まると止まります（path「/n?t/<ホスト>」と pattern「*」、path「/{net,x}/<ホスト>」など。逃がしを外した綴りと、/net に届くかも見ます）。次は見分けません: 波括弧の選択肢の先頭や区切りの後の ~（Claude Code と glob の実装が展開するのは先頭の ~ だけ、という前提です）・作業ディレクトリが根（/）か /net の下のときの、. と .. を含まない相対の綴り（net/… など。path の無い Glob の相対の pattern を含みます。フックの bash の段が速い経路で通します。そこで Claude Code を起動することは珍しいので、直していません）・リンクの先がさらに別のリンクを通る綴り・/net の外の自動マウントの場所（ローカルのパスの綴りのままネットワークに接続し得ます）。対象が /net の下にあるときは、対象の中のリンク（相対の文字列を含む）でも止まるので、写しで診断してください。作業ディレクトリが /net の下にあるときは、窓の中の . や .. を含む相対の綴りが止まります。封印のモードでは、Windows でない OS の Read・Grep・Glob のパスの欄に . や .. の部分（/./・/../ と、../ や ./ で始まる相対の綴りなど）があると、/net に届かない綴りでも止まります。また、path を付けた Glob と、/ で始まり根の直下にワイルドカードなどがある pattern の Glob も止まります。
- Bash の道具の環境の検査は、B03 の時点の印だけを見ます。窓を開く前に入り込んだ環境の不備を見つけるためのもので、敵対への備えではありません。
- 窓の中の Bash は command・description・timeout の 3 つの欄だけを許します。run_in_background（false を含む）・dangerouslyDisableSandbox などを付けた呼び出しは止まります。Claude Code の版の更新で Bash の道具の欄が増えると、窓の中の Bash が止まり診断が進まなくなることがあります。観測と審査を経た許可名の更新で直ります。
- 窓の中の PowerShell は command・description の 2 つの欄だけを許します（timeout・run_in_background などを付けた呼び出しは止まります）。Claude Code が PowerShell の道具に渡す鍵として観測したのが、この 2 つだけだったためです（Windows の CLI の 2.1.317 の `-p`。確認日 2026-11-30）。版の更新で欄が増えると、窓の中の PowerShell が止まることがあります。観測と審査を経た許可名（window-allowlist.json の command_tools.PowerShell.input_keys）の更新で直ります。入口のスキルは窓の中で PowerShell を使いません。
- 診断の途中で、実行中のシェルの命令を背景に回す操作（Claude Code の版によっては Ctrl+B など）をしないでください。回すと、窓を閉じた後と封印の後も動き続け得ます。フックは利用者の操作を止められません。サブエージェントは、対話のセッションでは初めから背景で動き、スキルがその完了の知らせを待ちます（次の項）。
- CLI の対話と Code の面（対話のセッション）では、Claude Code の Agent の道具に前景を選ぶ欄が無く、診断のサブエージェントは背景で動きます（`-p` は前景で動きます）。スキルは完了の知らせを待ってから次へ進むので、待つ間に別の作業を頼まないでください（割り込むと手順が乱れ、診断が止まることがあります）。背景のサブエージェントの道具の呼び出しにもフックが掛かり、窓の中は許可の一覧で判定し、診断の後（窓を閉じた後）は封印のモードで読み取りの道具などだけになります。対象が作業ディレクトリの外にあるときに、背景のサブエージェントの対象の読み取りに許可の確認が出るか、権限のモードで決まるかは、Claude Code の版と権限のモードによります（`-p` の背景のサブエージェントは確認を出せず、作業ディレクトリの外の読み取りは許可されませんでした。対話のセッションでは確かめていません）。
- 完了を待たずに次の packet を求めても、スクリプトは次の packet を発行せず、待っているエージェントの結果の書き込みと取り込みを求め直します。取り込みの前に報告書を作ると、その packet の範囲は「未実施（取り込みの終わっていない packet）」となり、「異常なし」には数えません。同じ結果を 2 回取り込もうとしたとき、再発行の後に前の結果を取り込もうとしたとき、報告書の後に取り込もうとしたときは、使い方の誤り（終了コード 2）で止まり、記録は変わりません。session end の表示に「取り込みの終わっていない packet」の行が出たら、その範囲は判定していないので、範囲を絞って新しいセッションで再実行してください。
- 診断の途中と直後に、/clear・新しい会話・--fork-session を使わないでください。背景のサブエージェントの知らせが、封印の無いセッションに届き得ます（診断の後の作業は、診断の終わりの表示が出て、背景のサブエージェントが終わってから、新しいセッションで始めてください）。
- ホームが UNC などのネットワークの場所にある環境では、窓の中の Write が止まり、診断を進められません。
- AskUserQuestion の回答の記録（PostToolUse のフック）は、Claude Code の CLI と Claude Desktop の Code の面（Desktop 6.28899.6・同梱の Claude Code 2.1.330）で、回答の欄の形と、PreToolUse と PostToolUse に同じ tool_use_id が渡ることを確かめました（2026-11-30）。複数選択の回答の形は面で違い（CLI は「, 」でつないだ 1 つの文字列、Desktop の Code の面は項目の並び）、スクリプトは確かめた 2 つの形だけを選択肢に分けます。版の更新で形が変わったときは、窓の中の承認と範囲の質問が ANSWER_NOT_BOUND で止まり、対話の診断が進みません（止める側に倒れます）。AskUserQuestion の入力の欄が増えたときは、AskUserQuestion の呼び出しそのものが止まります。
- 回答の結び付けが確かめるのは、問の文が発行したものと同じであることと、回答が利用者の AskUserQuestion の回答であることだけです。承認する宛先（送信先）が正しいかは、利用者が問の文で確かめてください。
- 1 つのセッションのフックの判定の記録（hook.jsonl）が 16 MiB を超えると、そのセッションでは回答を記録しません（結び付けが止まります。新しいセッションで作業してください）。
- 窓の中の Glob の pattern・path と Grep の path は、位置によらず、区切りが 2 つ続く綴りと NT の名前空間の接頭辞の形を含むと止まります（波括弧の中も含みます）。このため、src/??/ のような 2 文字の名前のフォルダを表す Glob の pattern（区切り・? 2 つ・区切りの形）も止まります。Read の file_path は、JS の trim と同じ文字（空白・全角空白・BOM など）を前後から除いた先頭の綴りで判定します（Windows の 2.1.317 の `-p` では、Claude Code が先頭の空白・全角空白・BOM・タブを除き、区切りを `\` にした絶対パスに直してからフックに渡し、その形で開くことを確かめました。ほかの OS と版は未確認です）。Glob の path と pattern をつないだ綴り（path の末尾と pattern の先頭のどちらにも区切りが無ければ / を挟みます）が、区切り 2 つか NT の名前空間の接頭辞の形を含むと止まります（どの OS でも。path を付けた Glob では、pattern が ??/ で始まる形も止まります）。Windows でない OS では、pattern を path を基点にしても解いて /net を判定し、根の直下に来る部分のワイルドカード・波括弧・逃がし・extglob の括弧も止めます。path の部分も展開される実装に備えて、path と pattern を / でつないだ綴りも 1 つの式として同じ判定にかけます（path の側の根の直下のワイルドカードなども止まります）。Claude Code の Glob が path と pattern をどうつなぎ、どの実装で展開するかは確かめていません。
- 対象の中のシンボリックリンク・junction は、開始前の記録（tree snapshot）でリンクの文字列だけを確かめ、ネットワークや装置の場所（UNC・NT の名前空間の接頭辞など）を指すものがあれば診断を止めます（TARGET_LINK_NETWORK。示すのは数と対象の中の相対パスだけで、リンクの先は開きません）。開始前の記録は、割り当てたネットワークドライブのドライブ文字を指すリンク・読めない種類の reparse point（クラウドの同期のプレースホルダなど）を見分けられません。開始前の記録と終了時の比較は、git が無視するフォルダと入れ子のリポジトリの中を含むすべてのリンクの文字列を、その中の最初の git を呼ぶ前に確かめ、ネットワークの綴りなら診断を止めます（作業ツリーの走査は、開始前の記録と終了時の比較の中のどの git の呼び出しよりも前に動くので、作業ツリーのリンクを経る形は git に触れずに止まります。それより前の段の git〔対象を決める rev-parse・リモートを読む config --get〕は、作業ツリーにも索引にも触れません）。判定しないのは、入れ子の .git のフォルダの中のリンク（多層の備えとして確かめる HEAD・objects・refs・commondir のほか）・リンクの先のリンク・lstat が「無い」と返す名前のリンク（Windows の末尾のピリオドや空白の名前など）です。リンクの文字列は戻せる形で記録します（UTF-8 で表せないときは、表せないバイトを \xNN にし、印を付けて区別します）。開始前の記録と終了時の比較は git に作業ツリーをたどらせないので、junction の下を git が一覧して入れ子の .git を読むこともありません（junction はほかのリンクと同じく、たどらずに 1 件として記録します）。git が無視するファイルの中のリンクでもネットワークの綴りなら在庫（B15）はたどらずに報告書の注意の節に数だけを出し、開始前の記録にネットワークのリンクか git の値があれば B15〜B17 も同じ理由（TARGET_LINK_NETWORK）で止まります。開始前の記録が無い・読めない・形が違う・検査不能で終わっている（B06 が上限や git の段で記録を打ち切った）ときも、B15〜B17 は同じ理由で止まります。
- 開始前の記録（tree snapshot）は、対象の中のどの深さでも、名前が CLAUDE.md・CLAUDE.local.md・.claude・.mcp.json・.claude-plugin の項目を数えて記録します。一覧の名前だけで数え、中身を開かず、リンクはたどらずにその名前の 1 件として数えます。名前は大文字小文字・書式の文字・末尾の空白とピリオドの違いによらずに比べます。示す相対パスは先頭の決まった件数までで、隠し文字などは置き換えます。数える所は開始前の記録が歩く所と同じで、git が無視するフォルダと入れ子のリポジトリの作業ツリーを含みます。数えないのは、1 件に畳んだ入れ子のリポジトリの .git のフォルダの中・リンクの先・一覧できない所・対象の外です。CLI と Desktop の Code の面では、記録するだけで止めません（推奨の起動では作業ディレクトリが対象の外にあり、対象の中の CLAUDE.md は読み込まれません）。
- .git の値（.git のファイルの gitdir の行・commondir・.git/config と config.worktree の値・objects/info/alternates の行）にネットワークや装置の場所の綴りがあると、git を呼ばずに診断を止めます（TARGET_LINK_NETWORK）。設定の値は git 自身に解かせ（作業用の空のフォルダで `git config --file … --no-includes --null --list` を呼びます）、その出力を改行を変えずにバイト列から読んで、git が解いた鍵と値で判定します。出力が UTF-8 として不正なときと、名前の形が普通でない鍵（小節の中の CR・TAB などの制御文字）があるときは git を呼びません。url.<base>.insteadOf・pushInsteadOf は、書き換えの先（鍵の小節の base）もネットワークの綴りを確かめます。gitdir の行と commondir は git と同じ規則でバイト列から切り出し、基点と結んで . と .. を字句どおりに解いた経路でも確かめてから、元の綴りのまま部分ごとにリンクを確かめます。社内のファイルサーバーを core.hooksPath やリモート（remote の url）に使うリポジトリも止まるので、その場合はそれらの設定を含まない写しで診断してください。git を呼ばなかったときは、開始前の検査（B05）の表示に「対象で git を呼んでいません（理由）」の行が出ます。開始前の記録（tree snapshot）と終了時の比較（tree verify）の「検査不能」の表示にも、同じ理由の文が出ます。
- 開始前の記録（tree snapshot）と終了時の比較（tree verify）は、git に作業ツリーをたどらせません（`git ls-files --others` と `git status` を使いません。git は未追跡のフォルダの中の入れ子の .git〔.git のファイル・フォルダ・リンク〕を読み、その gitdir の行・commondir の値と、その先の HEAD・objects・refs を開くためです）。索引は `git ls-files -s` で読みます（sparse checkout の設定を無効にして呼ぶので、git が索引の skip-worktree の項目の名前を確かめに lstat することはありません）。未追跡の一覧は、作業ツリーを lstat だけでたどって集め（リンク・junction の下へは降りず、1 件として記録します。最上位の .git を除き、git が無視するフォルダの中も見ます）、索引の項目と submodule の下を除き、無視の判定だけを `git check-ignore --no-index --stdin` に聞いて作ります（check-ignore は作業ツリーを一覧しません。与えたパスの祖先のフォルダの .gitignore を開くので〔Git for Windows は、その .gitignore が junction だとリンクとして拒まずに開きます〕、名前が .gitignore に当たる項目と、フォルダごとに git と同じ綴りで引き直した <フォルダ>/.gitignore が、リンク・junction・reparse point か普通でない種類〔FIFO など〕なら、.git の名前にも当たる同じ項目であっても、git を呼ばずに止めます。ネットワークの綴りなら TARGET_LINK_NETWORK、ほかは「検査不能」です）。入れ子のリポジトリ（フォルダごとに git と同じ綴りで <フォルダ>/.git を lstat で引き直し、当たった項目を持つフォルダ。大文字小文字の扱いは、フォルダごとの区別を含めてファイルシステムが決めます）は、中の項目を一覧に載せずにフォルダ 1 件として記録します。引き直しで当たらない綴りの違う .git（.GIT や書式の文字を挟んだものなど）は確かめるだけで、ほかの項目と同じく中も記録します。走査の中で入れ子の .git（大文字小文字・末尾の空白とピリオドの違う綴りを含みます）を多層の備えとして確かめ、.git のリンクの文字列・gitdir の行・commondir の値か、git が開く所（HEAD・objects・refs・commondir）のリンクの文字列がネットワークや装置の場所を指すと診断を止め（TARGET_LINK_NETWORK）、.git がリンク・値が正規の形でない・git が開く所がリンク・一覧できないフォルダがあると、記録は「検査不能」になります（示すのは対象の中の相対パスだけです）。この走査はフォルダと git が無視するもの（node_modules・ビルドの出力など）も数え、50 万件か記録の時間の上限（90 秒）を超えると「検査不能」になります（その場合は、それらを含まない写しで診断してください）。入れ子の gitdir の行の絶対パスが割り当てたネットワークドライブのドライブ文字で始まるときは、最上位の .git と同じく、確かめの lstat がその共有に接続します。UTF-8 で表せない名前（不正なバイト・対にならないサロゲート）の項目があると記録は「検査不能」になります（表示では U+FFFD に置き換えます）。無視の判定に渡すパスの量が 32 MiB を超えたときも「検査不能」です。終了時の比較は、1 件に畳んだ入れ子のリポジトリの中・リンクと junction の先・git が無視するファイル・一覧できない所・lstat が「無い」と返す名前の変化を見ません。
- git は、確かめた作業ツリーの根を作業ディレクトリに、その親を GIT_CEILING_DIRECTORIES に（根が最上位のときを除く）して、safe.bareRepository=explicit・core.multiPackIndex=false と、sparse checkout の設定を無効にする core.sparseCheckout=false・sparse.expectFilesOutsideOfPatterns=true・index.sparse=false と、索引を項目の後ろから順に読ませる index.threads=1 を付けて呼びます（対象の設定〔config.worktree を含みます〕にこれらの鍵があっても、コマンド行の値が勝ちます。sparse checkout の対象では、git が索引を読むときに skip-worktree の項目の名前〔索引の値で、根の外やネットワークの場所の綴りもあり得ます〕を lstat し、cone と index.sparse の対象では索引を読む段で tree のオブジェクトを .git/objects に書くためです。index.threads が 2 以上だと、git は索引の末尾の EOIE が指す位置から拡張を読み、プラグインの索引の確かめと読み方が食い違うためです）。次のときは git を呼びません（開始前の検査でリモートを読めず、開始前の記録〔tree snapshot〕は「検査不能」になり、診断は進みません）: git の探索の経路（対象から最初の .git まで）に bare の形のフォルダ（HEAD があり、objects/ と refs/ か commondir を持つもの）がある / 最初に見つかった .git が厳しい形でない（HEAD がリンクでないファイルで「ref: refs/」と名前と改行だけか、小文字の 16 進のコミットの値と改行だけ、objects/ と refs/ がリンクでないフォルダ。合わないときは上のフォルダの .git へも進みません） / gitdir の行・commondir の値が正規の形でない（前後の空白・制御文字・U+2028 などの区切り・引用符・UTF-8 として不正なバイト、Windows ではドライブの無い絶対パスとドライブ相対など） / .git/config か config.worktree に include（include.path・includeIf の path。~ で始まるものを含む）がある / 対象の設定に core.excludesFile か core.attributesFile がある / core.worktree が確かめた作業ツリーの根と違う所を指す / objects/info/alternates に、空の行と # で始まる行のほかの行がある / 対象の .git の中（hooks・objects・refs など、深さによらず）にシンボリックリンク・junction・reparse point（クラウドの同期のプレースホルダを含む）がある / 対象の .git の中（深さによらず）に、UTF-8 で表せない名前のリンクかフォルダ、または FIFO・ソケット・装置がある（git のフォルダの直下の fsmonitor--daemon.ipc の Unix のソケットは除きます。macOS の git の内蔵 fsmonitor の常駐が置くもので、固定のフラグの core.fsmonitor=false で git は触れません。常駐の作業ファイル〔fsmonitor--daemon.ipc と fsmonitor--daemon/ の下〕は、git のフォルダの直下と linked worktree の git のフォルダ〔worktrees/<id>/〕の直下のものを、開始前の記録と終了時の比較に載せません。git worktree のほかの作業ツリーの常駐のソケットでは止まるので、git fsmonitor--daemon stop の後か写しで診断してください） / 対象の索引（.git/index）が sparse の形（sparse index）か分割の形（split index）か、頭と拡張の並びが読めない形（EOIE が並びの最後でないか 2 つある・EOIE の offset が項目の終わりと違う・頭の並びのハッシュが合わない・git が見る位置〔末尾のハッシュの前〕に EOIE の形がある・TREE・REUC・UNTR・FSMN・EOIE・IEOT のほかの拡張の印がある）か、32 MiB を超える（git は索引を読む段で、sparse の形では tree のオブジェクトを、分割の形では sharedindex の更新時刻を .git に書くため） / 対象の索引（.git/index）があり、対象の設定に extensions.objectFormat があるのに、core.repositoryformatversion の最後の値が 1 でない（版の鍵が無いと、git は objectFormat を捨てて SHA-1 で索引を読むため） / .git の中が 10 万件を超える / 根の親の綴りに一覧の区切りの文字（Windows は ;、ほかの OS は :）か制御文字があって天井を付けられない（根が最上位のときを除く） / Windows でない OS で、HEAD を読めないか、objects/・refs/ に検索の権限が無い（git はその .git を無効とみなして上のフォルダの .git へ進むため） / 対象の設定に部分 clone の鍵（extensions.partialClone・remote の promisor・partialCloneFilter）がある / extensions.refStorage が files でない（reftable など） / .git の remotes か branches のフォルダに項目がある（git が remote の URL を読む古い形） / git の版が 2.38 より古いか読めない。include・alternates・リンク・部分 clone・reftable・sparse index・split index を使うリポジトリは、clone し直した写し（部分 clone は --filter を付けずに、reftable は --ref-format=files を付けて）で診断してください。
- git の include・alternates はたどりません（1 つでもあれば git を呼びません）。作業ツリーをたどる命令（ls-files --others・status など）は使いません（開始前の記録と終了時の比較が git に頼むのは、rev-parse・ls-files -s・check-ignore だけです）。対象の設定の core.excludesFile・core.attributesFile は、値によらず git を呼ばない理由になります（git がパスとして開き、その先のリンクをたどり得るため。利用者のグローバルの設定の値は、利用者の環境として確かめません）。core.worktree は、ファイルシステムに触れずに綴りの完全一致（大文字小文字も揃えません）で比べ、確かめた作業ツリーの根と同じ所を指すときだけ受けます（submodule の .git/modules/<名前>/config の形。リンクを経た綴りは受けません）。git worktree の作業ツリーのように作業ツリーの外の絶対パスを指す gitdir の行は、そのパスの根から部分ごとにリンクを確かめます。gitdir の行の絶対パスが割り当てたネットワークドライブのドライブ文字で始まると、確かめの lstat がその共有に接続します（ドライブ文字は文字列では見分けられません。接続先は利用者の割り当てです）。確かめてから git を呼ぶまでの間の .git の書き換えは扱いません。
- 部分 clone の対象では、git の版によらず git を呼びません。遅延取得を止める GIT_NO_LAZY_FETCH を理解しない版の git では、遅延取得の子の fetch がプロトコルを拒む前に宛先の場所を確かめに行くためです（どの版から効くかは確かめていません。git に渡す決まった環境の GIT_ALLOW_PROTOCOL=none・GIT_NO_LAZY_FETCH=1 は、多層の備えとして残しています）。
- 対象のリモート（remote.origin.url）の値に制御文字（改行・エスケープ・U+2028 などの区切り）か隠し文字（U+202E などの方向の制御・幅の無い文字・タグ文字・異体字セレクタ・既定で無視される未割り当ての文字・Unicode の書式の文字〔Cf。範囲は動いている Python の Unicode の版によります〕など。報告書の隠し文字の印と同じ表です）があるときは、読めないものとして扱い、値を画面にも範囲の記録にも出しません（開始前の検査〔B05〕に理由の行が出ます。範囲の記録と同じリモートか確かめられないので、非対話の実行は範囲を確認済みとして扱いません）。
- 開始前の記録が止めるのは bb.sh の手順だけです。窓の中や封印のモードの Read などがリンクの下を開くことは止めません（対象の文言の影響を受けたモデルは、リンクの下のパスの名前に値を載せ得ます）。Windows でのこの備えは、次の L2R の無効化です。
- Windows では、ローカルのリンクから遠隔の場所への評価（SymlinkEvaluation の L2R）を無効にすることを勧めます。リンクを開いた時点で名前解決・SMB・NTLM の認証が起き得るためです（変更は利用者・管理者の判断。`references/ops/env-guide.md` の 2.2）。L2R の無効化はリンクの評価だけに効くので、あわせて送信 NTLM の制限・外向きの 445 番の遮断・WebClient（WebDAV）の停止と、Windows でない OS では /net の自動マウントの無効化も勧めます（同じ 2.2）。
- 封印を移す SessionEnd のフックと、封印に戻す SessionStart のフックの動きは、Windows で確かめました（CLI の `-p` と対話・Desktop の Code の面。確認日 2026-11-30）。`--resume` と `--continue` は同じ session_id で種類（source）は resume、`--fork-session` は新しい session_id で fork、/clear は前のセッションの SessionEnd の後に新しい session_id で clear となり、fork と clear では封印は戻りません。SessionEnd は、CLI の対話の /exit・Ctrl+C の 2 回・Ctrl+D と、Desktop の Code の面でセッションを画面で終えたときに動きました。Desktop のアプリを終えた後に開き直したセッションは、同じ session_id の resume でした。SDK の再開は未確認です。
- CLI のターミナルのウィンドウを閉じたときと、Desktop のアプリを終えたときは、SessionEnd が来ませんでした。このような終わり方では封印が残り、そのセッションは封印のままです（開き直しても封印のままで、診断の後の作業は新しいセッションで行います）。
- 診断したセッションを再開したときに封印を戻せなかった場合は、起動のときに「診断の後のセッションの封印を戻せませんでした」の 1 行が出ます（`-p` では表示されません。対話の CLI では、会話の記録にフックの知らせとして残ることを確かめました。確認日 2026-11-30）。そのセッションではフックが道具の呼び出しを止めないので、診断の後の作業は新しいセッションで行ってください。
- 同じ session_id のセッションを 2 つの端末で開くと、先に終わった方の SessionEnd のフックが封印を移し、残った方は封印なしで続きます。診断したセッションを複数の端末で開かないでください。
- フックの入力から session_id を読めないときは、制御面に窓の印・封印・canary の待ち（pending）のどれかがあれば、フックはその道具の呼び出しを止めます（どのセッションの記録かを決められないため。窓の中の window close も止まります）。session_id を読めない呼び出しは、残った記録を Claude Code の外で外すまで止まり続けます（外し方は `references/ops/incident.md` の 4 章の 2・5・7）。AskUserQuestion の回答の記録（PostToolUse）は止めず、回答も記録しません。
- canary check（B03）の前の手順の記録（実行の状態の steps・steps_started・read_steps）は、窓が開く前のモデルが書き換えられます。B03 の前に手順を進めたかの判定は、この記録に頼ります。
- macOS・Linux の CLI（Claude Code・Desktop の Code の面）では、ホームの上のフォルダ（/Users・/home など）で起動すると、窓を開く自己確認が記録されず、窓の中の道具の呼び出しも止まります。ホーム・ホームの下のフォルダ・/ で起動してください（Windows の CLI はホームを USERPROFILE に固定しているので、この確かめを当てません）。
- 回答の結び付けが確かめるのは「ハーネスの AskUserQuestion が答えを返した」ことで、人が答えたことではありません（確認中から対話に上がるときも同じです）。人のいない動かし方（予定のタスクなど）は、入口の値が一覧（cli・sdk-cli・claude-desktop）に無ければ、開始の時か canary check で止まります。一覧の値で動く作りかは確かめていません。
- 利用者が「!」（シェルのモード）で打つ命令は、フックを通りません（PreToolUse が来ません。Windows の CLI。確認日 2026-11-30）。フックが検査するのはモデルの道具の呼び出しだけで、診断の窓の中や封印のモードのセッションでも、利用者の「!」の命令は止まりません。
- Cowork とチャット（クラウドで動く形）で、開始の時か canary check で止まることと、そこでの入口の値（CLAUDE_CODE_ENTRYPOINT・CLAUDE_CODE_REMOTE）は、まだ実機で確かめていません。クラウドの入れ物の bash の入口の値が一覧の値と同じで、そこでフックが動かない作りなら、開始の時には止まらず、窓を開かない実行（フック未確認。静的・設定・依存だけを続け、動的確認はしません）になり得ます。Cowork とチャットでは診断を始めないでください。

### 入口のスキルの起動と事前承認

- 入口のスキル（`orchestrator-audit`・`maintain-references`）は、診断中に使わない道具（Edit・WebFetch など）を `disallowed-tools` で外しています。実機の確認（Claude Code 2.1.317）では、この起動が権限の確認になり、`-p` の acceptEdits では起動が止められ、auto・bypassPermissions では許されました。外した道具の効く範囲は、起動したターンと、そのターンのサブエージェントだけです。
- CI（`-p`）と点検のルーチンでは、入口のスキルの起動を事前に許す設定が要ります。`--allowedTools Skill` と、名前で絞った `Skill(bug-bounty:orchestrator-audit)` で起動できることを確かめています。送信路（probe）の起動は事前に許さないでください。事前の許可（allowed-tools を含む）は安全の担保には数えません。
- `-p` の診断（`/bug-bounty:audit`・`/bug-bounty:retest`）には、権限モード auto（`--permission-mode auto`）が要ります。default・acceptEdits では、作業フォルダ（`~/.claude/.local/plugins/bug-bounty/work/`）への Write が Claude Code の安全確認（sensitive file）で止められ、Write の許可の規則を足しても通りませんでした。auto では、許可の規則を足さずに診断が進みました。auto には「安全機能の前提」の「権限モード」の残余のリスクが伴います（Claude Code 2.1.317。確認日 2026-11-24）。
- acceptEdits の `-p` では、次の 3 つの許可の規則が効くことを確かめています（スキルとパスの名前で絞れます）: `Skill(bug-bounty:orchestrator-audit)`・プラグインの references の読み取りの `Read(//c/<プラグインのパス>/**)`（Windows の形）・`Bash(bash "<プラグインのパス>/references/scripts/entry/bb.sh":*)`。Skill だけを許すと、references の読み取り（作業ディレクトリの外）と bb.sh の起動が権限の確認で止められます。3 つを許しても、上の作業フォルダへの Write で止まります。
- 最初の命令（session start）は、入口のスキルの起動の部品（`<プラグインのパス>/skills/orchestrator-audit/scripts/bb-start.sh`。点検は `skills/maintain-references/scripts/bb-start.sh`）が bb.sh に渡します。事前に許すときは、その綴りの `Bash(bash "<部品のパス>":*)` も要ります（この綴りの規則は実機で未確認です）。
- 対話の default での確認の出方（作業フォルダへの Write の確認を含む）は確かめているところです。作業フォルダの置き場所は、その結果で決めます（いまは変えていません）。
- 利用者が起動できない設定のスキルでも、コマンドの本文の指示でモデルが起動できることを確かめています。スキルの起動の可否を安全の境界として扱いません。

## 通信とデータの扱い

- このプラグイン自身は、利用状況や診断結果を作者や第三者へ送信しません（テレメトリなし）。外部への通信は、依存の照会（パッケージ名・版・識別子）と、承諾された検証環境・ローカルへの確認だけです。
- 診断対象のコードや結果は、利用者が使う AI サービス（Claude Code の提供元）で処理されます。組織の規程・契約で許可された範囲で使い、顧客の環境では顧客との契約と承諾書の範囲内であることを確認してください。
- 状態・台帳・報告書は、利用者の作業環境の保存先（実行のたびに表示）に保存します。証拠・断片・報告書の副本は最終更新から 90 日、承諾・実行の記録は作成から 1 年で削除を提案します（自動削除しません。契約や顧客の指示が優先）。
- 保存先は、作業ディレクトリがリポジトリならそのルートの .claude/.local/plugins/bug-bounty/、リポジトリの外なら ~/.claude/.local/plugins/bug-bounty/ です。診断対象のリポジトリそのものには置きません。保存先で .claude/.local/ が .gitignore で除外されていなければ、.gitignore は編集せず、ホーム側に置いて通知します。対象ごと・顧客ごとにフォルダを分けます。
- 保存先のリポジトリの除外の確認では、git のフォルダと共有のフォルダの両方が作業ツリーの中にあるときは索引の形を確かめません（利用者自身のリポジトリのためです。索引が sparse の形か分割の形なら、git が tree のオブジェクトや sharedindex の更新時刻を書くことがあります）。

補足:

- 作業ディレクトリの経路にシンボリックリンクや junction があるときは、リンク先のリポジトリではなくホーム側に置きます。
- 顧客の資産の状態も、作業ディレクトリのリポジトリの保存先（顧客ごとのフォルダ）に置きます。複数の顧客の診断を同じ作業領域のリポジトリで行うと、同じ保存先の下に顧客ごとのフォルダが並ぶので、顧客ごとに作業領域を分けることを勧めます。
- 見つけた秘密と個人情報の値は、台帳・報告書・実行記録・画面に出しません（既知の形式をマスクします。形式の分からない値をエージェントが文章に写した場合は残り得るので、報告書を共有する前に確かめてください）。
- 自動で伏せる個人情報は、メールアドレス・日本の電話番号・カード番号の 3 形式だけです（`references/evidence/pii-patterns.json`）。氏名・住所・個人番号（マイナンバー）・要配慮個人情報などは検出せず、伏せません。報告書の「個人情報は値を載せず種別だけ示します」は、この 3 形式で見つけた値の扱いです。
- 診断対象のコードの断片は、Claude Code 自身のセッションの記録（既定では利用者の端末の `~/.claude/projects/` の下）と、AI サービスの提供元の側の保持にも残り得ます。これらは、本プラグインの保存期間と削除の提案の対象外です。顧客から削除を求められたときは、これらも含めて確かめてください。
- 背景で動いた診断のサブエージェントの記録も、Claude Code の側（`~/.claude/projects/…/subagents/` と、一時フォルダの `tasks/`）に残ります。サブエージェントが読んだ対象の断片を含み得ます。これらも本プラグインの保存期間と削除の提案の対象外です。

### 依存システム（External Dependencies）

| システム | 用途 | 送るもの |
|---------|------|---------|
| api.osv.dev | 依存の勧告の照会 | パッケージ名・版・エコシステム |
| api.github.com | GitHub Advisory の詳細・点検の取得 | 勧告の識別子・公開リポジトリの版 |
| www.cisa.gov | KEV（悪用が確認された脆弱性）の一覧 | なし（一覧の取得） |
| api.first.org | EPSS の値 | CVE の識別子 |
| 承諾された検証環境（local・staging） | 修正後の再確認（GET・HEAD だけ） | 計画で承認した経路と、実行の nonce から作った値 |

照会は利用者が実行のたびに承認したときだけ行い、拒んだ場合は照会せずに「未照合」と報告します。

## 法的な位置付け

法的助言ではありません。不正アクセス禁止法・個人情報保護法・契約・事業者の規約への適合は利用者の責任で確認し、必要に応じて専門家に相談してください。

本プラグインが想定する診断対象は、自身・自社の資産と、書面の承諾がある受託開発先の顧客の環境に限ります。対象であっても、法令・契約・事業者の規約上許されるかは別に確認してください。承諾の記録の手順と雛形は `references/ops/consent-checklist.md` と `references/ops/consent-template.md` にあります。

診断結果・修正案・AI の出力には誤りがあり得ます。本番での確認、修正の適用、結果の利用は利用者の責任で行ってください。

IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## 最低版と実機の確認

| 項目 | 内容 |
|---|---|
| 実機で確かめた版 | Claude Code 2.1.317（Windows 11・Git Bash。確認日 2026-11-22） |
| macOS | 未検証 |
| Linux | 自己試験（selftest）の全件の成功を確かめた（WSL の Ubuntu・Python 3.14.4・bash 5.3・git 2.53。確認日 2026-11-25）。Windows で未実施になる試験（シンボリックリンク・FIFO・権限など）は Linux で、Linux で未実施になる試験（Windows だけの経路）は Windows で確かめている |
| Claude Desktop の Code の面 | Windows で観測した（Desktop 6.28899.6・同梱の Claude Code 2.1.330。確認日 2026-11-30。入口の値・対話の印・フックの場所とシェル・AskUserQuestion の回答の形・セッションの終わり方）。面の表（`references/safety/surface-profiles.json`）と許可名（`references/safety/window-allowlist.json`）の Code の面と CLI の値は、観測の記録か決定の参照つきの値にしてある。診断を最後まで通す確かめはまだ。macOS の Desktop は未検証 |
| Claude Desktop の Cowork とチャット | 0.1.0 の対象の外（開始の時か canary check で止める。止まることの実機の確かめはまだ） |
| 版の表示 | `claude --version` を読めないときは「版不明」と表示する。動的確認の可否は版ではなく、フックの自己試験（canary）の結果で決める |
| 書き込みの拒否の設定 | `blockWritesOutsideWorkingDirectories`（公式文書で 2.1.314 以降）を推奨する。追加の層であり、対象に書き込まないことの担保には数えない |

### Windows の読み取りの規則

対象を作業ディレクトリの外に置き、`Read(//c/<パス>/**)` または `Read(C:/<パス>/**)` の形で読み取りを許し、`blockWritesOutsideWorkingDirectories: true` で作業ディレクトリの外への書き込みを止めます。`//C:/` の形（ドライブ文字にコロンを付けた形）は効きません。`blockReadsOutsideWorkingDirectories` を有効にしている場合は、起動時の `--settings` で `blockReadsExemptPaths` に対象の綴りをすべて渡してください（`--add-dir` で対象を加えると、その対象への書き込みを止める設定が効かなくなります）。

### 実機で確かめたこと（Claude Code 2.1.317）

- フックの deny（終了コード 2）は、`claude -p` のメインとサブエージェント × default・acceptEdits・auto・bypassPermissions の 8 通りで Bash の呼び出しを止めた。Bash 以外の道具と、JSON の permissionDecision による deny は未確認
- ask の振る舞いは未確認（0.1.0 は ask を使わない）

## CI での利用

- 対象リポジトリを作業ディレクトリにした非対話（`-p`）は、顧客・出所不明の資産では開始しません。自身・自社の資産は、対話で確認した基準と一致するときだけ、静的・設定・依存に限って続行します。
- 基準は、対象の `.claude/`・`.mcp.json`・`.claude-plugin/`・`CLAUDE.md`・`.vscode/` の内容を正規化したハッシュです。CLAUDE.md を変えただけでも基準から外れ、対話での確認がもう一度要ります。基準の更新は対話でだけ行います。
- 使い捨ての CI では、基準のハッシュを CI の secrets か変数（コードの外）で渡し、workflow のファイルに書かないでください。基準を使わない構成として、チェックアウト先を別のディレクトリにし、作業領域で `claude -p` を起動して対象を絶対パスで指定する方法もあります。
- `-p` の診断には権限モード auto が要ります。default・acceptEdits では作業フォルダへの Write が Claude Code の安全確認で止められ、診断を始められません。auto の残余のリスク、効いた許可の規則、入口のスキルの起動を事前に許す設定は「入口のスキルの起動と事前承認」の節のとおりです。

## ファイル構成

```text
plugins/bug-bounty/
├── .claude-plugin/
│   └── plugin.json
├── README.md
├── LICENSE
├── SECURITY.md          # 脆弱性の報告の経路（非公開）と、報告に含めない情報
├── commands/            # audit.md・retest.md
├── skills/              # 入口 orchestrator-audit と各段のスキル（各スキルに evals/。入口の 2 つのスキルに起動の部品 scripts/bb-start.sh）
├── agents/              # static-reviewer・config-auditor・dependency-analyst・finding-verifier
├── hooks/
│   └── hooks.json       # 診断の窓の中と、診断したセッション（封印）で道具の呼び出しを検査する
└── references/
    ├── safety/          # 範囲・環境区分・窓・非破壊の作法・禁止事項・遮断器・面の表（surface-profiles.json）
    ├── evidence/        # 秘匿とマスク・報告書の型
    ├── severity/        # 理由コード・状態の写像・決定表・確度
    ├── knowledge/       # 観点表・基準対応・既知の侵害版・動的確認のクラス・出典一覧
    ├── fixed-text/      # 固定文の正本
    ├── verify/          # 7 問の関門・エージェントの出力の形
    ├── ops/             # 障害時の手順・推奨の設定・承諾書・点検の運用
    ├── provenance/      # 出典台帳とハッシュ一覧
    ├── licenses/        # 第三者ライセンスの本文
    └── scripts/         # 入口 bb.sh と業務ごとのスクリプト・試験（tests/）・lint（checks/）
```

## カスタマイズ

| 変えたいもの | 編集する場所 |
|---|---|
| 観点・seed・基準の対応 | `references/knowledge/` の JSON（JSON が正本。Markdown は写し） |
| 固定文 | `references/fixed-text/fixed-texts.json` |
| 送信の上限・遮断器 | `references/safety/` と `references/scripts/core/` の定数 |
| 面ごとの事実（Claude Desktop の面の入口の値・Cowork の欄）と窓の道具の名前 | `references/safety/surface-profiles.json` と `references/safety/window-allowlist.json`（観測の記録の参照つきで observed にする。assumed が残っていないことを確かめる公開の関門は、`references/scripts/tests/test_lint_surface_gate.py` がふだんの試験で実物に当てている。0.1.0 の間は Cowork の欄と仮想マシンのシェルの道具を数えない。手順の細部は `references/scripts/checks/CLAUDE.md` の利用ルール 10） |

変更は、試験（`references/scripts/tests/`）と lint（`references/scripts/checks/`）を同じコミットで通してください（自己試験で確かめられます）。実行時にプラグインのフォルダのファイルを書き換えないでください。

## 脆弱性の報告

このプラグイン自身の脆弱性は、公開の Issue ではなく、GitHub の非公開の報告（Private vulnerability reporting）で知らせてください。手順と、報告に含めない情報は [SECURITY.md](SECURITY.md) にあります。公開の Issue に、顧客の情報・診断の報告書・ログを貼らないでください。

## 出典と帰属

一部の文書は、次の上流のリポジトリの内容を基に、日本語化と防御用途への再構成（改変）を行い、本プラグイン独自の内容を追記したものです。どのファイルが何を引き継いだかは `references/provenance/provenance.md`（出典台帳）にあります。

| 上流 | 著作権表示 | URL | コミット | ライセンス |
|---|---|---|---|---|
| Claude-BugHunter | Copyright (c) 2026 Sachin Sharma | https://github.com/elementalsouls/Claude-BugHunter | 8258d29 | MIT・CC BY 4.0 |
| Agentic-Bug-Hunter（旧 claude-bug-bounty） | Copyright (c) 2026 Claude Bug Bounty Hunter Contributors | https://github.com/awarexone/Agentic-Bug-Hunter（旧 URL: https://github.com/shuvonsec/claude-bug-bounty） | 82f4512 | MIT |

- 著作権者: Sachin Sharma、Claude Bug Bounty Hunter Contributors
- ライセンスの本文は `references/licenses/` にあります（MIT は全文。CC BY 4.0 は名称と https://creativecommons.org/licenses/by/4.0/ ）
- 上流の内容は無保証（MIT・CC BY 4.0 の定めのとおり）で提供されています
- 文言や構成を引き継いだファイルの出典と改変の表示は、各ファイルの H1 の直下の 2 行（JSON は `attribution` か `notices.attribution`）にあります。考え方だけを参照したものは、出典台帳の行で示します
- IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。
- IPA の資料そのもの（PDF・Excel・画像）は同梱していません
- 基準対応（`references/knowledge/standards.json`）の CWE の ID と定義のページの URL は、MITRE が公開する CWE（https://cwe.mitre.org/）を出典とします。日本語の名称と説明は本プラグインの整理（調査資料の要約）で、CWE の定義そのものではありません。定義は CWE のページで確かめてください
- OWASP Top 10・ASVS は、ID・名称・URL と本プラグインの短い説明だけを持ち、本文・定義文は複製していません
- Claude・Claude Code・Anthropic・GitHub・OWASP・CWE・CVE などの名称は、各権利者の商標または登録商標です

## ライセンス

[MIT License](LICENSE) の下で配布されています。

本プラグインは MIT ライセンスのもと無保証で提供されます（LICENSE 参照）。

- 上流から引き継いだ部分（上の「出典と帰属」）は、MIT と CC BY 4.0 の両方の条件に従います（SPDX 式 MIT AND CC-BY-4.0。ファイルごとの行は出典台帳）。`plugin.json` の `license` の値は MIT です
- 再配布するときは、著作権表示と許諾文（MIT の全文・CC BY 4.0 の URI）を同梱してください。引き継いだ部分には、出典と改変の旨の表示も残してください。ファイルを個別に転用するときも同じです
