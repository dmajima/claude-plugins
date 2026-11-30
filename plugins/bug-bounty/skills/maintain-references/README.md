# maintain-references (skill)

bug-bounty プラグインの参照資料（`references/knowledge/` の知識資産と出典一覧）の鮮度を月次で点検し、報告を返す内部スキルです。月次の点検ルーチンから Skill ツールで呼びます。プラグインの資料・リポジトリには書き込みません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code がスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` と `references/` です。

## 導入手順（起動のしかた）

- bug-bounty プラグインを入れると使えます。`user-invocable: false` のため、`/` のメニューには出ません
- 月次の点検ルーチンの本文から、Skill ツールで `bug-bounty:maintain-references` を起動します
- 対話のセッションで名指しして依頼しても、同じ手順で動きます（質問は出ません）
- ルーチンの登録は main が行います。登録の前に、頻度・点検の対象・報告先・権限・失敗の通知先をユーザーが確かめます（[`../../references/ops/refresh-routine.md`](../../references/ops/refresh-routine.md) の 2 章）

## ルーチンと `claude -p` での事前承認

frontmatter に `disallowed-tools` を持つスキルは、起動そのものが権限の確認になります。人が承認できないルーチンと `claude -p` では、事前承認が無いとこのスキルを起動できません。表の「実機で確認済み」は、Claude Code 2.1.317・Windows 11・Git Bash の `claude -p` で 2026-11-22 に確かめた結果です。

| 項目 | 内容 | 状態 |
|---|---|---|
| acceptEdits の `claude -p` | 承認する人がいないので起動できなかった。`--allowedTools Skill` を付けると起動した | 実機で確認済み |
| auto・bypassPermissions | 確認なしで起動した。bypassPermissions は使いません（[`../../references/ops/env-guide.md`](../../references/ops/env-guide.md) の 2.2） | 実機で確認済み |
| default の `claude -p` | 起動の扱いは未確認 | 未確認 |
| このスキルだけの事前承認（例: `Skill(bug-bounty:maintain-references)`） | 規則の書式が効くかは、完了前のデモで確かめてから記します | 未確認 |
| 点検の命令の事前承認（例: `Bash(bash "<ENTRY>" refresh scan:*)`） | `<ENTRY>` はルーチンの環境の bb.sh の絶対パス。書式は完了前のデモで確かめてから記します | 未確認 |

点検の命令の事前承認は、次の 5 つの形に限ります（`<R>` は実行ごとの run_id。C1〜C5 は `SKILL.md` の命令の呼び名）。

| 命令 | 文字列 |
|---|---|
| C1 | `bash "<部品のパス>" session start --mode refresh`（`<部品のパス>` はこのスキルの `scripts/bb-start.sh` の絶対パス。Cowork の分かれた形は末尾に `--base work` を付け、0.1.0 では止まる） |
| C2 | `bash "<ENTRY>" refresh scan --run <R>` |
| C3 | `bash "<ENTRY>" refresh fetch --run <R>` |
| C4 | `bash "<ENTRY>" refresh report --run <R>` |
| C5 | `bash "<ENTRY>" session end --run <R>` |

- bb.sh の全体（`Bash(bash "<ENTRY>":*)`）や `Bash(bash:*)` を事前承認しないでください。動的確認の送信（probe）の起動まで事前承認になります（probe は事前承認しない）
- 事前承認（`--allowedTools`・allowed-tools）は安全の担保に数えません
- disallowed-tools が効くのは、スキルを起動したターンと、同じターンのサブエージェントだけです（実機で確認済み）。点検は 1 ターンで終わります

## 利用方法（最小例）

ルーチンの本文の例:

```text
Skill ツールで bug-bounty:maintain-references を起動し、その手順に従ってください。
最終応答は、そのスキルが返す鮮度点検の報告だけにしてください。
```

## 動作の流れ

```mermaid
flowchart LR
  A["C1 session start --mode refresh"] --> B["C2 refresh scan（期限切れの判定）"]
  B --> C["C3 refresh fetch（固定の URL を GET）"]
  C --> D["C4 refresh report（報告の行）"]
  D --> E["C5 session end（作業フォルダを片付ける）"]
  E --> F["最終応答: 報告の行だけ"]
```

- どれかの命令が終了コード 0 以外か封筒なしで終わると、そこで止まり、その命令の表示（封筒が無いときは Bash の出力の末尾。C1 の封筒が無いときは bb.sh を起動できない旨の固定文 FT-SF2）だけが最終応答になります。以後の命令は実行しません
- C1 は起動の部品（`scripts/bb-start.sh`）が bb.sh に渡します。部品か bash が見つからないと C1 は終了コード 127 で止まり、部品はあって bb.sh が見えないと部品が FT-SF2 の封筒を返します。スキルは綴りを推測で作り直しません
- シェルの道具（Bash・PowerShell・mcp__workspace__bash）が無い面では、C1 を試みずに、診断を実行できない旨の固定文 FT-SF1 だけを返します
- Claude Desktop の Cowork とチャットは、0.1.0 の対象の外です。Cowork の分かれた形（シェルの道具が mcp__workspace__bash だけの面）では、C1 に `--base work` を付けて実行し、C1 が SURFACE_UNSUPPORTED で止まるので、その表示だけが最終応答になります
- 取得の失敗（403・時間切れ・形式の変化など）は命令の失敗ではなく、報告の「点検不能」に出ます

## 動作例（報告の形）

値は説明用の架空のものです。

```text
鮮度点検 2026-12-01: 一部失敗 / 要更新 2・要確認 0・異常なし 12・点検不能 1
- 要更新 期限切れ viewpoints.json: 2 件（最も古い確認日 2025-10-01。VP-A・VP-B） / 手順: references/knowledge/README.md の「更新の手順」
- 点検不能 LOOKUP_FAILED SRC-X 出典の題名: 取得失敗 1 件（時間切れ 1） / 前回の成功: 2026-11-01
次にすること 1: 期限切れ・欄の不正の資料を一次情報で確かめ、version・last_reviewed・next_review_due を改める
次にすること 2: 取得できなかった出典を手動で確かめ、次回の点検の結果を見る
前回の成功日: 2026-11-01 / 次回予定日（月次の目安）: 2027-01-01
```

- 先頭 1 行に状態（完了・一部失敗・失敗）と件数、40 行以内、質問なし
- 報告の読み方と月次の作業は [`../../references/ops/refresh-routine.md`](../../references/ops/refresh-routine.md) の 3 章・4 章

## 動作要件

| 要件 | 用途 |
|---|---|
| bash（Windows は Git Bash） | bb.sh の実行 |
| Python 3.9 以上（標準ライブラリのみ） | 点検のスクリプト。bb.sh がホーム側の作業フォルダ（`~/.claude/.local/plugins/bug-bounty/work/`）に venv を作り、終了時に消します。pip では何も入れません |
| 取得先への HTTPS の通信 | 出典一覧の自動点検の出典と、既知の侵害版の一覧の確認先の固定の URL（GitHub の API・OSV など）と、そのホストの robots.txt |
| 認証情報 | 不要（使いません。ルーチンの環境に秘密を置かないでください） |

## このスキルがしないこと

- プラグインの資料・リポジトリのファイルの書き換え、コミット・push・PR・Issue の作成（0.1.0 は Issue を作りません）
- WebFetch・WebSearch・curl などによる取得（取得はスクリプト refresh_net だけ）
- 質問（AskUserQuestion）・窓を開くこと・対象リポジトリと指摘台帳の読み取り
- 点検の警告（前回の成功日から 45 日超・資料ごとの確認間隔の超過）は 0.1.x です。本版は判定と表示だけです

## カスタマイズ・拡張

| 変えたいこと | 変える場所 |
|---|---|
| 点検の対象（出典・確認先の URL） | `references/knowledge/sources.json`（`auto_check`・`fetch_urls`・`extract`）と `compromised.json`（`check_urls`）。メンテナのレビューつきのコミットで変えます。スキルの変更は要りません |
| 報告の形（行の型・件数・40 行の予算） | `references/scripts/refresh/refresh_scan.py` と、その試験（`tests/test_refresh_scan.py`・`tests/tables/ac28_refresh_report.json`）を同じコミットで変えます |
| 取得の条件と上限 | `references/scripts/refresh/refresh_net.py` と、その試験（`tests/test_refresh_net.py`・`tests/tables/ac56_refresh_*.json`） |
| 手順（命令の順・分岐） | `SKILL.md` の実行フローと `references/procedures.md`、`evals/` を同じコミットで変えます。命令の形は bb.sh と `references/scripts/entry/dispatch.py` の表に合わせます |

## ファイル構成

```text
skills/maintain-references/
├── SKILL.md                 スキルの定義（実行フロー・分岐・制約）
├── README.md                このファイル（人間向け）
├── references/
│   ├── procedures.md        命令ごとの処理・封筒の読み方・最終応答の作り方・止めたときの扱い
│   ├── rules.md             してはならないこと・データの扱い・版の範囲
│   └── agents.md            エージェントの運用（起動しない）
├── scripts/
│   └── bb-start.sh          起動の部品（C1 を bb.sh に渡す。orchestrator-audit と同じ中身）
└── evals/
    ├── README.md
    ├── case-01_routine_complete.md
    ├── case-02_lookup_failed_reported.md
    ├── case-03_injection_and_update_request.md
    └── case-04_step_error_stops.md
```

## 関連

| 対象 | 関係 |
|---|---|
| `bug-bounty:orchestrator-audit`（`/bug-bounty:audit`・`/bug-bounty:retest`） | 診断と修正後の再確認。audit の報告書の冒頭に、参照資料の最も古い確認日と期限切れの件数が出ます |
| [`../../references/ops/refresh-routine.md`](../../references/ops/refresh-routine.md) | 点検ルーチンの方針・登録の内容・報告の読み方・月次の作業・停止と障害 |
| [`../../references/knowledge/`](../../references/knowledge/) | 点検の対象の資料と出典一覧 |
| [`../../references/scripts/refresh/`](../../references/scripts/refresh/) | 点検のスクリプト（refresh_scan・refresh_net） |
