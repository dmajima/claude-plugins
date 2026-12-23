# audit-deps（スキル）

## 概要

anaguma の audit のうち、依存の診断（areas=deps）を受け持つ内部スキルです。対象の lockfile を棚卸しし、利用者が承認したときだけ公開パッケージの名前と版で勧告を照会し、照会の結果の解釈（到達性・適用の可否）をエージェント dependency-analyst に任せて指摘台帳へ取り込みます。

## このドキュメントについて

このファイルは人間向けのリファレンスです。Claude Code と Codex がスキルの動作中に参照することはありません。動作の本体は `SKILL.md` と `references/` です。

## 責務（要約）

| 段 | 内容 |
|---|---|
| 棚卸し | lockfile を読み、照会の対象（公開の依存）・照会しない依存・この版で未確認の形式・読めない形式を件数で示す |
| 照会 | 承認があるときだけ、公開パッケージの名前・版・エコシステムを OSV・KEV・EPSS へ送る。「照会せず実行」を選んだら送らない |
| 解釈 | 勧告のある依存と既知の侵害版に一致した依存を dependency-analyst が解釈し、スクリプトが検査して台帳に入れる |

## 導入手順

- プラグイン anaguma を導入すると同梱されます。このスキルだけを導入する手順はありません
- `user-invocable: false` のため `/` のメニューに出ません。`/anaguma:audit` の実行中に `anaguma:orchestrator-audit` が呼びます
- Codex ではこの版は開始の時に止まります（プラグインの README の F）。Codex でこのスキルを名指ししても、命令を実行せず、固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに返します

## 使い方（利用方法の基本）

利用者:
> /anaguma:audit areas=deps

Claude（要約）:
> 1. 依存の記録を棚卸しし、「依存の記録: 3 ファイル（照会の対象 120 件・照会しない 4 件）」のように件数を出します
> 2. 実行の承認の画面で「照会して実行」「照会せず実行」「中止」から選びます（質問は orchestrator-audit が出します）
> 3. 「照会して実行」なら公開パッケージの名前・版・エコシステムだけを送ります。ソースコードと非公開の依存の名前は送りません。「照会せず実行」なら送らず、依存は「未照会」と表示されます
> 4. 勧告のある依存を dependency-analyst が解釈し、指摘台帳に取り込みます。報告書は audit-report が作ります

## 動作例

| 場面 | 画面に出る行（例） |
|---|---|
| この版で未確認の形式（例: yarn.lock） | 「この版では未確認の形式の依存の記録: 1 ファイル（『該当なし』ではありません）」 |
| 照会の一部の失敗 | 「12 件のパッケージが判定不能で、『該当なし』ではありません」 |
| 照会せず実行 | 「120 件のパッケージは照会していません（照会の承認がありません）」 |
| CVSS の自己評価を求めた | 「この版は CVSS の自己評価を出しません」 |

ケースごとの期待動作は `evals/` にあります。

## 動作要件

| 項目 | 内容 |
|---|---|
| 依存の記録の形式（0.1.0） | requirements.txt（== で固定した行）・package-lock.json（lockfileVersion 2・3）・pnpm-lock.yaml。ほかの形式は「未確認」と表示します |
| 照会先 | api.osv.dev・www.cisa.gov（KEV）・api.first.org（EPSS）。https で、証明書を検証します |
| 実行環境 | bash と Python 3.9 以上（bb.sh が実行ごとに venv を作ります）。照会するときは上の宛先へ直接つながる https の通信が要ります。0.1.0 の照会はプロキシと独自の CA（TLS を検査する社内のプロキシなど）に対応しません。届かない照会は判定不能として件数つきで報告に出ます |
| 非対話（CI など） | 前回の対話の実行で「照会して実行」を選んだ照会先だけを使います。無ければ送りません |

## カスタマイズ・拡張

- この版で読める lockfile の形式は「動作要件」の表の 3 つです（例: yarn.lock・poetry.lock は「未確認」と表示します）。形式を足すときは、プラグイン直下の `references/scripts/intel/lockfile.py` と試験（`references/scripts/tests/`）を同じ変更で直します
- 照会先と上限の値は、プラグイン直下の `references/scripts/intel/intel_net.py` の定数です。実行時に変える手段はありません
- 手順の文言を変えたときは、`evals/` の該当するケースも直します

## 設計の決定

- description に利用者の発話の例を置きません。このスキルは入口のスキル（`anaguma:orchestrator-audit`）からだけ呼ばれる内部のスキルで、名指しの無い利用者の依頼で起動させないためです。拡張のレビューの規約（description に日本語の発話の例を 3 つ以上置く）から、意図して外しています。利用者の依頼は `/anaguma:audit` へ案内します
- `user-invocable: false` は `/` のメニューに出さないだけで、モデルの判断での呼び出しは止まりません。`disable-model-invocation` は入口のスキルからの呼び出しも塞ぐので付けません。そのため、起動の条件は description の書き方（発話の例を置かない・「Use only when」）で絞ります（拡張のレビューの規約には、ほかのスキルからだけ呼ぶスキルの例外の定めがありません）
- description は「Use only when …」で書き出します。拡張のレビューの規約の「Use when …」の形から意図して外しています（名指しの無い依頼と利用者の直接の依頼で起動させないための形で、skill-router の索引の「Use when」の抽出にも入りません）
- description に Claude Code のコマンドへの案内（`/anaguma:…` を案内）を書きません。Claude Code と Codex の両方で同じ description が読まれ、Codex にはこのプラグインのコマンドが無いためです。案内は SKILL.md の「このスキルを起動しないケース」に書いています
- description の SKIP の「書面の承諾のない第三者」は、自分または自社の資産（書面の承諾が無い）を外さない言い方です（書面の承諾の記録が要るのは顧客の資産だけ）

## ファイル構成

```text
audit-deps/
├── SKILL.md                  スキルの定義（概要・トリガー・フロー）
├── README.md                 このファイル（人間向け）
├── references/
│   ├── procedures.md         手順の細部（封筒の欄・命令・分岐）
│   ├── rules.md              送信・禁止・表示・CVSS の求め・終了コードの規則
│   └── agent-roles.md        エージェントの段の定義
└── evals/
    ├── README.md
    ├── case-01_interactive_query.md
    ├── case-02_declined_no_send.md
    ├── case-03_non_interactive_partial.md
    └── case-04_cvss_request_invalid_output.md
```

## 関連スキル

| スキル・エージェント | 関係 |
|---|---|
| `anaguma:orchestrator-audit` | 呼び出し元（在庫の段で読み込む）。計画・承認の質問・B16 のループと段の順・終了コードの扱い |
| `anaguma:audit-scope` | 資産区分・承諾・照会の事前承認（scope） |
| `anaguma:audit-static` | finding-verifier による検証の packet（依存の指摘を含む） |
| `anaguma:audit-report` | 依存の指摘・未照会・判定不能・照会元の CVSS（未検算）の表示 |
| `anaguma:audit-retest` | 修正後の依存の再照合 |
| エージェント `anaguma:dependency-analyst` | 照会の結果の解釈（到達性・適用の可否） |
