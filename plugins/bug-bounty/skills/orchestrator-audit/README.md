# orchestrator-audit (skill)

`/bug-bounty:audit` と `/bug-bounty:retest` の入口のスキルです。自社、または書面の承諾がある受託開発先の顧客の環境の防御的な診断（静的レビュー・依存と公開 CVE の照合・設定監査・IPA と事案に基づく観点）と、修正後の再確認を、スクリプト（bb.sh）の判定に従って進めます。対象のコードは変更しません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code がスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` および `references/` 配下を参照してください。

## 導入手順

### 前提

- Claude Code がインストール済み
- bug-bounty プラグインがインストール済み（導入の手順はプラグインの README を参照）

### 起動方法

このスキルは `/` のメニューに出ません（`user-invocable: false`）。次のコマンドから起動されます。

- `/bug-bounty:audit [target-path]`
- `/bug-bounty:retest [finding-id]`

スキルの frontmatter に `disallowed-tools` があるため、スキルの起動そのものが権限の確認になることがあります（対話のセッションでは確認が表示されます）。CI での扱いは「CI と点検のルーチンでの起動」を参照してください。

## 利用方法（基本）

作業領域（対象のリポジトリの外のフォルダ）で Claude Code を起動し、対象を絶対パスで指定します。

```text
/bug-bounty:audit <対象の絶対パス>
/bug-bounty:retest <finding-id>
```

audit の流れ（対話・自分または自社の資産の初回）:

1. 初回だけ、最初の画面の 2 行が表示されます
2. フックの自己確認が 1 回行われ、道具の呼び出しが 1 回止められます（正常な動きです）
3. 開始前の検査（対象の中の Claude の設定・保存先・検査の状態）の結果が表示されます
4. 1 回目の質問: 対象の区分（自分または自社 / 承諾のある顧客 / それ以外・分からない）
5. 2 回目の質問: 計画本文を確かめて、実行の承認（照会して実行 / 照会せず実行 / 中止）
6. 静的レビュー・設定監査・依存の照会と検証が進み、最後に報告書 2 ファイル（要約・詳細）の保存先の絶対パスが表示されます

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

- 未知の引数・併用できない引数は黙って捨てられず、有効な引数の一覧が「何が起きたか / 影響 / 次の手段」の 3 行で表示されます
- 顧客の資産の初回は、1 回目の質問の後に承諾の記録の入力（雛形つき。質問の回数に数えない）を求められ、2 回目の質問が 4 問になります

## 動作例

| 入力 | 主な表示 | 生成物（保存先の下） |
|---|---|---|
| `/bug-bounty:audit <対象の絶対パス>`（対話・初回） | 最初の画面の 2 行 → 開始前の検査 → 質問 2 回 → 保存先の絶対パス | `reports/<run_id>/summary.md`・`detail.md`、指摘台帳、実行記録 |
| `/bug-bounty:audit <対象の絶対パス> --non-interactive`（範囲が未確認） | 「何が起きたか / 影響 / 次の手段」の 3 行（SCOPE_UNCONFIRMED） | なし（開始しない） |
| `/bug-bounty:audit report-only` | 報告書の保存先 | 報告書 2 ファイル（台帳は変えない） |
| `/bug-bounty:retest <finding-id>` | 計画本文 → 承認の質問 → 照合の結果 → 回帰結果 | 報告書・台帳の状態の更新 |

保存先は、作業ディレクトリがリポジトリならそのルートの `.claude/.local/plugins/bug-bounty/`（`.gitignore` で除外されているとき）、それ以外は `~/.claude/.local/plugins/bug-bounty/` です。実行のたびに表示されます。

## CI と点検のルーチンでの起動

入口のスキル（本スキル）は `disallowed-tools` を持つため、起動が権限の確認になります。実機の確認では、承認する人がいない `claude -p`（acceptEdits）で起動が拒否され、`--allowedTools Skill` を付けると起動しました。CI で使うときは次を満たしてください。

1. 入口のスキルの起動を事前承認する: `--allowedTools Skill`（確かめた形。すべてのスキルの起動を許します）。スキル名で絞る規則の書式は未確認です（完了前のデモで確かめます）
2. bb.sh の命令（Bash）も `-p` では許可が要ります。許可は bb.sh の命令に限り、ほかの Bash を許可しないでください。非対話では質問を出さず、動的確認の送信は行いません（NON_INTERACTIVE）
3. 承認記録つきの範囲（scope）が要ります。作業ディレクトリが対象の配下なら、対話で記録した設定の基準も要ります。使い捨ての CI では基準のハッシュを CI の secrets か変数で渡し、workflow のファイルに書かないでください。作業ディレクトリを対象の外にして `target=` に対象の絶対パスを渡す構成なら、基準は要りません
4. 権限モードは default か acceptEdits のまま使ってください。確認を省く権限モードは使わないでください
5. 範囲の記録と登録簿の持ち込み方は、プラグインの README の CI の節を参照してください

点検のルーチン（`bug-bounty:maintain-references`）の起動の設定は、そのスキルの README を参照してください。

## 動作要件

| 要件 | 必須 | 用途 |
|---|---|---|
| bash（Windows は Git Bash） | 必須 | bb.sh とフック |
| Python 3.9 以上（標準ライブラリのみ） | 必須 | スクリプト（bb.sh が実行ごとに venv を作って使い、終わりに消します） |
| git | 必須 | 対象のリポジトリの読み取り |
| bug-bounty のフック（`hooks/hooks.json`） | 動的確認に必須 | 窓の中の道具の検査。確かめられないときは、静的・設定・依存だけを行います |

## カスタマイズ・拡張

- 範囲・承諾・宛先・重大度・状態・理由コードの判定と固定文は、スクリプトと `references/` の JSON が正本です。スキルの手順を変えても判定は変わりません
- 段の順を変えるときは、`references/flow-audit.md`・`references/flow-retest.md` と、スクリプトが出す封筒の `next` を同じ変更で直し、`evals/` のケースを更新してください
- 下位のスキルを足すときは、`references/handoff.md` の「段と担当」の表に行を足してください
- 窓の中で使う道具を足すときは、プラグインの `references/safety/window-allowlist.json` と `references/tools-in-window.md` を同じ変更で直してください（許可名は実機で観測した道具名から決めます）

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
│   ├── tools-in-window.md      窓の中の道具の作法・入力の要求・依頼への対応
│   ├── handoff.md              下位のスキルへの引き渡し
│   └── agents.md               エージェントの段
└── evals/
    ├── README.md               ケース一覧
    ├── demo.sh                 動作デモ（既定は計画の表示だけ）
    └── case-01〜12_*.md        動作分岐の期待挙動（case-12 は runnable の自己試験）
```

## 関連スキル

| スキル | 関係 |
|---|---|
| `bug-bounty:audit-scope` | 範囲・承諾・動的環境の登録の段 |
| `bug-bounty:audit-static` | 静的レビューと検証の段 |
| `bug-bounty:audit-config` | 設定監査の段 |
| `bug-bounty:audit-deps` | 依存の照会の段 |
| `bug-bounty:audit-report` | 報告書の段 |
| `bug-bounty:audit-retest` | 修正後の再確認の段 |
| `bug-bounty:maintain-references` | 参照資料の点検（本スキルからは呼ばない） |

## 技術スタック・アーキテクチャ

本スキルは判定をしません。bb.sh の各サブコマンドが標準出力に出す封筒（1 行の JSON）の `display` をそのまま表示し、`next` の命令（Bash・AskUserQuestion・Agent・Write）を順に実行します。利用者の文字列とエージェントの応答は、命令に入れずに作業フォルダの inbox に書き、スクリプトが検査します。

```mermaid
sequenceDiagram
  participant U as 利用者
  participant C as コマンド（audit・retest）
  participant O as orchestrator-audit
  participant B as bb.sh
  participant S as 下位のスキル・エージェント
  U->>C: /bug-bounty:audit 対象
  C->>O: Skill（先頭の語 + 引数）
  O->>B: session start（B01）
  B-->>O: 封筒（display・next・data）
  O->>U: display をそのまま表示
  O->>B: next の命令（canary・引数・開始前の検査）
  O->>S: 段の始めに Skill・packet ごとに Agent（同期）
  S-->>O: 最終の応答
  O->>B: inbox に書いて ledger ingest
  O->>U: 質問（next が求めたときだけ）
  O->>S: 報告書の段（audit-report だけが report render を実行）
  O->>B: tree verify・session end
  B-->>O: 保存先の絶対パス
  O->>U: display をそのまま表示
```
