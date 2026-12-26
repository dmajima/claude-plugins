---
name: readme-toolkit
description: "プラグインやスキルの README.md に、使い方と、配布先ごとの導入手順・動作要件・制限・再承認を記述・更新する。共通の本文とホスト別の差し込みを書き分ける。「READMEを作成」「利用ガイドを直して」「スキルの説明書を更新」で使う。Use when writing extension README files. SKIP when editing the marketplace root README or catalogs (marketplace-toolkit)."
compatibility: Node.js 24 以上と Git が要る。
---

# README の作成と更新

人が読む README を、今の内容に合わせて書く・直す。何をどこに書くかは [README の方針](../../references/policies/readme-policy.md)、書き方と例は [README の書き方](../../references/guides/readme-writing-guide.md) が正。
対象の決め方と進捗の残し方は [共通の進め方](../../references/authoring.md)、生成と検査は [生成の手順](../../references/native.md) に従う。

## 責務

- 新構成のプラグインの、共通の本文（`core/README.md`）と、配布先ごとの差し込み（`readme.md`）を書く
- スキルの README と、旧構成のプラグインの README を書く
- 導入のコマンド、使える機能、制限、再承認、データ領域の変更が、配布先ごとの実際の内容と合っていることを確かめる
- 経緯の記述と、使えなくなった機能の説明を取り除く

## 責務外（他スキルが担当）

| 業務 | 担当 |
|---|---|
| 動作要件の元になる値（OS、最低対応版、ランタイム）と、公開する範囲 | `plugin-toolkit` |
| SKILL.md と資料 | `skill-toolkit` |
| ルートの README の一覧と、対応する版の表 | `marketplace-toolkit` |
| 動作を確認した版の記録（台帳） | `marketplace-publish` |
| `LICENSE` と第三者の資料の台帳 | `mit-license-toolkit` |

## トリガー条件

- 「`dev-toolkit` の README を書いて」「README を最新化して」
- 「利用ガイドを直して」「導入手順が古い」「Codex での使い方も書いて」
- 「`code-formatter` スキルの説明書を更新して」
- 「README から変更履歴を消して」

「マーケットプレイスの README を最新化して」は `marketplace-toolkit`、「SKILL.md を直して」は `skill-toolkit` へ渡す。

## 前提

| 決めること | 決まっていないとき |
|---|---|
| 対象（プラグイン、スキル、またはフォルダ） | 尋ねる |
| カタログの場所（`<所有者>/<リポジトリ>`） | リモートの設定から案を示して尋ねる。分からなければ「未定」と書き、報告する |
| 利用者が行う手当て（再承認、登録し直し）の有無 | 版の差と配布先の内容から案を作り、確かめる |

## 実行モード判定

| 入力 | 動作 |
|---|---|
| `--plugin <名前>`・`--skill <名前>`・パス、または対象が分かる依頼 | そのまま進める |
| `--non-interactive` | 尋ねない。今の内容から分かることだけを書く。必須の節を書けなければ、書かずに止まる |

## 実行フロー

### 1. 直す場所を決める

| 対象 | 直す場所 |
|---|---|
| 新構成のプラグイン | `sources/<名前>/core/README.md` と、`client-adapters/<対象>/<名前>/readme.md` |
| 新構成のスキル | `sources/<名前>/core/skills/<スキル>/README.md` |
| 旧構成のプラグインとスキル | `plugins/<名前>/` の中の `README.md`。差し込みは使わない |
| `distributions/` の下の README | 生成物なので直さない。上の正本を直すと伝える |
| ルートの README | `marketplace-toolkit` に渡す |
| そのほかのフォルダ | そのフォルダの `README.md`（[雛形](../../references/templates/readme/README.md)） |

### 2. 今の内容を読む

README の記述からではなく、正本から読み取る。

| 読むもの | 分かること |
|---|---|
| `core/plugin.json`、`targets.json` | 目的、配布先ごとの必須・任意・未対応と理由、依存 |
| `adapter.json` | カタログの ID、最低対応版、要るランタイム |
| `core/skills/*/SKILL.md`、`mcp.json` | できること、依頼の言葉、書き込む場所、外部への接続 |
| アダプターの `hooks.json`・`commands/`、`features.json` | その配布先だけにある通知・守り・コマンド |

### 3. 書き分ける

- どの配布先でも正しいことを `core/README.md` に書く。
- 導入のコマンド、起動の書き方、通知、再承認、制限を `readme.md` に書く。
- 動作要件の表と、使えない機能の一覧は、差し込み位置に生成される。文章で重ねない。
- 動作を確認した版と、実機で確かめていないことは、どちらにも書かない。台帳の記録から、ルートの README に出る。
- ある配布先に出さないスキルやコマンドへのリンクは、出す配布先の `readme.md` に書く。

既にある文章は、今も正しければ残す。経緯の記述は消す。消してよいか迷う内容（利用者が書いた注意など）は、示して確かめる。

### 4. 生成して、通して読む

新構成では、版を上げて `build` と `validate` を通す。その後で、`distributions/<対象>/<名前>/README.md` を配布先ごとに最初から最後まで読む。
見るのは、見出しの重なり、その配布先に無い機能の説明、別のホストの書き方、埋め残しである。
カタログに載せているプラグインでは、README だけの変更でも配布物の内容が変わり、実測がやり直しになる（[生成の手順](../../references/native.md) の 3.1 節）。先にそのことを伝え、ほかの直しとまとめるかを尋ねる。

### 5. 確かめる

[README の方針](../../references/policies/readme-policy.md) の 10 節の項目を確かめる。導入のコマンドは、カタログの ID と照らす。動かして確かめていない手順は、報告に「未確認」と書く。

### 6. 引き渡す

[完了前の確認](../../references/checklists/completion-checklist.md) で自己検証し、変えた箇所を配布先ごとに見せる。文書だけの変更なら、実演は省いてよい（同じ資料の 2.4.4）。

## 重要な制約

- `distributions/` の README と、生成される表を手で直さない。
- 差し込み位置（`<!-- generated:host -->` と `<!-- generated:requirements -->`）は、1 つずつ、単独の行で残す。
- 使えない機能を、使えると書かない。
- 実機で試した結果（確かめた版、「未実測」）を、`core/README.md`・`readme.md`・`host.md` に書かない。書くと配布物の内容が変わり、その結果が使えなくなる。
- 変更の経緯、版ごとの履歴、廃止した機能を書かない。
- エージェントに読ませる手順を、README だけに書かない。SKILL.md と資料から README へリンクしない。
- 端末に固有の絶対パスと、秘密の値を書かない。
- 新構成のファイルは UTF-8（BOM なし）と LF で書く。旧構成のファイルは、元の文字コードと改行を保つ。

## 参照

| 用途 | 資料 |
|---|---|
| 節の順番、書く場所、確かめる項目 | [README の方針](../../references/policies/readme-policy.md) |
| 例、よくある誤り | [README の書き方](../../references/guides/readme-writing-guide.md) |
| ライセンスの節 | [ライセンスの方針](../../references/policies/license-policy.md) の 5 節 |
| ホストごとの書き方の違い | [生成先ごとの表記](../../references/notation.md) |
| 尋ね方と、スキルの呼び方 | [ホスト別の補足](../../references/host.md) |
