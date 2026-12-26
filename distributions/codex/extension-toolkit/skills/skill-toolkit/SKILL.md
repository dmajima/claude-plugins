---
name: skill-toolkit
description: "Claude Code・Codex・Copilot CLI・標準版で共通に使う SKILL.md と手順、参照資料、評価ケースを作成・改修する。公開するスキルの選択と制限、本文の安全も確かめる。Claude Code だけで使う単独のスキルも作る。「スキルを作成」「スキルを改修」「SKILL.mdを書いて」で使う。Use when authoring reusable skills and references. SKIP when packaging a plugin (plugin-toolkit) or auditing one (extension-review)."
compatibility: プラグインに入れるスキルを作るときは、Node.js 24 以上と Git が要る。
---

# スキルの作成と改修

スキルの一式（SKILL.md・README・資料・スクリプト・評価例）を作り、直す。プラグインに入れるスキルは、一組の正本から全ての配布先へ同じ本文を配る。
生成と検査には [生成と検査の手順](../../references/native.md) の操作を使う。

## 責務

- SKILL.md・README・資料・評価例の中身を書く
- 資料とスクリプトの置き場を決め、相対リンクをそろえる
- ホスト固有の項目をアダプターに分け、制限を宣言する
- 公開する配布先を選び、生成した結果と発見一覧が合うことを確かめる
- 本文に、見えない文字と、ホストが置換・実行する形が無いことを確かめる

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|---|---|
| プラグインの外形、アダプターの設定、版 | `plugin-toolkit` |
| 手元のスキルをプラグインへ移すこと | `plugin-toolkit`（中身の書き直しは、ここで引き継ぐ） |
| コマンド・役割定義・フック | `command-toolkit`・`agent-toolkit`・`hook-toolkit` |
| README だけの作成と更新 | `readme-toolkit` |
| Python の環境の作成と撤去 | `environment-setup-toolkit` |
| 作った担当とは別の立場での検査 | `extension-review` |

## トリガー条件

- 「新しいスキル `<名前>` を作って」「スキルを作成」「SKILL.mdを書いて」
- 「`<名前>` スキルを改修」「`<名前>` に機能を追加」「分けて整理して」
- 「この用途のスキルが欲しい」
- 「このスキルは Codex に出さないで」「利用者が直接呼べないスキルにして」

「プラグインを作って」は `plugin-toolkit`、「コマンドを作って」は `command-toolkit`、「スキルをレビューして」は `extension-review` を使う。

## 前提

- スキルの名前と目的、起動の合図になる言い回し
- 置き場。プラグインの名前か、単独で使うこと
- プラグインに入れるなら、対象のリポジトリ（Git のルート）

## 実行モード判定

| 場面 | 見分け方 | 進め方 |
|---|---|---|
| 新しいスキルをプラグインに入れる | プラグインに `targets.json` があり、同じ名前のスキルが無い | 手順 2 から |
| 今あるスキルを直す | 指定された名前のスキルがある | [手順の資料](references/procedures.md) の 7 節で直し、手順 4 から |
| Claude Code だけで使う単独のスキル | プラグインに入れないと決まっている | [単独のスキル](references/standalone.md) の手順で作り、手順 7 へ |
| 旧構成のプラグインのスキル | `plugins/<プラグイン>/` だけがある | その配置のまま直す（[手順の資料](references/procedures.md) の 7 節） |

必須の項目が足りなければ、それだけを尋ねる。任意の項目は既定値を使う。非対話で必須の項目が足りなければ、何も書かずに止まる。

## 実行フロー

### 1. 対象と場面を決める

[共通の進め方](../../references/authoring.md) に沿って、対象のリポジトリ、配布先、作業 ID を決める。
新しく作る依頼で同じ名前のスキルがあれば止まり、別の名前にするか、今あるスキルを直すか、やめるかを確かめる。入れるプラグインが無ければ、先に `plugin-toolkit` で作るかを確かめる。

### 2. 骨組みを作る

`add-skill` をプレビューし、作られるファイルと公開される配布先を示す。承認を得てから適用する（[手順の資料](references/procedures.md) の 2 節）。
外部のスキルを参考にするよう指定されたときは、[参考にする条件](references/external-dependencies.md) に従う。使えなくても、同梱の雛形で続ける。

### 3. 中身を書く

[手順の資料](references/procedures.md) の 3 節と 4 節に沿って、雛形を具体的な内容に置き換える。

- 入力、手順、判断の基準、成果物、完了と停止の条件を書く。
- 本文は、全ての配布先で同じになる。ホストで違う行い方は、補足（`references/host.md`）に分けて参照させる。
- リンクは、書いてあるファイルからの相対にする。

### 4. ホスト固有の項目、制限、公開する配布先を決める

[ホスト固有の項目と制限](references/frontmatter-and-scope.md) に沿って、標準でない frontmatter の項目をアダプターへ分け、制限を `targets.json` に宣言する。制限を表せない配布先では、未対応に分類する。
公開する範囲が広がるなら、増えるものを示して承認を得る。

### 5. 評価例を書く

動作の分岐があれば、分岐ごとに評価例を書く。分岐の無い単純なスキルでは省ける。要否と書き方は [評価例の書き方](../../references/guides/eval-guide.md) で決める。

### 6. 生成して検査する

配布物が変わるなら版を上げ、`plan`、`build`、`validate` の順に動かす。次の全てを確かめる。

- 理由コードの不合格が無い。本文の安全（`HOST_EXPANSION`・`INVISIBLE_TEXT`）、本文に残ったホスト固有の語（`HOST_SPECIFIC`）、リンク切れ（`REFERENCE_BROKEN`）を含む
- 警告を 1 件ずつ見て、直すか、残す理由を言える
- 生成した `skills/` の直下が、`targets.json` の分類と合う
- 必須の 8 つの節がそろい、雛形の文や、置き換えていない `{…}` が残っていない。生成器は見ないので、目か、`extension-review` の機械検査で確かめる

カタログに載せているプラグインのスキルを直すと、新しい内容の実測が台帳にそろうまで `EVIDENCE_REQUIRED` だけが残る。スキルの誤りではないので、[生成と検査の手順](../../references/native.md) の 3.1 節の順に進めるか、足りない実測を示して引き渡す。

### 7. 引き渡す

[完了前の確認](../../references/checklists/completion-checklist.md) で自己検証する。代表の依頼、分岐、止まる場合を実演し、承認を得てから完了と伝える（ADR-032）。直す点があれば、直して、もう一度見せる。
作ったファイル、検査の結果、確かめていないことを分けて伝え、残っている作業の担当を示す。

## 重要な制約

- SKILL.md は 200 行まで。超えるなら、細かい手順を `references/` に分ける。
- 本文と資料に、特定のホストの変数、設定ディレクトリ、道具の名前を前提として書かない。
- 評価例は配布物に入らない。SKILL.md・資料・README からリンクしない。
- Python の環境を作るスクリプトと依存の一覧は、プラグインに 1 組だけ置く。スキルの下に作らない。
- 今あるファイルを、確かめずに上書きしない。スキルを、頼まれずに分けたりまとめたりしない。
- 独立したレビューが要るときは、書いた担当とは別の担当に任せる。できなければ、未実施と伝える。
- コミット、送信、公開は、明示の指示があるときだけ行う。

## 参照

- [作る・直す手順](references/procedures.md)
- [ホスト固有の項目、制限、公開する配布先](references/frontmatter-and-scope.md)
- [Claude Code だけで使う単独のスキル](references/standalone.md)
- [外部のスキルを参考にする条件](references/external-dependencies.md)
- [公開する範囲とアダプター](../plugin-toolkit/references/scope-and-adapters.md)
- [ディレクトリ構造規約](../../references/policies/conventions-structure.md)・[スクリプトの方針](../../references/policies/scripts-policy.md)・[依存の判断基準](../../references/policies/dependencies-policy.md)
- [説明文の書き方](../../references/guides/description-guide.md)・[誤認を避ける書き方](../../references/policies/ai-readability.md)
- [ホスト別の補足](../../references/host.md)・[生成先ごとの表記](../../references/notation.md)
