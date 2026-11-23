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
| `hooks/hooks.json` | フック | 診断の窓の中だけ道具の呼び出しを検査する（窓の外では bash の組み込みだけで即終了） |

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

### 前提

| 要件 | 必須 | 用途 |
|------|------|------|
| Claude Code | 必須 | 最低版の扱いは「最低版と実機の確認」の節 |
| bash | 必須 | 入口のスクリプト（`bb.sh`）とフック。Windows は Git Bash |
| Python 3.9 以上（標準ライブラリのみ） | 必須 | 診断のスクリプト。実行のたびにプラグインが作業フォルダに venv を作り、終わると消す（パッケージは入れない） |
| git | 必須 | 対象リポジトリの読み取り（読み取りの決まった呼び出しだけ） |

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

retest も audit と同じく `target=` で対象を指定します。指摘 ID・`ids=`・`report=` と併せて使え、その対象の指摘から選びます（指摘を指定しなければ、最新の報告の未解消の指摘から選びます）。別の対象の指摘 ID・報告 ID を併せると、どちらも捨てずに引数の誤りとして止まります。`target=` を省くと、指摘 ID か報告 ID の対象、どちらも無ければ作業ディレクトリの Git のルートが対象になり、そこに範囲が登録されていなければ、`target=` で対象を指定する手順を表示します。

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
- フックには 10 秒の打ち切り（`hooks.json` の timeout）があります。打ち切られた呼び出しは続行されますが、同じく witness が残らないので、ローカル以外への送信は 0 件です。
- フックの環境に `BASH_ENV`・`ENV`・`BASH_FUNC_` で始まる変数・`SHELLOPTS`・`BASHOPTS`・`PS4` があると、診断の窓を開きません。静的・設定・依存の診断は続け、動的確認は行いません（HOOK_NOT_CONFIRMED）。

### 入口のスキルの起動と事前承認

- 入口のスキル（`orchestrator-audit`・`maintain-references`）は、診断中に使わない道具（Edit・WebFetch など）を `disallowed-tools` で外しています。実機の確認（Claude Code 2.1.317）では、この起動が権限の確認になり、`-p` の acceptEdits では起動が止められ、auto・bypassPermissions では許されました。外した道具の効く範囲は、起動したターンと、そのターンのサブエージェントだけです。
- CI（`-p`）と点検のルーチンでは、入口のスキルの起動を事前に許す設定が要ります。`--allowedTools Skill` と、名前で絞った `Skill(bug-bounty:orchestrator-audit)` で起動できることを確かめています。送信路（probe）の起動は事前に許さないでください。事前の許可（allowed-tools を含む）は安全の担保には数えません。
- `-p` の診断（`/bug-bounty:audit`・`/bug-bounty:retest`）には、権限モード auto（`--permission-mode auto`）が要ります。default・acceptEdits では、作業フォルダ（`~/.claude/.local/plugins/bug-bounty/work/`）への Write が Claude Code の安全確認（sensitive file）で止められ、Write の許可の規則を足しても通りませんでした。auto では、許可の規則を足さずに診断が進みました。auto には「安全機能の前提」の「権限モード」の残余のリスクが伴います（Claude Code 2.1.317。確認日 2026-11-24）。
- acceptEdits の `-p` では、次の 3 つの許可の規則が効くことを確かめています（スキルとパスの名前で絞れます）: `Skill(bug-bounty:orchestrator-audit)`・プラグインの references の読み取りの `Read(//c/<プラグインのパス>/**)`（Windows の形）・`Bash(bash "<プラグインのパス>/references/scripts/entry/bb.sh":*)`。Skill だけを許すと、references の読み取り（作業ディレクトリの外）と bb.sh の起動が権限の確認で止められます。3 つを許しても、上の作業フォルダへの Write で止まります。
- 対話の default での確認の出方（作業フォルダへの Write の確認を含む）は確かめているところです。作業フォルダの置き場所は、その結果で決めます（いまは変えていません）。
- 利用者が起動できない設定のスキルでも、コマンドの本文の指示でモデルが起動できることを確かめています。スキルの起動の可否を安全の境界として扱いません。

## 通信とデータの扱い

- このプラグイン自身は、利用状況や診断結果を作者や第三者へ送信しません（テレメトリなし）。外部への通信は、依存の照会（パッケージ名・版・識別子）と、承諾された検証環境・ローカルへの確認だけです。
- 診断対象のコードや結果は、利用者が使う AI サービス（Claude Code の提供元）で処理されます。組織の規程・契約で許可された範囲で使い、顧客の環境では顧客との契約と承諾書の範囲内であることを確認してください。
- 状態・台帳・報告書は、利用者の作業環境の保存先（実行のたびに表示）に保存します。証拠・断片・報告書の副本は最終更新から 90 日、承諾・実行の記録は作成から 1 年で削除を提案します（自動削除しません。契約や顧客の指示が優先）。
- 保存先は、作業ディレクトリがリポジトリならそのルートの .claude/.local/plugins/bug-bounty/、リポジトリの外なら ~/.claude/.local/plugins/bug-bounty/ です。診断対象のリポジトリそのものには置きません。保存先で .claude/.local/ が .gitignore で除外されていなければ、.gitignore は編集せず、ホーム側に置いて通知します。対象ごと・顧客ごとにフォルダを分けます。

補足:

- 作業ディレクトリの経路にシンボリックリンクや junction があるときは、リンク先のリポジトリではなくホーム側に置きます。
- 顧客の資産の状態も、作業ディレクトリのリポジトリの保存先（顧客ごとのフォルダ）に置きます。複数の顧客の診断を同じ作業領域のリポジトリで行うと、同じ保存先の下に顧客ごとのフォルダが並ぶので、顧客ごとに作業領域を分けることを勧めます。
- 見つけた秘密と個人情報の値は、台帳・報告書・実行記録・画面に出しません（既知の形式をマスクします。形式の分からない値をエージェントが文章に写した場合は残り得るので、報告書を共有する前に確かめてください）。
- 自動で伏せる個人情報は、メールアドレス・日本の電話番号・カード番号の 3 形式だけです（`references/evidence/pii-patterns.json`）。氏名・住所・個人番号（マイナンバー）・要配慮個人情報などは検出せず、伏せません。報告書の「個人情報は値を載せず種別だけ示します」は、この 3 形式で見つけた値の扱いです。
- 診断対象のコードの断片は、Claude Code 自身のセッションの記録（既定では利用者の端末の `~/.claude/projects/` の下）と、AI サービスの提供元の側の保持にも残り得ます。これらは、本プラグインの保存期間と削除の提案の対象外です。顧客から削除を求められたときは、これらも含めて確かめてください。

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
| Linux | 自己試験（selftest）の全件の成功を確かめた（WSL の Ubuntu・Python 3.14.4・bash 5.3。確認日 2026-11-24）。Windows で未実施になる試験（シンボリックリンク・FIFO・権限など）は Linux で、Linux で未実施になる試験（Windows だけの経路）は Windows で確かめている |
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
├── skills/              # 入口 orchestrator-audit と各段のスキル（各スキルに evals/）
├── agents/              # static-reviewer・config-auditor・dependency-analyst・finding-verifier
├── hooks/
│   └── hooks.json       # 診断の窓の中だけ道具の呼び出しを検査する
└── references/
    ├── safety/          # 範囲・環境区分・窓・非破壊の作法・禁止事項・遮断器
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
