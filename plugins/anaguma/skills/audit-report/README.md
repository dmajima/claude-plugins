# audit-report（スキル）

## 概要

anaguma の audit・retest のうち、報告書の段を受け持つ内部スキルです。スクリプト（bb.sh の report render）が指摘台帳と実行記録から報告書 3 ファイル（HTML・要約・詳細）を作り、本スキルは画面の表示（3 ファイルの絶対パス・件数と診断範囲・提出前の確認）をそのまま出します。報告書の本文を Claude が書き換えたり要約したりすることはありません。

## このドキュメントについて

このファイルは人間向けのリファレンスです。Claude Code と Codex がスキルの動作中に参照することはありません。動作の本体は `SKILL.md` と `references/` です。

## 導入手順

- プラグイン anaguma を導入すると同梱されます。本スキルだけを導入する手順はありません
- `user-invocable: false` のため `/` のメニューに出ません。`/anaguma:audit`・`/anaguma:retest` の実行中に `anaguma:orchestrator-audit` が呼びます
- Codex ではこの版は開始の時に止まります（プラグインの README の F）。Codex でこのスキルを名指ししても、命令を実行せず、固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに返します

## 使い方（利用方法の基本）

利用者:
> /anaguma:audit target=<対象の絶対パス> report-only

Claude（要約）:
> 1. 開始前の検査の後、台帳の今の状態から報告書を作り直します（診断はしません。台帳は変わりません）
> 2. 「報告書を作りました（…）」と、HTML・要約・詳細の絶対パス、件数と診断範囲、提出前の確認を表示します
> 3. 中身は表示されたパスから開いて確かめます。Claude は報告書を要約・言い換えしません

通常の `/anaguma:audit` と `/anaguma:retest` では、診断・再確認の段の後に本スキルが動き、最後に保存先が表示されます。

## 責務（要約）

| 段 | 内容 |
|---|---|
| 生成 | report render を 1 回実行し、報告書 3 ファイルを、対象のリポジトリの `.agent/.local/plugins/anaguma/{リポジトリ名}/yyyyMMdd_reports/`（リポジトリでない対象はホームの同じ相対）に作らせる |
| 表示 | 画面の表示を改変・要約せずに出す。総合判定の語（PASS・OK・安全・問題なし）を出さない |
| 提出前の確認 | 顧客の資産では、確かめる 3 項目・確認者の役割と日付の案内・事実の件数・未確認の取り決めの警告を、質問にせず一覧で出す。自分または自社の資産では件数と取扱注意の 1 行を出す |

## 動作例

| 場面 | 画面に出る行（例） |
|---|---|
| 報告書の生成 | 「HTML: <保存先>/<日付>_reports/Report_<対象の名前>_<日付>.html」「要約: <保存先>/<日付>_reports/summary.md」「詳細: <保存先>/<日付>_reports/detail.md」 |
| 件数と診断範囲 | 「指摘 3 件・該当箇所 4 か所（指摘 ID 5 件。対応が必要な推定 1 件・判定不能 1 件）・診断範囲: 未完了（未実施 2 項目）」 |
| 自分または自社の資産の提出前の確認 | 「提出前の確認: 対応が必要な推定 1 件・判定不能 1 件。取扱注意: 未修正の脆弱性の概況を含みます。共有は必要な範囲に限ってください。」 |
| 顧客の提出前の確認 | 「提出前の確認:」に続いて、固定文 L・3 項目・「確認者の役割と確認日を記録してください（質問はしません）」・事実の件数・（未確認の取り決めがあれば）固定文 W |
| HTML だけを作れない・書けない | 「HTML の報告書は作りませんでした（…）。要約と詳細を使ってください」（作らなかったとき）・「HTML の報告書は書けませんでした（…）。要約と詳細を使ってください」（書けなかったとき） |
| 台帳の記録の不一致 | 「指摘台帳の連鎖が一致しません（検査不能）: …」（報告書は作られません） |

ケースごとの期待動作は `evals/` にあります。

## 動作要件

| 項目 | 内容 |
|---|---|
| 実行環境 | bash（Windows は Git Bash）と Python 3.9 以上。bb.sh が実行ごとに venv を作ります（標準ライブラリだけを使います） |
| 起動の経路 | `/anaguma:audit`（report-only を含む）と `/anaguma:retest` の実行の中だけです。利用者が直接呼ぶ手順はありません |
| 外部への送信 | ありません。報告書の段は送信しません |

## 報告書の扱い

- HTML（`Report_{対象の名前}_yyyyMMdd.html`）は、顧客への報告とエンジニアの確認の両方に使う 1 ファイルです（取扱注意）。ブラウザーで開くと、該当箇所の図（1 マスが 1 か所。重大度の色つき）・追従する目次・絞り込み・原典へのリンクが使えます。章立ては詳細と同じで、理由コードなど、診断担当者だけが使う物を除いています
- 要約（`summary.md`）は 1 頁・50 行以内で、コードと所在を含みません。詳細（`detail.md`）は取扱注意の、受託側の手元の記録です。3 つのファイルは同じ章立て（1 総括・2 診断の概要・3 指摘一覧・4 指摘の詳細・5 診断範囲・付録）で、要約はその中の 5 つの節の抜き出しです
- 顧客に渡すのは HTML の 1 ファイルです。提出の前に、確認者が詳細のヘッダの「提出前の確認」を記入します（受託側が見る確認なので、HTML には入りません）。PDF が要るときは、HTML をブラウザーで開いて印刷から保存します
- 報告書は未修正の脆弱性の情報を含みます。公開の PR・Issue に投稿しないでください
- 作り直すときは `/anaguma:audit report-only` を実行します（台帳は変わりません）
- 報告書の作成が終了コード 0 以外で終わったときは、保存先にファイルが残っていても完成した報告書として扱わないでください

## カスタマイズ・拡張

- 報告書の構成・文言・件数の出し方の正本は、プラグイン直下の `references/scripts/report/` と `references/evidence/report-structure.md` です（HTML の見た目と動きは `assets/css/report.css`・`assets/js/report.js`）。変えるときは試験（`references/scripts/tests/` の `test_report_render.py`・`test_report_grouping.py`・`test_report_html.py`・`test_report_text.py`）を同じ変更で直します
- 固定文は `references/fixed-text/fixed-texts.json` の逐語です。実行時に変える手段はありません
- 手順の文言を変えたときは、`evals/` の該当するケースも直します

## 設計の決定

- description に利用者の発話の例を置きません。このスキルは入口のスキル（`anaguma:orchestrator-audit`）からだけ呼ばれる内部のスキルで、名指しの無い利用者の依頼で起動させないためです。拡張のレビューの規約（description に日本語の発話の例を 3 つ以上置く）から、意図して外しています。利用者の依頼は `/anaguma:audit report-only` へ案内します
- `user-invocable: false` は `/` のメニューに出さないだけで、モデルの判断での呼び出しは止まりません。`disable-model-invocation` は入口のスキルからの呼び出しも塞ぐので付けません。そのため、起動の条件は description の書き方（発話の例を置かない・「Use only when」）で絞ります（拡張のレビューの規約には、ほかのスキルからだけ呼ぶスキルの例外の定めがありません）
- description は「Use only when …」で書き出します。拡張のレビューの規約の「Use when …」の形から意図して外しています（名指しの無い依頼と利用者の直接の依頼で起動させないための形で、skill-router の索引の「Use when」の抽出にも入りません）
- description に Claude Code のコマンドへの案内（`/anaguma:…` を案内）を書きません。Claude Code と Codex の両方で同じ description が読まれ、Codex にはこのプラグインのコマンドが無いためです。案内は SKILL.md の「このスキルを起動しないケース」に書いています

## ファイル構成

```text
audit-report/
├── SKILL.md                  スキルの定義（概要・トリガー・フロー）
├── README.md                 このファイル（人間向け）
├── references/
│   ├── procedures.md         手順の細部（命令の出どころ・封筒の欄・終了コードの表）
│   ├── rules.md              表示・提出前の確認・依頼への対応の規則
│   └── agent-roles.md        エージェントの段の定義（使わない）
└── evals/
    ├── README.md
    ├── case-01_audit_customer_interactive.md
    ├── case-02_report_only_non_interactive.md
    ├── case-03_retest_requests.md
    ├── case-04_render_uncheckable.md
    └── case-05_html_not_created.md
```

## 関連スキル

| スキル | 関係 |
|---|---|
| `anaguma:orchestrator-audit` | 呼び出し元。段の順と、報告書の後の事後の確認（tree verify）と終了（session end） |
| `anaguma:audit-static`・`anaguma:audit-config`・`anaguma:audit-deps` | 指摘の検出・検証・台帳への取り込み（報告書の材料） |
| `anaguma:audit-retest` | 回帰の判定（retest の報告書の材料） |
| `anaguma:audit-scope` | 資産区分と承諾の記録（顧客の資産のヘッダの材料） |
