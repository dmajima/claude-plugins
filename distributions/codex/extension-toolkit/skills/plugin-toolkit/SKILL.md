---
name: plugin-toolkit
description: "Claude Code・Codex・Copilot CLI・標準版に配るプラグインの外形、公開範囲、アダプター、版を作成・改修し、手元のスキルやコマンドを正本へ移す。「プラグインを作成」「プラグインを移管」「スキルをプラグインに追加」「配布先を増やして」で使う。Use when building or refactoring plugin packages. SKIP when authoring a single skill (skill-toolkit) or moving a legacy plugin to the new layout (restructure-toolkit)."
compatibility: Node.js 24 以上と Git が要る。
---

# プラグインの作成と改修

プラグインの外形、公開する範囲、ホストごとの設定、版を決め、正本を作る・直す。スキルやフックの中身は、担当のスキルに引き継ぐ。
生成と検査には [生成と検査の手順](../../references/native.md) の操作を使う。

## 責務

- 外形: `core/plugin.json`・README・LICENSE
- 公開する範囲: `targets.json` の分類、共有スクリプト、依存、制限、同梱
- ホストごとの設定: `adapter.json`・`readme.md`・`host.md`
- 版を上げるかどうかと、上げる桁
- 手元の資産（プロジェクトか利用者の設定にある、スキル・コマンド・役割定義・フック・MCP の設定）を、写して正本に入れること

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|---|---|
| SKILL.md・資料・評価例の中身 | `skill-toolkit` |
| コマンド・役割定義・フックの中身 | `command-toolkit`・`agent-toolkit`・`hook-toolkit` |
| README の本文を整えること | `readme-toolkit` |
| 著作権者の変更、第三者の資料の台帳 | `mit-license-toolkit` |
| カタログへの登録と解除 | `marketplace-toolkit` |
| 公開の判定 | `marketplace-publish` |
| 旧構成のプラグインを新構成へ移すこと | `restructure-toolkit` |
| 作った担当とは別の立場での検査 | `extension-review` |

## トリガー条件

- 「新しいプラグイン `<名前>` を作って」「プラグインを作成」
- 「手元のスキルをプラグインに移管」「`<名前>` をプラグイン化して」
- 「`<プラグイン>` にスキル・コマンド・フックを追加」
- 「配布先に Copilot CLI を足して」「Codex には出さないようにして」
- 「設定ファイルのフックを、プラグインに切り出して」

スキルの中身だけなら `skill-toolkit`、カタログへの登録だけなら `marketplace-toolkit` を使う。

## 前提

- 対象のリポジトリ（Git のルート）。プラグインの導入先には書かない
- プラグインの名前
- 新しく作るときは、作者と目的
- 移すときは、移す元の場所と名前

## 実行モード判定

| 場面 | 見分け方 | 進め方 |
|---|---|---|
| 新しく作る | `sources/` にも `plugins/` にも、同じ名前が無い | 手順 2 |
| 今あるプラグインを変える | `sources/<名前>/targets.json` がある | 手順 3 |
| 手元の資産を移す | 移す元が指定されている | 入れるプラグインが無ければ手順 2 を先に済ませ、手順 4 へ進む |
| 旧構成のプラグインを直す | `plugins/<名前>/` だけがある | [手順の資料](references/procedures.md) の 5 節。新構成へ移す依頼なら `restructure-toolkit` へ渡す |

必須の項目が足りなければ、それだけを尋ねる。任意の項目は既定値を使う。非対話で必須の項目が足りなければ、何も書かずに止まる。

## 実行フロー

### 1. 対象と場面を決める

[共通の進め方](../../references/authoring.md) に沿って、対象のリポジトリ、配布先、作業 ID を決める。
新しく作る依頼で同じ名前があれば止まり、別の名前にするか、今あるプラグインに足すか、やめるかを確かめる。

### 2. 新しく作る

1. 名前・目的・作者・配布先を決める。配布先の既定は Claude Code・Codex と標準版で、Copilot CLI は明示されたときだけ加える。
2. `create` をプレビューし、作られるファイルを示して承認を得てから適用する。
3. 雛形を、依頼の内容に合わせて完成させる（[手順の資料](references/procedures.md) の 1 節）。雛形のままのスキルや README を残さない。

### 3. 公開する範囲とホストごとの設定を変える

1. 足すものに合う操作を選ぶ（[手順の資料](references/procedures.md) の 2 節と 3 節）。
2. 全ての配布先で、必須・任意・未対応のどれかに分類する（[公開する範囲とアダプター](references/scope-and-adapters.md) の 2 節）。未対応には、利用者に伝わる理由を書く。
3. 公開する範囲が広がるなら、増えるものを示して承認を得る。

### 4. 手元の資産を移す

[移すときの規則](references/migration-rules.md) に沿って、写す、ホスト固有の部分を分ける、書き換える、の順に進める。移す元は変えない。

### 5. 版を決める

配布物の内容が、前に掲載した版から変わるなら、`core/plugin.json` の `version` を上げる。変わらなければ上げない。桁は [版の決まり](../../references/policies/versioning.md) で決める。

### 6. 生成して検査する

`build`、`validate`、`check.mjs` の順に動かす。公開する範囲が増えていれば、台帳の承認待ちに書く。不合格は正本を直してやり直し、未検査は未検査のまま伝える。
カタログに載せているプラグインでは、内容が変わると、新しい内容の実測が台帳にそろうまで `EVIDENCE_REQUIRED` の不合格が残る。[生成と検査の手順](../../references/native.md) の 3.1 節の順に進め、実機で試せなければ、足りない実測を示して引き渡す。

### 7. 引き渡す

[完了前の確認](../../references/checklists/completion-checklist.md) で自己検証し、実演して承認を得る（ADR-032）。
作ったファイル、検査の結果、確かめていないことを分けて伝え、残っている作業（中身の作成、カタログへの登録、別の立場での検査）の担当を示す。

## 重要な制約

- 移す元のファイルを、変えない・動かさない・消さない。設定ファイルのフックも、写すだけにする。
- 同じ名前のファイルを、確かめずに上書きしない。
- 公開する範囲を、頼まれずに広げない。制限を外す変更も、広げる変更として扱う。
- `distributions/` と `docs/maps/` を手で直さない。
- 秘密の値、個人や端末に固有のパスを、正本に入れない。
- ほかのプラグインへの依存は、無いと全体が起動できないものだけを宣言する。
- コミット、送信、公開は、明示の指示があるときだけ行う。

## 参照

- [作る・変える手順](references/procedures.md)
- [公開する範囲とアダプター](references/scope-and-adapters.md)
- [手元の資産を移すときの規則](references/migration-rules.md)
- [ホスト固有の項目と制限](../skill-toolkit/references/frontmatter-and-scope.md)
- [ディレクトリ構造規約](../../references/policies/conventions-structure.md)・[依存の判断基準](../../references/policies/dependencies-policy.md)
- [ホスト別の補足](../../references/host.md)・[生成先ごとの表記](../../references/notation.md)
