---
name: extension-review
description: "プラグイン・スキル・フック・コマンド・役割定義・チーム・カタログを、作った担当とは別の立場で検査し、根拠付きの総合判定を報告する。移行の前後で公開範囲が変わっていないかの比較にも使う。「スキルをレビュー」「プラグインを全体チェック」「マーケットプレイスをレビュー」で使う。Use when reviewing extensions and catalogs. SKIP when creating a package (plugin-toolkit) or publishing (marketplace-publish)."
compatibility: Node.js 24 以上、Git、Bash、Python 3.11 以上（PyYAML）が要る。
---

# Extension Reviewer

拡張を、作った担当とは別の立場で検査し、根拠を付けて総合判定を出す。対象の決め方と進捗の残し方は [共通の進め方](../../references/authoring.md) に従う。

## 責務

- 対象の種類と構成（新構成・旧構成）を見分け、見る観点と担当を決める
- 機械検査を動かし、機械で分からない意味・文章・妥当性を、独立した担当に評価してもらう
- 規格への適合、このリポジトリの設計、ホストでの実測を分けて採点する
- 移行や更新の前後で、公開範囲と通知の到達を比べる
- 指摘を重大度の順にまとめ、直すスキルを示す

## 責務外（他スキルが担当）

| 業務 | 担当 |
|---|---|
| 拡張の新規作成、指摘の修正 | 種別ごとの `*-toolkit`（[共通の進め方](../../references/authoring.md)の 3 節） |
| 旧構成から新構成への移行 | `restructure-toolkit` |
| カタログへの登録と解除 | `marketplace-toolkit` |
| 公開の判定と記録 | `marketplace-publish` |

## トリガー条件

- 「`{name}` スキルをレビュー」「`{name}` プラグインを全体チェック」
- 「マーケットプレイスをレビュー」「`marketplace.json` が正しいか確かめて」
- 「このディレクトリの構造が規約に合うか見て」「公開前に多角レビュー」
- 「移行の前後で、使えるものが減っていないか確かめて」

「新しいスキルを作って」は `skill-toolkit`、「公開して」は `marketplace-publish` へ渡す。

## 前提

| 決めること | 決まっていないとき |
|---|---|
| 対象のパス | 尋ねる。無いパスと、検査範囲の外のパスでは、何も評価せずに止まる |
| 目的（作業中の確認、掲載・公開の前、移行の前後の比較） | 依頼から読み取る。分からなければ「作業中の確認」とし、報告に書く |
| 対象の配布先 | 全ての配布先を見る。絞られたら、見なかった配布先を報告に書く |
| 比べる基準のコミット | 版・公開範囲・前後の比較に使う。分からなければ、その項目を未検査にする |

検査に要る道具が無いときは、その検査を未検査と書き、ほかを続ける。

## 実行モード判定

| 入力 | モード | 動作 |
|---|---|---|
| `--non-interactive` と `--auto-fix` | 非対話で自動修正 | 尋ねずに、直し方が 1 つに決まる軽微な指摘だけを直し、残りを報告する |
| `--non-interactive` だけ | 非対話 | 尋ねずに評価し、結果だけを示す。直さない |
| `--auto-fix` だけ | 自動修正 | 同じ軽微な指摘だけを直し、判断が要るものは尋ねる |
| どちらも無い | 対話 | 観点の追加と、直すかどうかを尋ねる |

## 実行フロー

### 1. 種類と構成を見分ける

`sources/<名前>/targets.json` があれば新構成、`plugins/<名前>/` だけなら旧構成。

| 種類 | 新構成の場所 | 旧構成の場所 | チェックリスト |
|---|---|---|---|
| プラグイン | `sources/<名前>/` と `client-adapters/<対象>/<名前>/` | `plugins/<名前>/` | [plugin](references/checklists/plugin.md)・[versioning](references/checklists/versioning.md)・[scripts-policy](references/checklists/scripts-policy.md) と、含むものの全て |
| スキル | `core/skills/<スキル>/` | `skills/<スキル>/` | [skill-target](references/checklists/skill-target.md) |
| フック | `core/features.json`、アダプターの `hooks.json`・`run.mjs` | manifest が指す設定、`hooks/hooks.json` | [hook](references/checklists/hook.md) |
| コマンド | `client-adapters/claude-code/<名前>/commands/` | `commands/`、manifest が指す場所 | [command](references/checklists/command.md) |
| 役割定義 | `core/agents/`、Claude Code のアダプターの `agents/` | `agents/`、単体の Markdown か TOML | [agent](references/checklists/agent.md) |
| チーム | `core/references/teams/` | `references/teams/` | [team](references/checklists/team.md) |
| README | `core/README.md`、アダプターの `readme.md` | `README.md` | [readme-doc](references/checklists/readme-doc.md) |
| カタログ | 3 つのカタログとルートの README | Claude Code と Codex の 2 つ | [marketplace](references/checklists/marketplace.md) |

全ての対象に [common](references/checklists/common.md) を、最後に [process](references/checklists/process.md) を使う。移行や更新の前後を比べるときは [migration](references/checklists/migration.md) を足す。
`distributions/` を渡されたら、正本の側を見る。配布物は、作り直した結果との一致で確かめる。ホストに導入された写しを渡されたら、正本のあるリポジトリを尋ねる。

### 2. 機械検査を動かす

[自動検査の手順](references/automated-checks.md) に従う。新構成では `validate`・`check.mjs`・`run_checks.py`、旧構成では `layout.mjs`・`check.mjs`・`run_checks.py` を使う。未検査（終了コード 2、`not_checked`）を書き出しておく。

### 3. 担当を決めて、評価を頼む

[チームの選び方](references/team-selection.md) で、最低 3 人の担当と観点を決める。実装の経緯を知らない新しい担当に、[渡すもの](../../references/checklists/review-freshness.md) をそろえて頼む。起こし方は [ホスト別の補足](../../references/host.md) に従う。
独立した担当を用意できない観点は「未実施」とし、自分の見直しで代えない。

### 4. チェックリストを通す（必須）

担当の評価と機械検査の結果がそろったら、1 の表のチェックリストを全項目見て、OK・NG・NA・未確認のどれかを付ける。付け方と記録の形は [チェックリストの使い方](references/checklist-selection.md) にある。これが済むまで、総合判定を決めない。

### 5. 3 つに分けて採点する

| 面 | 見ること | 判定 |
|---|---|---|
| 規格 | Agent Plugins v1.0.0 と Agent Skills への適合 | 合格・不合格・未検査・対象外 |
| 設計 | このリポジトリの決まり（配置・分類・版・台帳など）と、内容の妥当性 | 合格・不合格・未検査 |
| 実測 | ホストでの導入・発見・実行・通知の到達 | 機能と配布先ごとに、台帳の 6 つの区分 |

分け方と、指摘のまとめ方、総合判定（`APPROVE`・`CONDITIONAL_APPROVE`・`REJECT`）の条件は [レビューの観点](references/review-perspectives.md) に従う。

### 6. 報告する

3 つの面の判定、総合判定、重大度ごとの指摘（ファイルと行、問題、直し方）、チェックリストの記録、未検査と未実施の理由を示す。担当を減らした場合や、委譲の方法を変えた場合は、そのことも書く。

### 7. 直す、または引き渡す

| 結果 | 次にすること |
|---|---|
| `APPROVE` で、公開の希望がある | `marketplace-publish` を案内する |
| High 以上の未確認がある | 確かめる方法を示し、確かめた後の再レビューを勧める。公開は勧めない |
| Critical か High がある | 直すスキルを示し、直した後の再レビューを勧める |

`--auto-fix` では、[自動で直してよいもの](../../references/checklists/validation-rules.md) だけを直し、機械検査をやり直して、直した件数と残りを報告する。`--non-interactive` も指定されていれば、Critical か High が残ったときに失敗（終了状態 1）で終える。

## 重要な制約

- チェックリストを全部通す前に、総合判定を決めない。
- 作った担当、直した担当の自己確認を、レビューに数えない。
- 未検査・未実施・実測の無い機能を、合格に数えない。形の検査の合格を、ホストで動く証拠にしない。
- リリース条件や配置の不合格を、規格の違反と書かない。
- 旧構成のプラグインに、新構成の置き場を求めない。`distributions/` を直接直さない。
- 安全の指摘、構造の変更、説明文を、自動で直さない。必ず利用者に確かめる。
- 見つけた秘密の値を、報告・進捗・担当への依頼に書かない。

## 参照

| 用途 | 資料 |
|---|---|
| 何を、どの道具か人が確かめるか | [検証ルール](../../references/checklists/validation-rules.md) |
| 置き場の決まり | [構造規約](../../references/policies/conventions-structure.md) |
| 生成と検査のコマンド | [生成と検査の手順](../../references/native.md) |
| チームの定義 | [plugin-review-team](../../references/teams/plugin-review-team.md)・[skill-review-team](../../references/teams/skill-review-team.md)・[hook-security-team](../../references/teams/hook-security-team.md) |
| 尋ね方 | [利用者との対話](../../references/guides/user-interaction.md) |
| 終える前の自己検証 | [作業を終える前の確認](../../references/checklists/completion-checklist.md)（レビューだけなら実演は要らない） |
