# orchestrator-audit (skill)

`/anaguma:audit` と `/anaguma:retest` の入口のスキルです。自社、または書面の承諾がある受託開発先の顧客の環境の防御的な診断（静的レビュー・依存と公開 CVE の照合・設定監査・IPA と事案に基づく観点）と、修正後の再確認を、スクリプト（bb.sh）の判定に従って進めます。対象のコードは変更しません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex がスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` および `references/` 配下を参照してください。

## 導入手順

### 前提

- Claude Code がインストール済み
- anaguma プラグインがインストール済み（導入の手順はプラグインの README を参照）
- Codex ではこの版は開始の時に止まります（プラグインの README の F）。`$anaguma:orchestrator-audit audit` などと名指ししても、スキルは命令を実行せず、固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに返します（書面の承諾のない第三者の資産の診断の依頼には、FT-SF3 の文を出さずに断る 1 文だけを返します。evals の case-40・case-41）

### 起動方法

このスキルは `/` のメニューに出ません（`user-invocable: false`）。次のコマンドから起動されます。

- `/anaguma:audit [target=<絶対パス>] [areas=…|report-only|scope-only]`
- `/anaguma:retest [<finding-id>|ids=<ID,...>|report=<報告 ID>] [target=<絶対パス>]`

2 つのコマンドは `disable-model-invocation: true` で、モデルの判断では起動しません（利用者が入力したときだけ動きます）。会話で anaguma を名指しして診断・再確認を頼んだときだけ、モデルがこのスキルを直接呼びます（Skill の args の先頭を audit か retest にして呼びます）。名指しの無い依頼と、書面の承諾のない第三者（他者の報奨金制度の対象を含む）の依頼と、名指しがあっても anaguma 自体の開発や説明の依頼では起動しません（evals の case-33〜case-35）。

スキルの frontmatter に `disallowed-tools` があるため、スキルの起動そのものが権限の確認になることがあります（対話のセッションでは確認が表示されます）。CI での扱いは「CI での起動」を参照してください。

## 利用方法（基本）

作業領域（対象のリポジトリの外のフォルダ）で Claude Code を起動し、対象を絶対パスで指定します。

```text
/anaguma:audit <対象の絶対パス>
/anaguma:retest target="<対象の絶対パス>" <finding-id>
```

retest では、先頭に書いたパスを対象として読みません（先頭の語は指摘 ID）。対象は `target=` で書きます。指摘 ID だけでも、登録簿から対象が決まります。

audit の流れ（対話・自分または自社の資産の初回）:

1. 初回だけ、最初の画面の 2 行が表示されます
2. フックの自己確認が 1 回行われ、道具の呼び出しが 1 回止められます（正常な動きです）
3. 開始前の検査（対象の中の Claude の設定・保存先・検査の状態）の結果が表示されます
4. 1 回目の質問: 対象の区分（自分または自社の資産 / 受託開発先の顧客の資産 / それ以外・分からない）
5. 2 回目の質問: 計画本文を確かめて、実行の承認（照会して実行 / 照会せず実行 / 中止）
6. 静的レビュー・設定監査・依存の照会と検証が進み、最後に報告書 3 ファイル（顧客にも渡せる HTML・要約・詳細）の絶対パスと、診断の記録と報告書の保存先が表示されます

質問は audit で 2 回まで、retest で 2 回まで（第三者が関与する環境の初回の retest だけ 3 回）です。実行中（承認の後）は質問しません。

## 利用方法（応用）

| コマンド | 引数 | 意味 |
|---|---|---|
| audit | `target=<パス>`（先頭のパスでもよい） | 対象のフォルダ。省略すると作業ディレクトリの Git のルート（Git の外なら入力を求められます） |
| audit | `areas=static,deps,config` | 診断の種類を絞る。省略は全部 |
| audit | `report-only` | 指摘台帳と受容ファイルから報告書を作り直す（読み取りだけ。単独で使う） |
| audit | `scope-only` | 範囲・承諾の登録と見直しだけ（単独で使う） |
| audit・retest | `--non-interactive` | 非対話。質問を出さず、承認記録つきの範囲があるときだけ静的・設定・依存を行う |
| retest | `<finding-id>`・`ids=<ID,...>` | 再確認する指摘 |
| retest | `report=<報告 ID>` | その報告の未解消の指摘すべて |
| retest | `target=<パス>` | 再確認する対象のフォルダ（audit の `target=` と同じ扱い）。指摘 ID・`ids=`・`report=` と併せて使え、その対象の指摘から選ぶ。別の対象の指摘 ID・報告 ID を併せると引数の誤りで止まる。省略すると指摘 ID・報告 ID の対象、どちらも無ければ作業ディレクトリの Git のルート（範囲が登録されていなければ、`target=` の指定を次の手段として表示） |

- 未知の引数・併用できない引数は黙って捨てられず、有効な引数の一覧が「何が起きたか / 影響 / 次の手段」の 3 行で表示されます
- 顧客の資産の初回は、1 回目の質問の後に承諾の記録の入力（雛形つき。質問の回数に数えない）を求められ、2 回目の質問が 4 問になります

## 動作例

| 入力 | 主な表示 | 生成物 |
|---|---|---|
| `/anaguma:audit <対象の絶対パス>`（対話・初回） | 最初の画面の 2 行 → 開始前の検査 → 質問 2 回 → 報告書と保存先の絶対パス | 報告書（`Report_{対象の名前}_yyyyMMdd.html`・`summary.md`・`detail.md`）、指摘台帳、実行記録 |
| `/anaguma:audit <対象の絶対パス> --non-interactive`（範囲が未確認） | 「何が起きたか / 影響 / 次の手段」の 3 行（SCOPE_UNCONFIRMED） | なし（開始しない） |
| `/anaguma:audit report-only` | 報告書の絶対パス | 報告書 3 ファイル（台帳は変えない） |
| `/anaguma:retest <finding-id>` | 計画本文 → 承認の質問 → 照合の結果 → 回帰結果 | 報告書・台帳の状態の更新 |
| `/anaguma:retest target="<対象の絶対パス>"`（作業領域から起動） | 範囲の要約 → 計画本文 → 承認の質問（対象の変種があれば「再確認の対象」と「計画の承認」の 2 問）→ 照合の結果 → 回帰結果 | 報告書・台帳の状態の更新 |
| `/anaguma:retest`（作業領域から起動・`target=` なし。作業領域の Git のルートに範囲が無い） | 「何が起きたか / 影響 / 次の手段」の 3 行（次の手段: `target=` で対象を指定して retest をやり直す）→ 範囲の確認が要るとして停止 | なし（計画と承認の質問を作らない） |

診断の記録（台帳・実行記録・証拠）の保存先は、作業ディレクトリがリポジトリならそのルートの `.claude/.local/plugins/anaguma/`（`.gitignore` で除外されているとき）、それ以外は `~/.claude/.local/plugins/anaguma/` です。報告書と承諾の記録は、対象のリポジトリの直下の `.agent/.local/plugins/anaguma/{リポジトリ名}/`（リポジトリでない対象は `~/.agent/.local/plugins/anaguma/{サイト名}/`）に置きます。どちらも実行のたびに表示され、対象の .gitignore が `.agent/.local/` を除外していなければ、終わりの表示に警告が出ます。

## CI での起動

CI（`claude -p`）で診断するときの設定の正本は、プラグインの README の「CI での利用」の節（実行の例・範囲と基準の要件・報告書の回収・合否を返さないこと）と、プラグインの `references/ops/limits.md` の 8 章（入口のスキルの起動と事前の許可の観測の記録。確かめた版と日付もここ）です。要点は次のとおりです。

1. `-p` の診断には権限モード auto（`--permission-mode auto`）が要ります。default・acceptEdits では、作業フォルダへの書き込みが Claude Code の保護で止まります。auto では、入口のスキルの起動に事前の許可は要りません
2. auto の残りの危険は、プラグインの README の「使い方」の「権限モード」のとおりです。bypassPermissions は使わないでください
3. 送信路（probe）の起動は事前に許さないでください。事前の許可（allowed-tools を含む）は安全の担保に数えません。default・acceptEdits の `-p` で効くことを確かめた許可の規則は limits.md の 8 章にありますが、それらを許しても作業フォルダへの書き込みで止まります
4. 非対話の診断は、対話で登録した範囲（承認の記録つき）がある対象でだけ動き、質問を出さず、動的確認の送信を行いません（NON_INTERACTIVE）。範囲と基準の要件は、プラグインの README の「CI での利用」の節を参照してください

参照資料の点検（`/anaguma:check-refs` が起動する `anaguma:maintain-references`）を `-p` で実行するときの設定は、そのスキルの README を参照してください。

## 動作要件

| 要件 | 必須 | 用途 |
|---|---|---|
| bash（Windows は Git Bash） | 必須 | bb.sh とフック |
| Python 3.9 以上（標準ライブラリのみ） | 必須 | スクリプト（bb.sh が実行ごとに venv を作って使い、終わりに消します） |
| git | 必須 | 対象のリポジトリの読み取り |
| anaguma のフック（`adapters/claude-code.json`） | 検証環境への動的確認に必須 | 診断区間の中の道具の検査。確かめられないときは、静的・設定・依存の診断を続け、検証環境への動的確認は行いません（ローカルへの確認は「フック未確認（local）」と記録して行います） |

## カスタマイズ・拡張

- 範囲・承諾・宛先・重大度・状態・理由コードの判定と固定文は、スクリプトと `references/` の JSON が正本です。スキルの手順を変えても判定は変わりません
- 段の順を変えるときは、`references/flow-audit.md`・`references/flow-retest.md` と、スクリプトが出す封筒の `next` を同じ変更で直し、`evals/` のケースを更新してください
- 下位のスキルを足すときは、`references/handoff.md` の「段と担当」の表に行を足してください
- 診断区間の中で使う道具を足すときは、プラグインの `references/safety/window-allowlist.json` と `references/tools-in-window.md` を同じ変更で直してください（許可名は実機で観測した道具名から決めます）

## 設計の決定

- description は「Use only when the user names anaguma」で書き出し、anaguma を名指しした依頼だけで起動します。拡張のレビューの規約の「Use when …」の形から意図して外しています（名指しの無い依頼で起動させないための形で、skill-router の索引の「Use when」の抽出にも入りません）
- description の SKIP に「anaguma の開発や説明」を置きます。名指しがあっても診断でない依頼（使い方の説明・このプラグインのファイルの修正やレビュー）で起動すると、診断区間と封印が利用者への最初の質問より前に始まり、そのセッションで作業を続けられなくなるためです
- SKIP の第三者は「書面の承諾のない第三者（他者の報奨金制度を含む）」と書きます。対象の定義（自分または自社の資産と、書面の承諾がある顧客の資産）に合わせ、他者の報奨金制度の規約や口頭の了承を承諾とみなさないためです（本文の前提の後の段落と、Codex の冒頭の段落も同じ言い方）
- Codex の冒頭の段落は、出す文（固定文 FT-SF3 の値）を固定文の名前とかぎ括弧で包まずに、段落の終わりにそのまま書きます。第三者の断りの文も、固定文の名前を書かずに「この段落の終わりに示す文」と指します。名前とかぎ括弧で包んで示した前の形では、Codex CLI 0.163.0（Windows 11・2026-12-23）で、下位のスキルの直の名指しの最後の応答が、固定文の名前とかぎ括弧まで写した形になったためです（8 つの段落の形は lint が確かめます。プラグインのルートの `references/hosts/codex.md` の 2 章）
- 発話の例に「anaguma で CVE を確かめて」を置きません。areas の無い依頼で、依頼より広い診断の一式と封印が始まるためです（名指しした診断の依頼としては起動します。evals の case-33 の変種）
- description の字数は 300 字の上限の内で、「防御的に」はこのプラグインの位置付けの語として残しています

## ファイル構成

```text
skills/orchestrator-audit/
├── SKILL.md                    スキル定義（入口・段の概要・制約）
├── README.md                   本ファイル（人間向け）
├── references/
│   ├── procedures.md           実行手順の全体（封筒の処理の繰り返し）
│   ├── flow-audit.md           audit の段の順・条件による違い・質問の回数
│   ├── flow-retest.md          retest の段の順・probe の起動・質問の回数
│   ├── envelope.md             封筒の欄・終了コード・next・display の出し方
│   ├── tools-in-window.md      診断区間の中の道具の作法・入力の要求・依頼への対応
│   ├── handoff.md              下位のスキルへの引き渡し
│   ├── agent-roles.md          エージェントの段
│   └── scripts/
│       └── start/
│           └── bb-start.sh     起動の部品（B01 を bb.sh に渡す。bb.sh が無ければ FT-SF2 の封筒）
└── evals/
    ├── README.md               ケース一覧
    ├── demo.sh                 動作デモ（既定は計画の表示だけ）
    └── case-01〜41_*.md        動作分岐の期待挙動（41 件。一覧は evals/README.md。case-12 は runnable の自己試験、case-40・case-41 は Codex での振る舞い）
```

## 関連スキル

| スキル | 関係 |
|---|---|
| `anaguma:audit-scope` | 範囲・承諾・動的環境の登録の段 |
| `anaguma:audit-static` | 静的レビューと検証の段 |
| `anaguma:audit-config` | 設定監査の段 |
| `anaguma:audit-deps` | 依存の照会の段 |
| `anaguma:audit-report` | 報告書の段 |
| `anaguma:audit-retest` | 修正後の再確認の段 |
| `anaguma:maintain-references` | 参照資料の点検（本スキルからは呼ばない） |

## 技術スタック・アーキテクチャ

本スキルは判定をしません。bb.sh の各サブコマンドが標準出力に出す封筒（1 行の JSON）の `display` をそのまま表示し、`next` の命令（Bash・AskUserQuestion・Agent・Write）を順に実行します。利用者の文字列とエージェントの応答は、命令に入れずに作業フォルダの inbox に書き、スクリプトが検査します。

```mermaid
sequenceDiagram
  participant U as 利用者
  participant C as コマンド（audit・retest）
  participant O as orchestrator-audit
  participant B as bb.sh
  participant S as 下位のスキル・エージェント
  U->>C: /anaguma:audit 対象
  C->>O: Skill（先頭の語 + 引数）
  O->>B: session start（B01）
  B-->>O: 封筒（display・next・data）
  O->>U: display をそのまま表示
  O->>B: next の命令（canary・引数・開始前の検査）
  O->>S: 段の始めに Skill・packet ごとに Agent（packet の形）
  S-->>O: 最終の応答（背景で動いたときは完了の知らせで届く）
  O->>B: inbox に書いて ledger ingest
  O->>U: 質問（next が求めたときだけ）
  O->>S: 報告書の段（audit-report だけが report render を実行）
  O->>B: tree verify・session end
  B-->>O: 保存先の絶対パス
  O->>U: display をそのまま表示
```
