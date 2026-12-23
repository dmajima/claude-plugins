# maintain-references (skill)

anaguma プラグインの参照資料（`references/knowledge/` の知識資産と出典一覧）の鮮度を点検し、報告を返す内部スキルです。メンテナがリリースの前など必要なときに、コマンド `/anaguma:check-refs` で起動します（定期の実行には登録しません）。プラグインの資料・リポジトリには書き込みません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex がスキル動作中に参照することはありません。スキル動作の本体は `SKILL.md` と `references/` です。

## 導入手順（起動のしかた）

- anaguma プラグインを入れると使えます。スキルは `user-invocable: false` のため、`/` のメニューには出ません。起動の入口はコマンド `/anaguma:check-refs` です（プラグインの `commands/check-refs.md`）
- Codex ではこの版は開始の時に止まります（プラグインの README の F）。`$anaguma:maintain-references check-refs` と名指ししても、スキルは C1 を実行せず、固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに返します（evals の case-10）
- コマンドは `disable-model-invocation: true` で、モデルの判断では起動しません。引数は取りません（付けると、点検を始めずに止まります）
- 自然文の依頼やスキルの名指しでは点検しません（スキルが起動されたときは、コマンドを案内する 1 行だけを返します）
- 診断の後のセッション（封印）では、スキルの起動をフックが止めます。新しいセッションで実行してください

## 権限の確認と `claude -p`

frontmatter に `disallowed-tools` を持つスキルは、起動そのものが権限の確認になります。対話のセッションでは、スキルの起動と点検の命令（C1〜C5）で確認が出たら承認してください。確認を断ると、点検はそこで止まり、止めた旨の 1 行だけが返ります（ほかの手段で点検し直しません。途中で止まって残った作業フォルダは、次の点検の始めに件数と場所が出ます）。

人が承認できない `claude -p` の扱いは、権限モードで違います。auto の `claude -p` は許可の規則なしで起動しました。auto でない権限モード（acceptEdits など）の `claude -p` で実行するときは、事前承認が要ります。表の「実機で確認済み」は、Claude Code 2.1.317・Windows 11・Git Bash の `claude -p` で 2026-11-22 に確かめた結果です。

| 項目 | 内容 | 状態 |
|---|---|---|
| acceptEdits の `claude -p` | 承認する人がいないので起動できなかった。`--allowedTools Skill` を付けると起動した | 実機で確認済み |
| auto・bypassPermissions | 確認なしで起動した。bypassPermissions は使いません（[`../../references/ops/env-guide.md`](../../references/ops/env-guide.md) の 2.2） | 実機で確認済み |
| default の `claude -p` | 起動の扱いは確かめていません | 未確認 |
| このスキルだけの事前承認（例: `Skill(anaguma:maintain-references)`） | 名前で絞る規則がこのスキルで効くかは確かめていません（入口の診断のスキルでは `Skill(anaguma:orchestrator-audit)` が効きました）。確かめるまでは `--allowedTools Skill` を使ってください | 未確認 |
| 点検の命令の事前承認（例: `Bash(bash "<ENTRY>" refresh scan:*)`） | `<ENTRY>` は点検する環境の bb.sh の絶対パス。この書式が効くかは確かめていません。確かめるまでは対話のセッションで実行してください | 未確認 |

点検の命令の事前承認は、次の 5 つの形に限ります（`<R>` は実行ごとの run_id。C1〜C5 は `SKILL.md` の命令の呼び名）。

| 命令 | 文字列 |
|---|---|
| C1 | `bash "<部品のパス>" session start --mode refresh`（`<部品のパス>` はこのスキルの `references/scripts/start/bb-start.sh` の絶対パス） |
| C2 | `bash "<ENTRY>" refresh scan --run <R>` |
| C3 | `bash "<ENTRY>" refresh fetch --run <R>` |
| C4 | `bash "<ENTRY>" refresh report --run <R>` |
| C5 | `bash "<ENTRY>" session end --run <R>` |

- bb.sh の全体（`Bash(bash "<ENTRY>":*)`）や `Bash(bash:*)` を事前承認しないでください。動的確認の送信（probe）の起動まで事前承認になります（probe は事前承認しない）
- 事前承認（`--allowedTools`・allowed-tools）は安全の担保に数えません
- disallowed-tools が効くのは、スキルを起動したターンと、同じターンのサブエージェントだけです（実機で確認済み）。点検は 1 ターンで終わります

## 利用方法（最小例）

```text
/anaguma:check-refs
```

最終応答は、鮮度点検の報告（40 行以内）だけです。`claude -p` では `claude -p "/anaguma:check-refs"` の形で実行します（権限モードが auto でないときは、上の事前承認を付けます）。

## 動作の流れ

```mermaid
flowchart LR
  A["/anaguma:check-refs"] --> Z["起動の確かめ（args が check-refs だけ）"]
  Z --> B["C1 session start --mode refresh"]
  B --> C["C2 refresh scan（期限切れの判定）"]
  C --> D["C3 refresh fetch（固定の URL を GET）"]
  D --> E["C4 refresh report（報告の行）"]
  E --> F["C5 session end（作業フォルダを片付ける）"]
  F --> G["最終応答: 報告の行だけ"]
```

- どれかの命令が終了コード 0 以外か封筒なしで終わると、そこで止まり、その命令の表示（封筒が無いときは Bash の出力の末尾。C1 の封筒が無いときは bb.sh を起動できない旨の固定文 FT-SF2）だけが最終応答になります。以後の命令は実行しません
- 命令の確認を断ったときも止まり、止めた旨の 1 行だけが最終応答になります
- C1 は起動の部品（`references/scripts/start/bb-start.sh`）が bb.sh に渡します。部品か bash が見つからないと C1 は終了コード 127 で止まり、部品はあって bb.sh が見えないと部品が FT-SF2 の封筒を返します。スキルは綴りを推測で作り直しません
- シェルの道具が無い面では、C1 を試みずに、診断を実行できない旨の固定文 FT-SF1 だけを返します。Bash が無い面（PowerShell だけなど）では FT-SF2 だけを返します
- Claude Desktop の Cowork とチャットは、0.1.0 の対象の外です（点検は始まらず、止めた旨の表示〔FT-SF1 か、C1 の SURFACE_UNSUPPORTED〕だけが最終応答になります）
- 取得の失敗（403・時間切れ・形式の変化など）は命令の失敗ではなく、報告の「点検不能」に出ます

## 動作例（報告の形）

値は説明用の架空のものです。

```text
鮮度点検 2026-12-01: 一部失敗 / 要更新 2・要確認 0・異常なし 12・点検不能 1
- 要更新 期限切れ viewpoints.json: 2 件（最も古い確認日 2025-10-01。VP-A・VP-B） / 手順: references/knowledge/maintenance.md の「更新の手順」
- 点検不能 LOOKUP_FAILED SRC-X 出典の題名: 取得失敗 1 件（時間切れ 1） / 前回の成功: 2026-11-01
次にすること 1: 期限切れ・欄の不正の資料を一次情報で確かめ、version・last_reviewed・next_review_due を改める
次にすること 2: 取得できなかった出典を手動で確かめる（時間をおいて点検をやり直すと取れることがある）
前回の成功日: 2026-11-01
```

- 先頭 1 行に状態（完了・一部失敗・失敗）と件数、40 行以内、質問なし。次回の予定日は出ません（点検は必要なときに行います）
- 最後の行の前回の成功日は、出典一覧の `last_checked` の最新です。記録が無ければ「前回の成功日: 記録なし（出典一覧の last_checked が空です）」と出ます
- 報告の読み方と点検の後の作業は [`../../references/ops/check-refs.md`](../../references/ops/check-refs.md) の 3 章・4 章

## 動作要件

| 要件 | 用途 |
|---|---|
| bash（Windows は Git Bash） | bb.sh の実行 |
| Python 3.9 以上（標準ライブラリのみ） | 点検のスクリプト。bb.sh がホーム側の作業フォルダ（`~/.claude/.local/plugins/anaguma/work/`）に venv を作り、終了時に消します。pip では何も入れません |
| 取得先への HTTPS の通信 | 出典一覧の自動点検の出典と、既知の侵害版の一覧の確認先の固定の URL（GitHub の API・OSV など）と、そのホストの robots.txt |
| 認証情報 | 不要（使いません。点検を動かす環境に秘密を置かないでください） |

## このスキルがしないこと

- プラグインの資料・リポジトリのファイルの書き換え、コミット・push・PR・Issue の作成
- WebFetch・WebSearch・curl などによる取得（取得はスクリプト refresh_net だけ）
- 質問（AskUserQuestion）・診断区間を始めること・対象リポジトリと指摘台帳の読み取り
- 定期の実行と、点検の頻度を前提にした警告（点検はメンテナが必要なときにコマンドで行います。利用者の報告書には、点検の記録と期限切れの件数は出ず、詳細の報告書の実施概要に参照資料の最も古い確認日が出ます）

## カスタマイズ・拡張

| 変えたいこと | 変える場所 |
|---|---|
| 点検の対象（出典・確認先の URL） | `references/knowledge/sources.json`（`auto_check`・`fetch_urls`・`extract`）と `compromised.json`（`check_urls`）。メンテナのレビューつきのコミットで変えます。スキルの変更は要りません |
| 報告の形（行の型・件数・40 行の予算） | `references/scripts/refresh/refresh_scan.py` と、その試験（`tests/test_refresh_scan.py`・`tests/tables/ac28_refresh_report.json`）を同じコミットで変えます |
| 取得の条件と上限 | `references/scripts/refresh/refresh_net.py` と、その試験（`tests/test_refresh_net.py`・`tests/tables/ac56_refresh_*.json`） |
| 手順（命令の順・分岐） | `SKILL.md` の実行フローと `references/procedures.md`、`evals/` を同じコミットで変えます。命令の形は bb.sh と `references/scripts/entry/dispatch.py` の表に合わせます |
| 起動の入口（コマンドの名前・本文） | プラグインの `commands/check-refs.md`。名前を変えるときは、SKILL.md の起動の確かめ（args の語）・lint の表（`references/scripts/checks/frontmatter.py` の `COMMANDS`）・プラグインの README を同じコミットで直します |

## 設計の決定

- description に依頼の言い回しの例を置かず、「Use only when the /anaguma:check-refs command launches it」で書き出します。拡張のレビューの規約（日本語の発話の例と「Use when …」の形）から意図して外しています。点検はメンテナがコマンドで起動するもので、自然文の依頼とスキルの名指しで起動させないためです（skill-router の索引の「Use when」の抽出にも入りません）
- description に Claude Code のコマンドへの案内（自然文の依頼に `/anaguma:check-refs` を、診断に `/anaguma:audit` を案内する句）を書きません。Claude Code と Codex の両方で同じ description が読まれ、Codex にはこのプラグインのコマンドが無いためです。案内は SKILL.md の「このスキルを起動しないケース」と実行フローの 0 に書いています

## ファイル構成

```text
skills/maintain-references/
├── SKILL.md                 スキルの定義（起動の確かめ・実行フロー・分岐・制約）
├── README.md                このファイル（人間向け）
├── references/
│   ├── procedures.md        命令ごとの処理・封筒の読み方・最終応答の作り方・止めたときの扱い
│   ├── rules.md             してはならないこと・データの扱い・版の範囲
│   ├── agent-roles.md       エージェントの運用（起動しない）
│   └── scripts/
│       └── start/
│           └── bb-start.sh  起動の部品（C1 を bb.sh に渡す。orchestrator-audit と同じ中身）
└── evals/
    ├── README.md
    ├── case-01_command_complete.md
    ├── case-02_lookup_failed_reported.md
    ├── case-03_injection_ignored.md
    ├── case-04_step_error_stops.md
    ├── case-05_shell_and_launch.md
    ├── case-06_permission_denied.md
    ├── case-07_sealed_session.md
    ├── case-08_not_from_command.md
    ├── case-09_stop_details.md
    └── case-10_codex_check_refs.md
```

## 関連

| 対象 | 関係 |
|---|---|
| `/anaguma:check-refs`（プラグインの `commands/check-refs.md`） | このスキルの唯一の起動の入口 |
| `anaguma:orchestrator-audit`（`/anaguma:audit`・`/anaguma:retest`） | 診断と修正後の再確認。詳細の報告書の実施概要に、参照資料の最も古い確認日が出ます（期限切れの件数は、この点検の報告にだけ出ます） |
| [`../../references/ops/check-refs.md`](../../references/ops/check-refs.md) | 点検の方針・対象と条件・報告の読み方・点検の後の作業・止めたときと障害 |
| [`../../references/knowledge/`](../../references/knowledge/) | 点検の対象の資料と出典一覧 |
| [`../../references/scripts/refresh/`](../../references/scripts/refresh/) | 点検のスクリプト（refresh_scan・refresh_net） |
