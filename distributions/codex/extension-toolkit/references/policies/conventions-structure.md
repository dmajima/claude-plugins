# ディレクトリ構造規約

プラグインの正本・アダプター・配布物の置き場と、置いてよいものを定める。
命名は [conventions-naming.md](conventions-naming.md)、共通の禁止事項は [conventions-general.md](conventions-general.md)、スクリプトの書き方は [scripts-policy.md](scripts-policy.md) を参照。

## 1. 対象と厳格度

| 階層 | 厳格度 | 検査 |
|---|---|---|
| `sources/<名前>/`・`core/` の直下、Skill の直下、`client-adapters/<対象>/<名前>/` | **厳格（列挙したもの以外を置かない）** | 生成器と [配置の検査](../../scripts/native/layout.mjs)が不合格にする |
| `distributions/<対象>/<名前>/` | **生成物。手で直さない** | 再生成との一致、置かないものの混入 |
| `references/` と `scripts/` の中 | 推奨。6 節の禁止だけを検査する | 配置の検査と人のレビュー |

`plugins/<名前>/` だけを持つプラグイン（旧構成）は、この規約の対象にしない。旧構成の配置は、[配置の検査](../../scripts/native/layout.mjs)が従来の許可リストで見る。新しいプラグインを旧構成で作らない。

## 2. リポジトリの配置

```text
<リポジトリ>/
├── sources/
│   ├── _shared/<名前>/                 # プラグインの間で共有するスクリプト
│   └── <プラグイン>/
│       ├── core/                       # 3 節
│       └── targets.json                # 公開する範囲（ビルド専用）
├── client-adapters/<対象>/<プラグイン>/  # 5 節。対象は portable・codex・copilot・claude-code
├── distributions/<対象>/<プラグイン>/    # 生成物。コミットする
├── docs/releases/<プラグイン>.json      # 台帳
├── docs/imports/<プラグイン>.json       # 取り込みの記録（旧構成から移したものだけ。切り替えると消える）
└── docs/maps/<プラグイン>.json          # 正本と派生先の対応表（生成物）
```

正本と配布物を結ぶのは生成器だけとする。カタログは `distributions/` だけを参照し、標準版（`portable`）はどのカタログからも参照しない。

## 3. `core/` の直下（厳格）

| 置いてよいもの | 必須 | 配布物 | 内容 |
|---|---|---|---|
| `plugin.json` | 必須 | manifest の元 | 標準 manifest の書式。名前・版・説明・作者・ライセンスを持つ |
| `README.md` | 必須 | 含める | 人向けの説明。ホスト別の箇所は差し込み位置だけを書く（[readme-policy.md](readme-policy.md)） |
| `LICENSE` | 必須 | 含める | MIT の標準文（[license-policy.md](license-policy.md)） |
| `skills/<Skill>/` | 任意 | 選んだものだけ | 4 節 |
| `features.json` | フックがあれば必須 | 含めない | 固有機能の種類・共通処理・必要ファイル・目印 |
| `mcp.json` | MCP があれば必須 | 選んだものだけ | 標準の MCP 設定。使わないプラグインには置かない |
| `agents/<役割>.md` | 任意 | 含める | 共通の Skill が読む役割定義の本文。frontmatter は `name` と `description` だけ |
| `scripts/` | 任意 | 含める | 6 節。`scripts/_shared/` は複製先なので、正本には置かない |
| `references/` | 任意 | 含める | 6 節。`references/host.md` は生成されるので、正本には置かない |
| `THIRD_PARTY_NOTICES.md`・`licenses/` | 第三者の資料があれば必須 | 含める | 出典の台帳とライセンスの本文 |
| `evals/` | 任意 | 含めない | 複数の Skill をまたぐ評価だけ |
| `assets/` | convert-doc だけ | 含める | 新しいプラグインでは使わない（ADR-107） |

ルートの `hooks.json`・`hooks/`・`commands/`・`com.*` のディレクトリは、アダプターが作る。正本には置かない。
列挙していないものを足すときは、ADR を追記し、この表と [validation-rules.md](../checklists/validation-rules.md) を直してから足す。

## 4. Skill の直下（厳格）

| 置いてよいもの | 必須 | 配布物 | 内容 |
|---|---|---|---|
| `SKILL.md` | 必須 | 含める | 4.1 |
| `README.md` | 必須 | 含める | 人向け。実行のときは読まない |
| `references/` | 任意 | 含める | その Skill だけが使う資料 |
| `scripts/` | 任意 | 含める | その Skill だけが使うスクリプト |
| `assets/` | 任意 | 含める | その Skill だけが使う静的な素材 |
| `evals/` | 動作の分岐があれば必須 | 含めない | 評価ケース |

Python の環境を作るスクリプトと `requirements.txt` は、Skill の下に置かない。プラグイン直下の `scripts/setup/` に 1 組だけ置く。スクリプトを共有の正本（`sources/_shared/venv/`）から使うなら、`requirements.txt` だけを置く。
単体試験（`tests/`、`*.test.mjs`、`test_*.py`）は配布しない。導入先の自己診断に使うものだけ、`targets.json` の `bundle` で宣言する。試験だけを置くフォルダなら、フォルダの名前で書ける。

### 4.1 SKILL.md

| 項目 | 決まり |
|---|---|
| 行数 | 200 行まで |
| frontmatter | `name`・`description`・`license`・`compatibility`・`metadata` だけ。ホスト固有の項目は `client-adapters/<対象>/<名前>/skills/<Skill>.json` に置く |
| `name` | ディレクトリ名と一致。1〜64 文字の ASCII の小文字・数字・ハイフン。両端のハイフンと、続くハイフンは不可 |
| `description` | 1〜1024 文字。何を行い、いつ使うかを書く |
| `compatibility` | 同梱スクリプトを使う Skill は、必要なランタイムと最低版を書く。500 文字まで |
| 必須の節 | 責務 / 責務外 / トリガー条件 / 前提 / 実行モード判定 / 実行フロー / 重要な制約 / 参照 |
| 本文 | 全ての配布物で同一。`$ARGUMENTS`・`$0`・`${CLAUDE_`・感嘆符とバッククォートの形を書かない |
| 参照 | 相対リンク。資料は SKILL.md から 1 段まで。それより深い参照は警告になる |

## 5. `client-adapters/<対象>/<名前>/`（厳格）

| ファイル | 対象 | 内容 | 出力先 |
|---|---|---|---|
| `adapter.json` | 全て（必須） | OS、ホストの最低対応版、外部ランタイム、掲載先、表示情報の上書き | manifest、カタログ、README |
| `readme.md` | 全て（必須） | ホスト別の導入手順と制限 | README の差し込み位置 |
| `host.md` | 補足を参照する SKILL.md があれば必須 | ホスト固有の手順 | `references/host.md` |
| `hooks.json`・`run.mjs` | portable 以外 | フックの登録と入口。command は生成器が作る | 対象ごとのフックの場所 |
| `skills/<Skill>.json` | portable 以外 | frontmatter に重ねる項目 | SKILL.md の frontmatter |
| `agents/<役割>.json`・`commands/<名前>.md` | claude-code だけ | 役割定義の付与情報、コマンド | `agents/`、`commands/` |

## 6. `references/` と `scripts/` の中

`references/` は読む資料だけを置く。種別で分ける（`policies/`・`guides/`・`checklists/`・`procedures/`・`architecture/`・`templates/`・`teams/`）。1 ファイルは 200 行を目安とし、300 行を超えたら分ける。分けたら、互いにリンクする。

`scripts/` は業務の単位で分ける（例: `setup/`・`hooks/`・`checks/`）。

| 禁止 | 代わり |
|---|---|
| `references/scripts/`（旧構成の置き場） | `scripts/<業務>/` |
| `scripts/knowledge/`・`scripts/bin/`、拡張子別のフォルダ（`scripts/py/` など） | 業務の名前 |
| 部品でないものを `scripts/lib/` に置くこと | `scripts/<業務>/`。`lib/` は複数の業務が読み込む部品だけ |
| プラグイン直下の `teams/`・`templates/`・`docs/`・`shared/` | `references/` の中 |
| シンボリックリンク、ジャンクション、実行属性を持つファイル | 通常のファイル（mode は 100644） |

## 7. 配布物に置くものと、置かないもの

| 対象 | 入口と固有のファイル | 置かないもの（あれば生成エラー） |
|---|---|---|
| `portable` | `plugin.json`、選んだ `skills/`・`mcp.json` | `extensions`、`com.*` のディレクトリ、`.claude-plugin/`、`.codex-plugin/`、ルートの `hooks.json`、`hooks/`、`commands/` |
| `codex` | `plugin.json`、必要なら `extensions["com.openai"]`、`com.openai/hooks/` | `.codex-plugin/`、`.claude-plugin/`、ルートの `hooks.json`、`hooks/`、`commands/` |
| `copilot` | `plugin.json`、必要なら `com.github.copilot/hooks/` | `.claude-plugin/`、`.codex-plugin/`、ルートの `hooks.json`、`hooks/`、`commands/`（`com.github.copilot/` の下も） |
| `claude-code` | `.claude-plugin/plugin.json`、必要なら `.mcp.json`、`hooks/`、`commands/` | ルートの `plugin.json`、`mcp.json`、`com.*` のディレクトリ、`.codex-plugin/` |

文字コードは UTF-8（BOM なし）、改行は LF。日時と、端末の絶対パスを入れない。生成器の版も入れない（台帳に書く）。
`.ps1` は、Windows PowerShell 5.1 が BOM なしの UTF-8 を正しく読めないため、ASCII だけで書く。
