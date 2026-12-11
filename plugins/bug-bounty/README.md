# bug-bounty

自社が管理するサービス、または書面の承諾がある受託開発先の顧客の環境について、コード・依存関係・設定を診断し、根拠付きの指摘・修正案・修正後の再確認結果を報告書にまとめる防御用のプラグインです。本番と顧客の環境への動的確認（通信して確かめること）は行いません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code がスキル動作中に参照することはありません。技術的な限界と観測の記録は [references/ops/limits.md](references/ops/limits.md)、障害時の手順は [references/ops/incident.md](references/ops/incident.md) にあります。

## 使う前に知っておくこと

- 名称にかかわらず、報奨金制度（バグバウンティ）とは無関係です。自社の資産、または書面の承諾がある受託開発先の顧客の環境を対象にした防御目的の診断専用で、それ以外の第三者の資産への利用は想定していません。
- 診断結果は安全の証明ではありません。未検出は問題が無いことを意味せず、検出が誤りの場合もあります。
- 実行時の承認や入力は記録であり、診断の権限を与えるものではありません。管理者の承諾は利用者が別に得てください。
- 範囲外の宛先への送信は、プラグインの送信路が拒否します。それ以外の検査（対象への書き込みなど）は Claude Code のフックに依存し、設定・版・権限モードによっては働きません。
- 診断は、作業領域（対象とは別のフォルダ）で始めた権限モード auto の新しいセッションで行います。理由と残余のリスクは「使い方」の「権限モード」にあります。診断したセッションは診断の後に封印されるので、ほかの作業は新しいセッションで行います。

## 最短の手順

1. 導入する（「導入手順」の A。Claude Code の中で `/plugin marketplace add dmajima/claude-plugins` と `/plugin install bug-bounty@dmajima-claude-plugins` を実行します）
2. 作業領域のフォルダで、権限モード auto の新しいセッションを始める。CLI は `claude --permission-mode auto` で起動します。Claude Desktop は Code の面の新しい会話で、権限のモードを auto にします
3. `/bug-bounty:audit target="<対象の絶対パス>"` で診断を始める
4. 質問に答える（対象の区分と実行の承認。承認では、依存の照会〔外部への通信〕をせずに実行することも選べます。受託開発先の顧客の資産では、承諾の記録の入力と確認もあります）
5. 終わりの表示に出る報告書（要約の summary.md と詳細の detail.md）を読む。直した後は、新しいセッションで `/bug-bounty:retest target="<対象の絶対パス>"` を実行します

### 初回の表示の見本

文言は抜粋で、対象と版によって変わります。

```text
自社、または書面の承諾がある受託開発先の顧客の環境の診断専用です。…        ← 初回だけ
bug-bounty: フックの自己確認です。想定どおり止めました                      ← 正常（下の説明）
（質問）対象の区分
この画面の承認は記録であり、権限の証明ではありません。管理者の承諾は別に得てください。
検査の状態: フック有効・権限モード auto・Claude Code 2.1.345。
この権限モードでは、承認の質問を経ない送信を Claude Code の権限の確認で止められません（残余のリスク）。
（質問）実行の承認
（進捗）エージェントの起動 3 / 40 回 …
（終わり）報告書の場所（<保存先>/<対象のフォルダ>/reports/<実行 ID>/ の summary.md と detail.md）
```

- 「想定どおり止めました」は、フックが道具の呼び出しを止められることの自己確認（canary）です。エラーのように見えますが正常で、診断はそのまま進みます
- 承認の画面の「検査の状態」の次の行は、権限モードが auto のときに毎回出ます

### 所要時間の目安

- 確かめた例: 51 ファイルの小さな検体を Claude Desktop の Code の面で診断して約 1 時間でした（サブエージェントは 3 回で、1 回あたり 20 分ほど。2026-12-09）
- 時間の多くはサブエージェントの作業です。対象が大きいほど、サブエージェントに渡す作業の単位（packet）が増え、時間も増えます。進捗の「3 / 40 回」の 40 は起動の回数の上限で、総数ではありません
- 対話のセッションのサブエージェントは背景で動きます。完了の知らせが来るまで、ほかの作業を頼まずに待ってください（割り込むと手順が乱れ、診断が止まることがあります）

## 困ったとき

| 表示・症状 | 意味 | すること |
|---|---|---|
| 「フックの自己確認です。想定どおり止めました」 | 正常な自己確認 | そのまま待つ |
| SURFACE_UNSUPPORTED で止まる | 使えない面（Cowork・チャット・クラウドのセッションと、確かめていない面） | CLI か Claude Desktop の Code の面の新しいセッションで始める |
| 作業フォルダへの書き込みで止まる・確認が出る | 権限モードが auto でない | 新しいセッションを権限モード auto で始める |
| 「診断の後のセッションのため止めました（封印）」 | 診断したセッションの封印 | 新しいセッションで作業する（CLI は起動し直し、Claude Desktop は新しい会話） |
| ANSWER_NOT_BOUND で止まる | 質問への回答を、回答の記録と結び付けられなかった（操作の誤りではありません） | この実行を終え、新しいセッション（CLI は起動し直し、Claude Desktop は新しい会話）で最初からやり直す（続けて起きるときは [incident.md](references/ops/incident.md) の 1 章） |
| HOOK_NOT_CONFIRMED と出る | フックが働くことを確かめられなかった | 静的・設定・依存の診断は続きます。検証環境への動的確認は行いません（ローカルへの確認は「フック未確認（local）」と記録して行います。[incident.md](references/ops/incident.md) の 1 章） |
| LIMIT_EXCEEDED で止まる | 診断全体の量の上限（在庫のファイル 2 万件・走査で読む 256 MiB・エージェントの起動 40 回・再試行 10 回のどれか）を超えた | この実行の報告書は作られません。範囲（`areas=` や対象のフォルダ）を絞って、新しいセッションで再実行する |
| 「bug-bounty が 2 つ有効です」と出る | 同じプラグインの写しが 2 つ有効 | どちらか片方だけを有効にする |
| bb.sh を起動できない旨の固定文が出る | bash が見つからない | Windows は Git for Windows（Git Bash）を入れる |
| 終了コード 12（検査不能） | 実行の記録の食い違いか、対象の変化 | [incident.md](references/ops/incident.md) の 7 章 |
| 診断していないセッションでも道具の呼び出しが止まる | 制御面に記録が残っている | [incident.md](references/ops/incident.md) の 4 章の 6 |
| ほかの表示・症状 | — | [incident.md](references/ops/incident.md) の 1 章の表。直らなければ「不具合と脆弱性の報告」 |

## 提供機能

| 機能 | 種別 | 説明 |
|-----|------|------|
| `/bug-bounty:audit` | コマンド | 診断一式（範囲と承諾の確認 → 静的レビュー → 依存と公開の脆弱性情報の照合 → 設定監査 → 指摘の検証 → 報告書 2 ファイル） |
| `/bug-bounty:retest` | コマンド | 修正後の再確認（版の確認・静的の再検査と、自分または自社の検証環境〔local・staging〕への GET・HEAD だけの確かめ） |
| `/bug-bounty:check-refs` | コマンド | 参照資料の鮮度の点検（メンテナ向け） |
| `orchestrator-audit` ほか 7 つ | スキル | 入口の orchestrator-audit と各段（audit-scope・audit-static・audit-config・audit-deps・audit-report・audit-retest・maintain-references）。コマンドから起動します |
| `static-reviewer` ほか 3 つ | エージェント | 静的レビュー・設定監査・照会の結果の解釈・指摘の検証（config-auditor・dependency-analyst・finding-verifier） |
| `hooks/hooks.json` | フック | 診断の窓の中と封印のモードで道具の呼び出しを検査します（それ以外は何もせずに終えます） |

範囲・承諾・宛先・重大度・状態・理由コードの判定は、モデルではなくスクリプト（`references/scripts/`。Python の標準ライブラリだけ）が行います。

## 導入手順

### 動作要件

| 要件 | 内容 |
|------|------|
| Claude Code | CLI か、Claude Desktop の Code の面（Local のセッション）。確かめた版は「最低版と実機の確認」の表のとおり |
| 権限モード | auto（「使い方」の「権限モード」） |
| bash | bb.sh とフックが使います。Windows は Git for Windows の Git Bash（ホーム側の基点は USERPROFILE の下で、USERPROFILE が無いと開始の時に止まります） |
| Python 3.9 以上 | 標準ライブラリと venv の部品だけ（Debian 系は python3-venv）。bash から python3 か python の名前で起動できること（Windows の Git Bash と Cygwin では、最後に py -3 も探します）。実行のたびに作業フォルダに venv を作り、終わると消します（パッケージは入れません）。試験で確かめたのは Python 3.14 で、3.9〜3.13 は確かめていません |
| git 2.38 以上 | 対象の読み取り（決まった読み取りの呼び出しだけ）。古いか版を読めないときは git を呼ばず、診断は進みません |
| sha256sum か shasum | 記録した python の確かめ。どちらも無いと開始の時に止まります |

### 使える面

| 面 | 扱い |
|----|------|
| Claude Code の CLI | 使えます |
| Claude Desktop の Code の面（Local のセッション） | 使えます（CLI と同じ手順・同じ保存先） |
| Cowork・チャット・クラウドのセッション・IDE の拡張・Code の面の SSH と WSL のセッション・シェルの道具の無い面 | 使えません（診断を始めずに止まるか、プラグインを読み込めません。詳細は [env-guide.md](references/ops/env-guide.md) の 2.6） |

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install bug-bounty@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

```bash
git clone https://github.com/dmajima/claude-plugins <local-path>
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

`autoUpdate: false` の場合は `/plugin update` で最新化します。顧客の環境を診断するときは自動更新を有効にせず、B のローカル複製で審査したコミットを checkout して版を固定してください（更新で通信や保存の挙動が変わると、承諾書の前提が変わることがあります）。

### D. 依存関係のインストール

依存関係なし（`plugin.json` の `dependencies` は空）。

### E. Claude Desktop で入れる

- Customize > Plugins でマーケットプレイス（GitHub の `dmajima/claude-plugins`）を追加するか、プラグインのフォルダ・.zip をアップロードします。Code の面のプロンプト欄の「+」の Add plugins からも入れられます
- アップロードしたプラグインは `~/.claude/plugins/synced/` の下に同期され、CLI のセッションでも有効になりました（Claude Code 2.1.341。確認日 2026-12-11）。CLI でも入れていて「bug-bounty が 2 つ有効です」と出たら、どちらか片方だけを有効にしてください
- Windows の Code の面では Git for Windows（Git Bash）が要ります。無いと bb.sh を起動できない旨の固定文を出して止まります
- Code の面でも、作業領域を開いた新しい会話で同じコマンドを使います。対話の印（CLAUDE_CODE_SESSION_ATTENDED）が無いときは、対話か非対話かを最初の質問への回答で決めます（[limits.md](references/ops/limits.md) の 5 章）

### 動作確認（自己試験）

プラグインのルートで次を実行すると、単体・結合の試験と lint とフックの試験を、順序を変えた 2 回で並列に回します（Windows の Git Bash で約 8 分、Linux で約 2 分）。

```bash
bash references/scripts/entry/bb.sh selftest
```

結果は 1 行の JSON（件数・所要時間・未実施の試験の ID と理由・python と Claude Code の版）で、終了コード 0 が全件成功です。失敗したときは、試験の出力（`tmp/test_hooks.out`・`tmp/run_all.err`）を作業フォルダ（`~/.claude/.local/plugins/bug-bounty/work/<実行 ID>/`）に残し、場所を表示します。確かめた後に消してください。Windows では、シンボリックリンク・FIFO・POSIX の権限を作れない試験が「未実施（環境）」になります。

## 使い方

### スラッシュコマンド

```text
/bug-bounty:audit target="<対象の絶対パス>" [areas=static,deps,config | scope-only | report-only] [--non-interactive]
/bug-bounty:retest target="<対象の絶対パス>" [<指摘 ID> | ids=<ID,...> | report=<報告 ID>] [--non-interactive]
```

| 引数 | 意味 |
|---|---|
| `target=` | 対象のフォルダの絶対パス。省略すると作業ディレクトリの Git のルートが対象になります（推奨は指定） |
| `areas=` | audit の診断の種類を絞ります（static・deps・config。省略は全部） |
| `scope-only` | 範囲と承諾の登録と見直しだけを行います |
| `report-only` | 指摘台帳から報告書を作り直します（読み取りだけ） |
| 指摘 ID・`ids=`・`report=` | retest の対象。省略すると、最新の報告の未解消の指摘から選びます |
| `--non-interactive` | 質問を出しません。audit は承認の記録つきの範囲があるときだけ静的・設定・依存を行い、retest は静的の再検査だけを行います |

- 推奨の起動は、作業領域（対象とは別のフォルダ）を作業ディレクトリにして、対象を絶対パスで指定する形です
- 初回は対象の区分（自分または自社の資産・受託開発先の顧客の資産）と範囲を確かめます。受託開発先の顧客の資産では、承諾の記録を入力します（[consent-checklist.md](references/ops/consent-checklist.md)）
- retest で別の対象の指摘 ID・報告 ID を併せると、引数の誤りとして止まります。未知の引数も黙って捨てずに止まり、有効な引数の一覧を示します

### 権限モード

- 診断は権限モード auto で実行します。default と acceptEdits では、作業フォルダ（`~/.claude/.local/plugins/bug-bounty/work/`）への書き込みが Claude Code の保護（.claude の下への書き込みの確認）の対象になり、許可の規則を足しても止まりました（Claude Code 2.1.345 の `claude -p`。確認日 2026-12-11）。対話のセッションの default と acceptEdits でどう確認が出るかは確かめていません
- auto の残りの危険（1）: モデルが承認の質問を経ずに送信路を起動しても、Claude Code の確認で人が止める経路がありません。補うのは、送信路の拒否（承諾・範囲・計画ダイジェスト・承認の記録がそろわない送信を拒む）と、承認と実施の事後の照合です
- auto の残りの危険（2）: Claude Code は道具の呼び出しの多くを人に確かめずに通します。診断の窓の中と封印のモードはフックが道具を絞りますが、フックが働かないとき（設定・版で無効になるとき）は絞りません。診断は診断専用の環境で行い、同じセッションでほかの作業をしないでください
- bypassPermissions は使わないでください

### 自然言語

| 発話例 | 起動 |
|-------|-----|
| 「bug-bounty で診断して」「bug-bounty で依存の CVE を確かめて」 | `orchestrator-audit`（audit） |
| 「bug-bounty で再確認して」 | `orchestrator-audit`（retest） |

発話にも対象の絶対パスを添えてください。確実に起動するのはスラッシュコマンドです（コマンドはモデルからは起動しません）。

### 診断の後（封印）

- 診断の窓を開いたセッションは、診断の後も封印されます。封印のモードで通る道具は「用語と道具の扱い」の表のとおりです
- 診断の後の作業は新しいセッションで行います（CLI は起動し直し、Claude Desktop は新しい会話）。診断したセッションを再開（resume）しても封印のままです
- 診断の途中と直後に /clear と --fork-session を使わないでください。/clear の後の新しいセッションにも封印が掛かることがあり、--fork-session で作ったセッションには封印が掛かりません（[limits.md](references/ops/limits.md) の 3 章）
- 封印はセッションが終わると外れます。ターミナルのウィンドウを閉じたときや Claude Desktop のアプリを終えたときに残った封印の外し方は [incident.md](references/ops/incident.md) の 4 章の 5 にあります

### 参照資料の点検（メンテナ向け）

- 参照資料（`references/knowledge/` の知識資産と出典一覧）の鮮度は、メンテナがリリースの前など必要なときに `/bug-bounty:check-refs` で点検します（引数なし。定期の実行には登録しません）。報告（40 行以内）だけを返し、プラグインの資料とリポジトリには書き込みません。手順は [check-refs.md](references/ops/check-refs.md) にあります
- 自然文の依頼では点検を始めません。コマンドを使ってください

## 用語と道具の扱い

| 用語 | 意味 |
|---|---|
| 窓 | 診断の手順の間だけ開く区切り。窓の中では、モデルの道具の呼び出しをフックが許可の一覧で絞ります |
| 封印 | 診断の窓を開いたセッションに、窓を閉じた後も掛かる制限。対象の文言の影響を受けたかもしれない会話で、ほかの作業を続けないためのものです |
| packet | サブエージェントに渡す 1 回分の作業（対象のファイルの範囲と観点） |
| canary | フックが働くかの自己確認。わざと止められる呼び出しを 1 回出し、止められれば正常です |
| 承認 | この画面での実施の了承（記録）。権限の証明ではありません |
| 承諾 | 資産の管理者（顧客）による診断の許可。書面で別に得ます |

| 場面 | 通る道具 | 止まる道具 |
|---|---|---|
| 窓の中 | Read・Grep・Glob・ToolSearch・TaskStop・SubagentHandback（読み取りは、メインのモデルは範囲を縛りません。サブエージェントは対象と作業フォルダの下だけ）・AskUserQuestion（決まった欄だけ）・Bash と PowerShell（bb.sh が次に示した命令の形だけ）・Write（作業フォルダの inbox と workspace だけ）・Agent（このプラグインの 4 つのエージェントだけ）・Skill（このプラグインのスキルだけ）・Claude Desktop の進捗の道具（Desktop のときだけ） | 左に無いすべての道具（Edit・MultiEdit・NotebookEdit・WebFetch・WebSearch・ほかの MCP の道具を含みます） |
| 封印のモード | メインのモデルの Read・Grep・Glob・ToolSearch・TaskStop・AskUserQuestion（決まった欄だけ）・その実行の session end の命令・Claude Desktop の進捗の道具（Desktop のときだけ） | 左に無いすべての道具。サブエージェントの呼び出しは道具によらず止めます。入力が 4 KB を超える呼び出しも止めます |
| 窓も封印も無いとき | すべて（フックは何もしません） | なし（/clear の直後の持ち越しの間を除きます） |

通る道具でも、パスの欄の綴りによっては止めます（例: ネットワークの場所を指す綴り。[limits.md](references/ops/limits.md) の 6 章）。

## 安全機能の前提

送信路（probe）は、承諾と範囲の記録・計画ダイジェスト・承認・フックの witness がそろったときだけ、自分または自社の検証環境へ GET・HEAD を送ります。それ以外の層は補強であり、次の前提と限界があります。

- 送信とフック: 送信路を通らない送信と対象への書き込みの検査は Claude Code のフックに依存し、利用者や対象リポジトリの設定・版・権限モードによって無効になることがあります。フックが止まった状態で、悪意のある指示に従ったモデルが記録を偽造する経路は、プラグインでは塞げません。
- 承認: 実施の承認は Claude Code の確認の仕組みで表示されます。利用者が導入した拡張や設定で、確認が出ない・自動で承認されることがあり、検出できません。画面の承認は AI が表示するため、AI の誤動作や対象内の文言による省略・偽装を、技術的には防げません。補うのは、送信路の拒否と、承認と実施の事後の照合です。
- 権限モード: 診断は権限モード auto で実行してください。default と acceptEdits では、作業フォルダ（~/.claude/.local/plugins/bug-bounty/work/）への書き込みが Claude Code の保護の対象になり、許可の規則を足しても止まります（claude -p で確かめました）。auto では、モデルが承認の質問を経ずに送信路を起動した場合に、Claude Code の権限の確認で人が止める経路がありません（残余のリスク）。送信路は、承諾・範囲・計画ダイジェスト・承認の記録がそろわない送信を拒否します。承認画面には権限モードを毎回表示します。bypassPermissions は使わないでください。
- 中断: Esc などの中断では、実行中の送信が直ちに止まるとは限りません。送信は件数・速度・時間の上限で自動停止します。
- 対象リポジトリ: 推奨の起動は、作業領域を作業ディレクトリにして、対象を絶対パスで指定する形です。対象リポジトリを作業ディレクトリにする場合は、開始前に対象の設定（.claude/・.mcp.json・.claude-plugin/ など）を検査して示します。受託開発先の顧客の資産は、非対話では開始せず、対話でも対象の設定が見つかれば開始しません。自分または自社の資産の非対話は、対象の設定が対話で確認した基準と一致するときだけ続行します。対象の設定が PATH などの危険な環境変数を上書きしている場合は、対話・非対話とも開始しません。対象リポジトリの設定（フック・MCP など）は Claude Code の仕組みで診断側で動くことがあり、プラグインでは止められません。
- 誤用の抑止と本版の範囲: 第三者の資産への誤用を抑止する仕組み（範囲の確認・承諾の記録・所有確認）を持ちますが、実行できないことは保証しません。本版は本番と顧客の環境の動的確認に未対応です。
- 動作要件: 動的確認の前に、フックの自己試験で拒否が効くことを確かめます。確かめられない場合は、版にかかわらずローカル以外の動的確認を実行しません。実機で動作を確かめた Claude Code の版と確認日は「最低版と実機の確認」の節の表のとおりです。作業ディレクトリ外への書き込みの拒否設定（公式文書で 2.1.314 以降）を推奨します。

### 限界の要約

詳しい説明と観測の記録は [references/ops/limits.md](references/ops/limits.md) にあります。

- フックが働かない・確かめられないときも、静的・設定・依存の診断は続けます。そのとき検証環境への動的確認は行わず、ローカル以外への送信は 0 件です（ローカルへの確認は「フック未確認（local）」と記録して行います）。macOS ではフックの動きを確かめていません
- 窓の中のメインのモデルの読み取り（Read・Grep・Glob）は、範囲を縛りません。ほかの顧客のフォルダや `~/.ssh` も読めて、読んだ内容が指摘の文の欄から報告書に載ることがあります。診断は診断専用の環境（端末・別の利用者）で行ってください
- 範囲の登録の前にモデルが対象の文言に触れていないことは確かめません。同じ会話で先に対象を読ませず、新しいセッションで始めてください
- 利用者が「!」（シェルのモード）で打つ命令は、フックを通りません。実行中のシェルの命令を背景に回す操作（Ctrl+B など）をすると、窓を閉じた後と封印の後も動き続け得るので、診断の途中でしないでください
- 入力を書き換えるほかのフック（updatedInput）と併用しないでください。照合した命令や回答と、実行される命令や記録される回答の一致を保証できません
- 制御面（`~/.claude/.local/plugins/bug-bounty/` の下の記録）は、同じ利用者のほかのプロセスからは守れません
- 対象の中のリンクと .git の値がネットワークの場所を指すと、診断を止めます（TARGET_LINK_NETWORK）。include・alternates・部分 clone・reftable・sparse index・split index を使うリポジトリは git を呼ばずに止めるので、clone し直した写しで診断してください
- Windows では、リンクから遠隔の場所への評価（SymlinkEvaluation の L2R）の無効化と、送信 NTLM の制限を勧めます（[env-guide.md](references/ops/env-guide.md) の 2.2）
- Claude Code の版の更新で道具の欄や回答の形が変わると、止める側に倒れて診断が進まなくなることがあります（「最低版と実機の確認」）

## 通信とデータの扱い

- このプラグイン自身は、利用状況や診断結果を作者や第三者へ送信しません（テレメトリなし）。外部への通信は、依存の照会（パッケージ名・版・識別子）と、承諾された検証環境・ローカルへの確認と、メンテナが実行する参照資料の点検（公開の情報の取得）だけです。
- 診断対象のコードや結果は、利用者が使う AI サービス（Claude Code の提供元）で処理されます。組織の規程・契約で許可された範囲で使い、顧客の環境では顧客との契約と承諾書の範囲内であることを確認してください。
- 状態・台帳・報告書は、利用者の作業環境の保存先（実行のたびに表示）に保存します。証拠・断片・報告書の副本は最終更新から 90 日、承諾・実行の記録は作成から 1 年で削除を提案します（自動削除しません。契約や顧客の指示が優先）。
- 保存先は、作業ディレクトリがリポジトリならそのルートの .claude/.local/plugins/bug-bounty/、リポジトリの外なら ~/.claude/.local/plugins/bug-bounty/ です。診断対象のリポジトリそのものには置きません。保存先で .claude/.local/ が .gitignore で除外されていなければ、.gitignore は編集せず、ホーム側に置いて通知します。対象ごと・顧客ごとにフォルダを分けます。
- 状態・台帳・報告書・承諾の記録は、暗号化せずに保存します。端末のディスクの暗号化を勧めます
- 受託開発先の顧客の資産の状態も、作業ディレクトリのリポジトリの保存先（顧客ごとのフォルダ）に置きます。顧客ごとに作業領域を分けてください。作業ディレクトリの経路にリンクがあるときは、ホーム側に置きます
- 見つけた秘密と個人情報の値は、台帳・報告書・実行記録・画面に出しません（既知の形式をマスクします。形式の分からない値をエージェントが文章に写した場合は残り得るので、報告書を共有する前に確かめてください）
- 自動で伏せる個人情報は、メールアドレス・日本の電話番号・カード番号の 3 形式だけです（`references/evidence/pii-patterns.json`）。氏名・住所・個人番号（マイナンバー）・要配慮個人情報は検出せず、伏せません
- 診断対象のコードの断片は、Claude Code の会話の記録（既定では `~/.claude/projects/` の下。背景のサブエージェントの記録を含みます）と、AI サービスの提供元の側にも残り得ます。これらは本プラグインの保存期間と削除の提案の対象外です。顧客から削除を求められたときは、これらも含めて確かめてください
- /clear の後の封印の持ち越しの記録（`~/.claude/.local/plugins/bug-bounty/clear-handoff/`）には、作業フォルダの綴りと会話の記録のフォルダの名前（顧客の名前を含み得ます）・時刻・session_id が短い間だけ残ります。2 分より古いものはフックが消します。壊れた記録を移した `clear-handoff/broken/` は手で消してください（[incident.md](references/ops/incident.md) の 4 章の 5）
- 保存したデータ（台帳・指紋・承諾・実行の記録）は形の版を持ちます。読めない版や形のデータは使わずに止め、書き換えや変換はしません

### 依存システム（External Dependencies）

外への通信を許可リストで絞るときは、この表の宛先を使ってください。

| 場面 | 宛先 | 送るもの | 送る時 |
|---|---|---|---|
| 診断（依存の照会） | api.osv.dev・www.cisa.gov・api.first.org（https の 443 番だけ） | パッケージ名・版・エコシステム・CVE の識別子（www.cisa.gov は一覧の取得だけ） | 実行のたびに利用者が承認したときだけ。拒むと照会せずに「未照合」と報告します |
| 診断（修正後の再確認） | 承諾された自分または自社の検証環境（local・staging） | 計画で承認した経路と、実行の nonce から作った値（GET・HEAD だけ） | retest で承認したときだけ |
| 参照資料の点検（メンテナ） | 出典一覧で自動の点検を許した出典の取得先と、そのホストの robots.txt（https の 443 番だけ。今は上流〔派生元 2 つ〕のコミットとリリースを取る api.github.com だけ） | 出典一覧の取得先の URL（GET だけ） | `/bug-bounty:check-refs` を実行したときだけ |

宛先の正本は、診断の照会が `references/scripts/core/netpolicy.py`（INTEL_HOSTS）、参照資料の点検が `references/knowledge/sources.json`（自動の点検を許した出典の取得先）です。

## 法的な位置付け

法的助言ではありません。不正アクセス禁止法・個人情報保護法・契約・事業者の規約への適合は利用者の責任で確認し、必要に応じて専門家に相談してください。

本プラグインが想定する診断対象は、自分または自社の資産と、書面の承諾がある受託開発先の顧客の資産に限ります。対象であっても、法令・契約・事業者の規約上許されるかは別に確認してください。承諾の記録の手順と雛形は [consent-checklist.md](references/ops/consent-checklist.md) と [consent-template.md](references/ops/consent-template.md) にあります。

診断結果・修正案・AI の出力には誤りがあり得ます。本番での確認、修正の適用、結果の利用は利用者の責任で行ってください。

IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## ほかのプラグインとの違い

| したいこと | 向いているもの |
|---|---|
| 変更の差分やプルリクエストのレビュー（セキュリティと依存の観点を含む） | deep-code-review（code-review-security・dependency-safety）・Claude Code の /security-review |
| 動いているアプリへの動的な試験（セキュリティの試験を含む） | deep-test（test-run-security） |
| 自分または自社の資産か、書面の承諾がある受託開発先の顧客の資産の全体を、範囲と承諾を記録して静的・依存・設定で診断し、報告書と修正後の再確認まで行う | このプラグイン |

Anthropic の公式のセキュリティ系のプラグイン（claude-security・security-guidance）の用途は、それぞれの説明を確かめてください。

## 最低版と実機の確認

このプラグインは、下の表の版で動くことを確かめています。動作の保証はなく、対応はベストエフォートです。表より新しい版の Claude Code では、道具の欄や回答の形が変わって止める側に倒れ、診断が進まないことがあります。その場合は「不具合と脆弱性の報告」の Issue で知らせてください。

| 面・OS | 確かめたこと | Claude Code | 確認日 |
|---|---|---|---|
| Windows 11 の CLI（Git Bash） | フックが道具の呼び出しを止めること（メインとサブエージェント × 4 つの権限モード） | 2.1.317 | 2026-11-22 |
| Windows 11 の Claude Desktop の Code の面 | audit を報告書まで通した（権限モード auto） | 2.1.335（Desktop に同梱） | 2026-12-09 |
| Windows 11 の CLI の `-p` と Claude Desktop の Code の面 | /clear の後の封印の持ち越し・作業フォルダへの書き込みと権限モード | 2.1.345 | 2026-12-11 |
| Linux（WSL の Ubuntu・Python 3.14.4・bash 5.3・git 2.53） | 自己試験（selftest）の全件の成功 | — | 2026-11-25 |
| macOS | 未検証（Desktop を含みます） | — | — |
| Claude Desktop の Cowork とチャット | 開始の時に止まること（SURFACE_UNSUPPORTED） | 不明（クラウドで動く） | 2026-12-08 |

- 版の表示: `claude --version` を読めないときは「版不明」と表示します。動的確認の可否は版ではなく、フックの自己確認（canary）の結果で決めます
- 書き込みの拒否の設定 `blockWritesOutsideWorkingDirectories`（公式文書で 2.1.314 以降）を勧めます。追加の層であり、対象に書き込まないことの担保には数えません
- 報告書の冒頭に出る「確認の目安を過ぎた資料」は、参照資料（観点・侵害版の一覧・出典一覧）の確認日から、資料ごとの確認の間隔を過ぎたことを示します。診断は止まりませんが、その確認日より後の変化（新しい侵害版など）を含まないことがあります。プラグインを更新すると新しくなります
- メンテナがリリースの前に確かめる項目は [release-checks.md](references/ops/release-checks.md) にあります

## CI での利用

- 対象リポジトリを作業ディレクトリにした非対話（`-p`）は、受託開発先の顧客と出所不明の資産では開始しません。自分または自社の資産は、対話で確認した基準と一致するときだけ、静的・設定・依存に限って続行します
- 基準は、対象の `.claude/`・`.mcp.json`・`.claude-plugin/`・`CLAUDE.md`・`.vscode/` の内容を正規化したハッシュです。CLAUDE.md を変えただけでも基準から外れ、対話での確認がもう一度要ります。基準の更新は対話でだけ行います
- 非対話の audit は、対話で登録した範囲（承認の記録つき）がある対象でだけ動きます。先に対話で `scope-only` を実行してください
- 実行の例（作業領域で起動し、対象を絶対パスで指定する形）:

  ```bash
  claude -p '/bug-bounty:audit target="<対象の絶対パス>" --non-interactive' --permission-mode auto
  ```

- 報告書は、保存先の対象ごとのフォルダの `reports/<実行 ID>/`（summary.md と detail.md）に出ます。CI の成果物として集めるときは、このフォルダを取り出し、取扱注意として扱ってください（公開の場所に置かない）
- 診断は合否を返しません。`claude -p` の終了コードは指摘の有無を表さないので、CI の合否の条件にしないでください。報告書を人が読んで判断します
- 使い捨ての CI では、基準のハッシュを CI の secrets か変数（コードの外）で渡し、workflow のファイルに書かないでください。CI のジョブには、モデルの認証情報のほかの秘密を置かないでください

## ファイル構成

```text
plugins/bug-bounty/
├── .claude-plugin/
│   └── plugin.json
├── README.md
├── LICENSE
├── commands/            # audit.md・retest.md・check-refs.md（参照資料の点検）
├── skills/              # 入口 orchestrator-audit と各段のスキル（各スキルに evals/。入口の 2 つのスキルに起動の部品 references/scripts/start/bb-start.sh）
├── agents/              # static-reviewer・config-auditor・dependency-analyst・finding-verifier
├── hooks/
│   └── hooks.json       # 診断の窓の中と、診断したセッション（封印）で道具の呼び出しを検査する
└── references/          # 安全の規則・証拠とマスク・重大度・知識資産・固定文・検証・運用の手順（ops/）・出典台帳・ライセンス・スクリプト
```

references/ の各フォルダの中身は [references/README.md](references/README.md) にあります。

## カスタマイズ

| 変えたいもの | 編集する場所 |
|---|---|
| 観点・seed・基準の対応 | `references/knowledge/` の JSON（JSON が正本。Markdown は写し） |
| 固定文 | `references/fixed-text/fixed-texts.json` |
| 送信の上限・遮断器 | `references/safety/` と `references/scripts/core/` の定数 |
| 面ごとの事実と窓の道具の名前 | `references/safety/surface-profiles.json` と `references/safety/window-allowlist.json`（観測の記録の参照つきで observed にします。手順は `references/scripts/checks/CLAUDE.md` の利用ルール 10） |

変更は、試験（`references/scripts/tests/`）と lint（`references/scripts/checks/`）を同じコミットで通してください（自己試験で確かめられます）。実行時にプラグインのフォルダのファイルを書き換えないでください。

## 不具合と脆弱性の報告

- 不具合と要望は、GitHub の Issue（https://github.com/dmajima/claude-plugins/issues）で知らせてください。顧客の情報・診断の報告書・ログを貼らないでください
- このプラグイン自身の脆弱性は、公開の Issue ではなく、GitHub の非公開の報告（Private vulnerability reporting）で知らせてください。手順と、報告に含めない情報は [references/ops/security-reporting.md](references/ops/security-reporting.md) にあります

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

### 参照する出典の利用条件（確認日 2026-12-12）

出典ごとの利用条件は、持ち主が 2026-12-12 に確かめました。判定の対象は、防御のための文書の参照・静的な確かめ・公開のメタデータの参照で、出典の本文・PDF・画像・表・コード・API の生の応答は同梱しません。会社の中の試験を、利用規約の「非商用」「個人の利用」とはみなしません。出典ごとの根拠の URL・判定した使い方・条件は `references/knowledge/sources.json`（人向けの写しは同じフォルダの `sources.md`）にあります。

| 提供元 | 出典 | 判定 | 条件の要約 |
|---|---|---|---|
| IPA | 安全なウェブサイトの作り方・安全な SQL の呼び出し方・20 ヶ条・TLS 暗号設定ガイドライン・10 大脅威 2026・届出状況と届出事例・注意喚起 | 条件付き適合 | 資料名・IPA・URL を表示し、要約は独自の文にして AI 要約の注記を付ける。PDF・表・図・例文・イラストは同梱しない |
| IPA | サイトの利用条件・刊行物の FAQ | 適合 | 規約の名称・URL・確認日を記録する |
| IPA | ウェブ健康診断仕様 | 参考のみ | 書誌と範囲の参照だけ。検査の手順・入力の例・判定の仕方を取り込まず、観点と動的確認の根拠にしない |
| MDN・OWASP・MITRE | MDN の 2 頁・OWASP の Top 10:2025・ASVS・API Security Top 10・WSTG・GenAI LLM Top 10 2026・CWE Top 25 | 条件付き適合 | 版を固定した ID・名称・URL と自作の対応表だけ。本文・定義の文・翻訳・手順は同梱しない |
| FIRST | CVSS | 条件付き適合 | 出典・版・スコア・ベクトルを併記し、原典の値と独自の評価を分け、FIRST の所有と許諾の旨を表示する |
| FIRST・Empirical Security | EPSS | 条件付き適合 | 予防的な防御の優先度の参考だけ。FIRST と Empirical Security・スコアの日付・版を表示する |
| Google（OSV.dev）・GitHub | OSV の API・GitHub Advisory Database | 条件付き適合 | 依存の確認に要る識別子・版・参照の URL だけ。記録ごとの出所とライセンスに従い、GitHub Advisory（CC BY 4.0）は出典・ライセンス・変更を表示する |
| NIST | NVD API 2.0 | 条件付き適合 | 0.1.0 は使わない（使うときは所定の非承認の文言を表示する） |
| CISA | KEV | 適合 | CC0 1.0。更新の優先順位付けに要る事実だけを使い、CISA の承認を示さない |
| IPA・JPCERT/CC | JVN iPedia・MyJVN | 不採用 | 実行時の照会にも点検にも使わない。再開と配布物の条件の確認の後に再判定する |
| e-Gov 法令検索 | 不正アクセス禁止法・刑法 | 適合 | 法令名・番号・条番号・確認日と URL。参照は試験の法的な許可にならない |
| AWS・Microsoft・Google Cloud | 侵入テストの方針 | 参考のみ | 人が確かめる参照先（題名・URL・確認日）。許可の範囲を自動で決める根拠にしない |
| 警察庁 | 警察白書 令和 8 年版 第 3 章 第 4 項 | 条件付き適合 | 公共データ利用規約（第 1.0 版）。出典と、本プラグインが要約・加工した旨を表示する |
| 派生元 | Claude-BugHunter・Agentic-Bug-Hunter | 参考のみ | 系譜と権利表記の記録（上の表）。点検は新しいコミット・リリースの有無だけを比べ、取り込みは人が行う |
| 本プラグイン | 既知の侵害版の一覧 | 保留 | 根拠・由来・許諾を照合し、持ち主の判定で「使う」となった項目だけを入れる。0.1.0 は 0 件で、依存の勧告の照会（OSV）は別に働く |

- 参考のみの出典は、人が確かめる参照先として残し、内容・機能を組み込みません。保留・不採用の出典は使いません
- 報告書の付録の「出典とデータ源」には、使った出典の名称・提供者・版・確認日・URL と、上の条件に沿った出典の表示が出ます

## ライセンス

[MIT License](LICENSE) の下で配布されています。

本プラグインは MIT ライセンスのもと無保証で提供されます（LICENSE 参照）。

- 上流から引き継いだ部分（上の「出典と帰属」）は、MIT と CC BY 4.0 の両方の条件に従います（SPDX 式 MIT AND CC-BY-4.0。ファイルごとの行は出典台帳）。`plugin.json` の `license` の値は MIT です
- 再配布するときは、著作権表示と許諾文（MIT の全文・CC BY 4.0 の URI）を同梱してください。引き継いだ部分には、出典と改変の旨の表示も残してください。ファイルを個別に転用するときも同じです
