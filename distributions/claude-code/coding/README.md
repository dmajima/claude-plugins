# coding

対象リポジトリの言語とフレームワークを自動で検出し、プロジェクトの規約に沿った実装と設計を進めるプラグインです。C#・Python・JavaScript・TypeScript・HTML・CSS・PHP・SQL の 8 言語に対応します。プロジェクト独自の規約を、言語の標準の規約より優先します。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install coding@dmajima-claude-plugins
```

導入の後、`/coding:coding` と入力し、実装したい内容を答えると始まります。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。ほかのプラグインには依存しません。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install coding@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### コマンド

| コマンド | 用途 |
|---|---|
| `/coding:coding [タスクの説明] [--non-interactive]` | 実装（6 フェーズ）。`orchestrator-coding` を起動する |
| `/coding:design [設計の対象] [--non-interactive]` | 設計だけ（4 フェーズ）。`orchestrator-design` を起動する |

説明を省くと、最初に内容を尋ねます。スキルは `/coding:project-conventions` や `/coding:coding-python` のように、それぞれ直接にも起動できます。

### 登録される担当

下の「役割の定義」の 4 つが、`coding:impl-reviewer` のような名前の担当として登録され、ワークフローから起動されます。`impl-reviewer` と `architect` は、読むことだけができます。

`deep-code-review` プラグインにも、同じ名前の `architect` と `test-engineer` があります。目的が違うので、名前で呼ぶときは `coding:` を付けてください。

### 制限

- 別のカタログの、同じ名前のプラグイン `coding` とは、どちらか一方だけを導入してください。両方を入れると、スキル・担当・コマンドの名前 `coding:*` が重なり、片方が見えなくなります。このプラグインが対象にするのは、下の「対応言語・フレームワーク」にある技術です。

## 使い方

次のように頼みます。どのスキルを使うかは、頼んだ内容と規模で決まります。

| 依頼の例 | 使うスキル |
|---|---|
| 「この機能を実装して」 | `orchestrator-coding`（標準モード・全 6 フェーズ） |
| 「このバグを直して」（1〜3 ファイルの小さな修正） | `orchestrator-coding`（クイックモード） |
| 「この機能の設計をして。実装はまだ」 | `orchestrator-design` |
| 「Python でこの処理を実装して」 | `coding-python`（単独実行モード） |
| 「C# の命名とインデントの規約を、根拠付きで確認して」 | `project-conventions` |

依頼に `--non-interactive` を付けると、確認の質問をせず、最も保守的な解釈を採用して進みます。採用した判断は成果物に記録されます。

### 実装ワークフローの流れ

1. **Intake**: ブランチ方針と不明点の確認、タスク分解（implementation-plan.md）
2. **Analyze**: 言語検出 → 言語スキル選択、規約優先順位の解決、影響範囲調査（impact-analysis.md）
3. **Design**: 言語をまたぐ設計原則 + 言語スキルのコード構造知識で設計（implementation-design.md）
4. **Implement**: 規約準拠の実装 + ビルド / Lint / テスト検証（file-list.md）
5. **Self-Review**: `impl-reviewer` + `test-engineer` の独立したレビュー（self-review-result.md）
6. **Report**: 報告書生成 + 機密情報チェック（implementation-report.md）

設計ワークフローは、Intake → Analyze → Design → Report（design-report.md）の 4 フェーズで、コードを変更しません。
成果物は、対象リポジトリの作業フォルダ `.agent/.local/work/<作業 ID>/` に生成され、完了時にそのパスが提示されます。作業フォルダを作れない場所では、会話で全文を示します（[知っておくこと](#知っておくこと)）。

## できること

### スキル

| スキル | 内容 |
|---|---|
| `orchestrator-coding` | 実装ワークフロー統括（6 フェーズ: 指示受領→分析→設計→実装→自己レビュー→報告） |
| `orchestrator-design` | 設計ワークフロー統括（4 フェーズ: 指示受領→分析→設計→報告、実装なし） |
| `project-conventions` | 対象のリポジトリに適用される言語規約を、出典とともに確認する。書き込みはしない |
| `coding-csharp`・`coding-python`・`coding-javascript`・`coding-typescript`・`coding-html`・`coding-css`・`coding-php`・`coding-sql` | 言語ごとの規約・コード構造・フレームワークの知識。ワークフローからの参照と、単独の起動の両方に対応する |

### 役割の定義

ワークフローは、次の役割を別の担当に任せます。定義は `agents/` にあります。

| 役割 | 内容 |
|---|---|
| `code-implementer` | 設計と規約に従った実コード実装（編集とコマンドの実行を行う） |
| `impl-reviewer` | 実装品質・規約準拠のレビュー（読み取り専用） |
| `test-engineer` | テスト十分性・回帰リスク評価とテスト実行 |
| `architect` | 大規模・高リスク変更の設計レビュー（読み取り専用） |

### 対応言語・フレームワーク

| 言語 | 言語スキル（デファクト規約） | 主なフレームワーク |
|------|--------------------------|------------------|
| C# | `coding-csharp`（Microsoft C# Coding Conventions） | ASP.NET Core / EF Core / Blazor / WebForms（レガシー） |
| Python | `coding-python`（PEP 8 / PEP 257） | Flask / Django / FastAPI |
| JavaScript | `coding-javascript`（Prettier デフォルト + 慣習） | Express / NestJS / React / Vue |
| TypeScript | `coding-typescript`（TS 公式 + typescript-eslint） | React / Next.js / Vue / Nuxt / Prisma |
| HTML | `coding-html`（Google HTML/CSS Style Guide） | JSX / SFC / Blade テンプレートの素の HTML 部分 |
| CSS | `coding-css`（Google HTML/CSS Style Guide + BEM） | Tailwind / Sass / Bootstrap |
| PHP | `coding-php`（PSR-1 / PSR-12 / PER） | Laravel / Symfony / WordPress |
| SQL | `coding-sql`（広く受け入れられた慣習 + 方言別公式仕様） | MySQL / SQL Server / PostgreSQL、ORM（Prisma / EF Core / SQLAlchemy / Eloquent） |

ツールチェーン系: Vite / Vitest / Playwright / Jest にも対応。検出マーカーの詳細は [言語とフレームワークの対応表](references/skill-index.md) にあります。

### 規約の優先順位

プロジェクト独自規約が常にデファクト規約より優先されます。

1. ユーザの明示指示
2. プロジェクトの機械設定（`.editorconfig` / リンター・フォーマッタ設定）
3. プロジェクトの文書規約（`.agent/references/conventions/` と `docs/` の規約文書）
4. 既存コードの一貫した慣習
5. 言語スキルのデファクト規約プロファイル

## 知っておくこと

- 実装では、対象リポジトリのソースを直接変更します。コミット・push・PR の作成は、頼まれるまで行いません。
- 計画・設計・レビューの記録と進捗は、対象リポジトリの `.agent/.local/work/<作業 ID>/` に残ります。Git の管理の外に置くものなので、除外の設定に入っていなければ、`.gitignore` に `/.agent/.local/` の行を足すかを確かめます。断っても続けられます。
- 同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。
- 実装と設計は、作業 ID を採れない場所でも使えます。たとえば、Git の外、コミットの無いリポジトリ、ブランチの上にいないとき（detached HEAD）、Node.js 24 以上を使えないとき（無い、24 より古い、ホストが `node` の実行を許可していない）です。作業フォルダと進捗は残さず、計画・設計書・レビューの結果は、会話で全文を示します。非対話や CI では、その全文が実行のログに残ります。ファイルで受け取りたいときと、ログに残したくないときは、Git の管理の外にある、既存のフォルダを指定してください。別の会話やホストへの引き継ぎと、中断した所からの再開はできません。
- 記録を残したいときは、Git のリポジトリと最初のコミット、ブランチ、[Node.js](https://nodejs.org/) 24 以上とその実行の許可のうち、足りないものを先に用意してください。頼まれずに用意することはありません。
- 規約の確認（`project-conventions`）には、Node.js 24 以上と、対象の `.agent/project.md` と `.agent/references/README.md` が要ります。`.agent/references/conventions/` のプロジェクト規約と、同梱の言語規約を読みます。対象のルートを指定すれば、Git の外でも使えます。
- 実装の後のレビューと、大規模・高リスクの設計のレビューは、作った担当とは別の担当が行います。別の担当を用意できないときは、自己点検で代えず、レビューを未実施として記録し、その工程で保留します。
- 対応していない言語では、言語スキルが無いことを伝えます。推測した規約では進めません。
- 検証のために、対象のプロジェクトのビルド・Lint・テストのコマンドを実行します。コマンドによっては、依存の取得などで通信します。このプラグイン自身は、外部へ何も送信しません。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。規約の読み取りと、作業 ID・進捗の記録に使う。無くても、実装と設計は、記録を残さずに続けられる。規約の確認（project-conventions）には要る。確かめ方: `node --version` |
| Git | 2.26 以上。作業 ID・進捗の記録に使う。Git の外での実装・設計と、対象のルートを指定した規約の確認には要らない。確かめ方: `git --version` |
| 依存するプラグイン | なし |

## 直し方

正本は、[配布元のリポジトリ](https://github.com/dmajima/claude-plugins) の `sources/coding/core/` と、配布先ごとに違う分の `client-adapters/<対象>/coding/` にあります。下のパスは、断りが無ければ `sources/coding/core/` の中の場所です。直したら、配布物を作り直します。

### 知識の置き場所

「SSOT」は、言語をまたぐ決まりをまとめた、ただ 1 つの正本を指します。

| 知識 | 置き場所 |
|------|---------|
| 設計観点・リスクヘッジ・データフロー | SSOT `references/design-principles.md` |
| 規約の優先順位解決・言語検出・成果物テンプレート | SSOT `references/` |
| 言語ごとの規約・コード構造・ツールチェーン | 各言語スキル `skills/coding-{lang}/references/` |
| 言語横断 FW（React / Vue / Node / ORM 等） | SSOT `references/frameworks/` |
| 単一言語専用 FW（.NET / Python Web / PHP Web） | 該当言語スキル内 |

### やりたいことと、直す場所

| やりたいこと | 方法 |
|-------------|------|
| 新しい言語への対応 | `references/language-skill-template.md` に従い言語スキルを追加 + `references/skill-index.md` に検出マーカー登録 |
| フレームワークの追加 | 単一言語専用は言語スキル内 `references/frameworks/`、言語横断は SSOT `references/frameworks/` に追加 |
| フェーズ手順の調整 | 各オーケストレーターの `references/workflow.md` を編集 |
| 設計観点・リスク分類の変更 | `references/design-principles.md` を編集 |
| 規約優先順位の変更 | `references/conventions-resolution.md` を編集 |
| レビュー観点の調整 | `agents/impl-reviewer.md` / `agents/test-engineer.md` を編集 |
| 導入手順・制限、質問の出し方や担当の頼み方の補足 | `client-adapters/<対象>/coding/` の `readme.md`・`host.md` を編集 |
| Claude Code のコマンドと、担当に許す道具・モデル | `client-adapters/claude-code/coding/` の `commands/`・`agents/` を編集 |

### ファイル構成

```text
coding/
├── agents/                           # 役割の定義 4 件
├── skills/
│   ├── project-conventions/          # 規約の確認
│   ├── orchestrator-coding/          # 実装ワークフロー統括（references/ に workflow.md と agents.md）
│   ├── orchestrator-design/          # 設計ワークフロー統括（同じ構成）
│   ├── coding-csharp/                # 言語スキル（conventions.md + frameworks/dotnet.md）
│   ├── coding-python/                # 言語スキル（conventions.md + frameworks/python-web.md）
│   ├── coding-javascript/            # 言語スキル（conventions.md）
│   ├── coding-typescript/            # 言語スキル（conventions.md）
│   ├── coding-html/                  # 言語スキル（conventions.md）
│   ├── coding-css/                   # 言語スキル（conventions.md）
│   ├── coding-php/                   # 言語スキル（conventions.md + frameworks/php-web.md）
│   └── coding-sql/                   # 言語スキル（conventions.md + 方言 3 種）
├── references/                       # 言語をまたぐ資料（SSOT）
│   ├── README.md / CLAUDE.md         # 索引（人向け / エージェント向け）
│   ├── design-principles.md          # 設計観点・リスクヘッジ・データフロー
│   ├── conventions-resolution.md     # 規約優先順位の解決
│   ├── language-detection.md         # 言語・FW 検出手順
│   ├── skill-index.md                # 検出マーカー → 言語スキル対応表
│   ├── language-skill-template.md    # 言語スキル追加ガイド
│   ├── work.md                       # 進捗の記録と引き継ぎ
│   ├── host.md                       # ホストごとの補足（正本は client-adapters/<対象>/coding/host.md）
│   ├── frameworks/                   # 言語横断 FW（node / react / vue / frontend-tooling / orm）
│   └── template/                     # 成果物テンプレート 7 種
└── scripts/
    ├── CLAUDE.md                     # 索引
    ├── conventions/read.mjs          # 対象と同梱の規約の読み取り
    └── _shared/work/                 # 作業 ID と進捗（リポジトリの sources/_shared/work/ の写し）
```

## ライセンス

[MIT License](LICENSE)
