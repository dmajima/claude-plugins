# 検証ルール（SSOT）

何を、どの道具か人が確かめるかの対応表。作る側の自己検証と、[extension-review](../../skills/extension-review/SKILL.md) のレビューの両方で使う。
決まりの正本は `policies/` にある。ここには確かめ方だけを書き、上限の値や許可リストは写さない。

| 道具 | 見る範囲 | 終わり方 |
|---|---|---|
| `validate`（[生成と検査の手順](../native.md)の 3 節） | 新構成のプラグイン 1 つ。正本・アダプター・組み立てた結果・置いてある配布物・台帳 | 0 合格、1 不合格、2 未検査あり |
| [check.mjs](../../scripts/native/check.mjs) | リポジトリ全体。新構成の全プラグインの `validate`、旧構成のプラグイン、3 つのカタログ、ルートの README、作業領域、基準から変わったファイルの秘密 | 同じ |
| [layout.mjs](../../scripts/native/layout.mjs) | 1 つのディレクトリの配置だけ。渡せるのは `sources/<名前>`・`client-adapters/<対象>/<名前>`・`distributions/<対象>/<名前>`・`plugins/<名前>`。ほか（`core/` やスキル）を渡すと、旧構成として判定する | 0 合格、1 不合格 |
| [run_checks.py](../../skills/extension-review/scripts/checks/run_checks.py)（[動かし方](../../skills/extension-review/references/automated-checks.md)） | 渡した対象の文章・スクリプト・秘密。新旧を置き場で見分ける | 0 は「動いた」だけ。指摘と、見ていないことは結果の JSON にある |
| 人 | 意味・文章・妥当性。機械の指摘が誤検出でないか | 判定と、その根拠 |

`validate` と `check.mjs` が不合格にしたものは、直すまで生成や掲載に進めない。レビューでは High として扱い、下の表で Critical としたものだけを Critical にする。理由コードの意味は、出力に付く。

## 1. 全ての対象に共通

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| frontmatter と設定の JSON を読める | `validate`（`SKILL_FRONTMATTER`・`SOURCE_JSON`）、`run_checks.py` | Critical |
| 秘密（認証情報、秘密鍵、トークン）が無い（[決まり](../../skills/marketplace-publish/references/secret-scan.md)） | `validate`・`check.mjs`（`SECRET_VALUE`）と、`run_checks.py`（ファイル名と内容。配布物の中も見る）。`run_checks.py` だけが挙げた候補は、人が見分ける | Critical |
| 個人の値、社内だけの名前や住所が無い | 記録は `validate`・`check.mjs`（`PERSONAL_DATA`）、ほかは人（`PERSONAL_LIKELY` の報告を手がかりにする） | High |
| 見えない文字と、SKILL.md の本文で Claude Code が置換・実行する形が無い | `validate`（`INVISIBLE_TEXT`・`HOST_EXPANSION`） | Critical |
| 既にあるファイルの文字コードと改行を、壊していない | 人（差分） | Critical |
| 新構成の文字コード・改行・実行属性・リンク・ファイル名 | `validate`（`TEXT_`・`MODE_`・`PATH_` で始まるもの） | High |
| 正本に、Git が無視するファイルが混ざっていない（配布物に入らない） | `validate`（`SOURCE_IGNORED` の警告）。配るつもりのものかは人 | Medium |
| 作業領域に、Git が追跡しているファイルが無い | `check.mjs`（`WORK_` で始まるもの） | High |
| 許可したものだけが、決まった場所にある | 1.1 の表 | High |
| 相対リンクが、配布物の中で解決する | `validate`（`REFERENCE_BROKEN`・`REFERENCE_FORM`） | High |
| 共通の本文に、ホストの変数・設定ディレクトリ・道具の名前が無い（[決まり](../policies/path-portability.md)） | SKILL.md は `validate`（`HOST_SPECIFIC`）と `run_checks.py`。資料は `validate` の報告（`HOST_SPECIFIC_NOTE`）を手がかりに人、スクリプトは人。旧構成は `check.mjs`（`LEGACY_PACKAGE`） | High |
| 端末に固有の絶対パスが無い | `run_checks.py` が候補を挙げ、人が見分ける | High |
| 雛形の波かっこの値が残っていない | `run_checks.py` | High |
| 実行させる処理を、文書に直書きしていない（[決まり](../policies/scripts-policy.md)） | `run_checks.py` | High |
| 利用者の端末にしか無いものを、前提にしていない（[決まり](../policies/self-containment.md)） | 人 | High |
| 説明文の長さ（[決まり](../guides/description-guide.md)） | スキルの上限は `validate`、目安とプラグイン・コマンドは `run_checks.py` | 上限は High、ほかは Medium |
| 指示どうしが矛盾しない。同じ決まりが、違う内容で 2 か所に書かれていない | 人 | High |
| 読み違えにくい言葉で書いてある（[決まり](../policies/ai-readability.md)） | 人 | Medium |
| 変更の経緯を書いていない | 人 | Medium |
| セクション記号（U+00A7）が無い | `run_checks.py` | Medium |
| 資料への参照が、SKILL.md から 1 段で届く | `validate`（`REFERENCE_DEPTH` の警告） | Low |

### 1.1 置いてよいもの

正本は [構造規約](../policies/conventions-structure.md)。検査が使う一覧は [rules.mjs](../../scripts/native/rules.mjs) にあり、置いてよいものを増やすときは、ADR・構造規約・検査の一覧を同じ変更で直す。

| 場所 | 構造規約 | 検査が使う一覧 | 理由コード |
|---|---|---|---|
| `core/` の直下 | 3 節 | `coreEntries`・`coreRequired` | `LAYOUT_ENTRY`・`LAYOUT_REQUIRED` |
| Skill の直下 | 4 節 | `skillEntries`・`skillRequired` | 同じ |
| `client-adapters/<対象>/<名前>/` | 5 節 | `adapterEntries`・`adapterRequired` | 同じ |
| `scripts/` の中と、`references/scripts/` | 6 節 | `forbiddenScriptFolders` | `LAYOUT_SCRIPTS`。後者は `run_checks.py` も「references/scripts の旧配置」として挙げる |
| `distributions/<対象>/<名前>/` | 7 節 | `outputRules` | `LAYOUT_FORBIDDEN`、再生成との差は `OUTPUT_` で始まるもの |
| `references/` の中の、ほかの実行ファイル | 6 節 | — | `run_checks.py` の「references に実行ファイル」 |

分け方や名前が業務に合っているか、1 つの資料に種別が混ざっていないかは、人が見る。

## 2. 種類ごと

### 2.1 スキル

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| `name` とディレクトリ名、frontmatter の項目 | `validate`（`SKILL_NAME`・`SKILL_FIELD`・`SKILL_LICENSE`・`SKILL_COMPATIBILITY`・`SKILL_METADATA`） | High |
| 200 行まで、必須の節 | 行数は `validate`（`SKILL_LINES`）と `run_checks.py`、節は `run_checks.py` | High |
| 制限（直接起動させない、道具の禁止）の宣言と、重ねる項目が合う | `validate`（`RESTRICTION_` で始まるもの） | High |
| 同梱スクリプトを使うのに、`compatibility` が無い、または実際と違う | 有無は `validate`（`SKILL_RUNTIME` の警告）、実際と合うかは人 | High |
| 説明文だけで、正しい場面で選ばれ、違う場面で選ばれない | 人 | High |
| 手順どおりに進めると成果物ができる。止まる条件がある | 人 | High |
| 分岐ごとの評価例がある（[決まり](../guides/eval-guide.md)） | 人 | High |

### 2.2 プラグイン

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| manifest と MCP の定義、固定の場所の種類が、規格に合う | `validate` の「規格」（`MANIFEST_SCHEMA`・`MCP_SCHEMA`・`LOCATION_KIND` など） | Critical |
| MCP の定義が、配布先の形へ変換でき、指す同梱のファイルがある | `validate` の「固有形式」と「意味」（`MCP_` で始まるもの） | High |
| `LICENSE` が標準文と一字一句同じで、年と著作権者がある。`license` が `MIT` | 全文は `run_checks.py`、要点は `validate`（`RELEASE_LICENSE`） | Critical |
| 第三者の資料の台帳と本文がそろう | `validate`（`RELEASE_NOTICES`）。載せ漏れは人 | Critical |
| 名前・版・説明・作者 | `validate`（`RELEASE_FIELD`・`RELEASE_NAME`・`NAME_MISMATCH`） | High |
| 正本とアダプターの設定、配布先の表示の項目 | 書式は `validate`（`TARGETS_SCHEMA`・`INTERFACE_FIELD`・`MANIFEST_FIELD`・`HOST_VERSION`、`ADAPTER_` で始まるもの）。実際と合うかは人 | High |
| 配布先ごとの分類に、漏れと重複が無い | `validate`（`ID_` で始まるもの） | High |
| 必須・任意・未対応の分け方と、未対応の理由が妥当 | 人 | High |
| 配布物が、正本から作り直した結果と同じ | `validate`（`OUTPUT_` で始まるもの、`MAP_CHANGED`） | High |
| 配布物が変わったら、版が上がっている（[決まり](../policies/versioning.md)） | `validate`（`VERSION_NOT_RAISED`・`VERSION_REUSED`）。桁の選び方は人 | High |
| 台帳の書式が正しく、状態が実際の置き場と合う | `validate`（`LEDGER_SCHEMA`・`LEDGER_STATE`） | High |
| 台帳の既存の記録が、書き換えられていない | `validate`（`LEDGER_REWRITTEN`） | Critical |
| 公開範囲の拡大と、実測の前の Copilot CLI への掲載が、台帳の承認待ちにある | `validate`（`SCOPE_UNDECLARED`・`LIMITED_UNDECLARED`）。理由が書かれているかは人 | High |
| 公開範囲が、意図せず減っていない | 人。`validate` は増えたものだけを知らせる | High |
| 依存が、起動に不可欠なものだけで、解決できる（[決まり](../policies/dependencies-policy.md)） | 解決は `check.mjs`（`DEPENDENCY_UNRESOLVED`）、要否は人 | High |
| `references/` の直下のフォルダの索引（[決まり](../policies/claude-md-policy.md)） | `run_checks.py`。`scripts/` の索引は人 | High |
| 外部の Python のライブラリを使うのに、`scripts/setup/` の 1 組が無い | `run_checks.py` | High |
| 必須機能の実測（[数え方](../../skills/marketplace-publish/references/release-conditions.md)の 2.1 節） | `validate`（`EVIDENCE_`・`LIMITED_` で始まるもの）と、台帳の試験の結果。後に回した期限が過ぎていないかは人 | 不合格は Critical、掲載の前に無ければ High |
| 既存の部品を移した場合、元のファイルと利用者の設定が、頼まれた範囲のほか変わっていない | 人（差分） | Critical |

### 2.3 コマンド（Claude Code だけ）

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| Skill と同じ名前が無い | `validate`（`COMMAND_COLLISION`）、旧構成は `run_checks.py` | Critical |
| frontmatter を読め、説明と本文がある | `validate`（`COMMAND_FORM`）、旧構成は `run_checks.py` | Critical |
| 引数を取るのに、`argument-hint` が無い。改行や長さ（[決まり](../policies/argument-policy.md)） | `run_checks.py` | High。長さは Medium |
| 呼び出す Skill が実在し、判定や手順をコマンドに書いていない | 人 | High |
| ほかの配布先にも、同じ入口を担う Skill がある | 人 | Medium |

### 2.4 役割定義

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| 本文の frontmatter が `name`（ファイル名と一致）と `description` だけ | `validate`（`AGENT_FIELD`） | High |
| 重ねる項目が、使えるものだけ | `validate`（`OVERLAY_FIELD`・`OVERLAY_SCHEMA`） | High |
| 必須の節がそろい、評価観点が 3 項目以上ある（[決まり](../policies/conventions-naming.md)の 7 節） | 人 | High |
| 許可する道具が、役割に要るものだけ | 人 | Medium |
| 単体の Codex 用 TOML に、名前・説明・本文がある | `run_checks.py` | High |

### 2.5 チーム

人が見る。人数（リードを含む）・リード・担当ごとの観点・代わりの手段・議論の回数が、[役割の分担](../guides/agent-utilization.md) の 5 節と 6 節に合うこと。

### 2.6 フック

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| イベント・登録の形・起動の行・失敗したときの扱い・重複 | `validate`（`HOOK_EVENT`・`HOOK_HANDLER`）、旧構成は `check.mjs` と `run_checks.py` | High |
| 定義・登録・分類・必要なファイルがそろい、入口が全ての機能を読み込む | `validate`（`FEATURES_SCHEMA`・`HOOKS_SCHEMA`・`SHARED_MISSING`・`HOOK_PORTABLE`、`FEATURE_` で始まるもの、`HOOK_ENTRY` の警告） | High |
| 1 回の操作で、同じ判定が 2 回動かない | 同じ対象の重なりは `validate`（`HOOK_HANDLER`）、決められないものは `HOOK_OVERLAP` の警告を人が見る | High |
| 守りを、拒否を保証できない配布先に出していない。出さない配布先の補足に、保護が無いと書いてある | `validate`（`GUARD_UNSUPPORTED`・`HOST_NOTES`） | Critical |
| 守る対象を表す目印と制御記録が、開いたリポジトリの外にある | 人 | Critical |
| プラグインのフックが、開いたリポジトリの中のファイルを実行しない | 人 | Critical |
| 種類が目的に合い、助言が許可・拒否・継続を求めない | 人 | High |
| モデル宛の文面が、固定文・理由コード・件数・Skill の名前だけ（ADR-104） | 人 | High |
| 入力の文字列を、シェルで評価しない | 人 | Critical |
| 開いたリポジトリに置かれた、偽の実行ファイルを起こさない | 人と実測 | Critical |
| 通知が宛先に届く。守りが、掲載の条件を満たす | 実測。台帳の試験の結果 | High |
| Claude Code の設定ファイルに足した場合、既にある項目を壊していない | 人（差分） | Critical |

### 2.7 README

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| 差し込み位置、確かめた版の混入 | `validate`（`README_MARKER`・`VERIFIED_VERSION`） | High |
| 「未実測」のような、実機で試した結果に当たる記述が、配布物に無い（未対応の機能の理由と、生成器が書く「macOS は対象外」の注記を除く） | 人 | High |
| 「ライセンス」の節と `LICENSE` へのリンク | `run_checks.py` | High |
| 別のカタログへの依存があるとき、登録・自動更新・個別の導入の 3 つがある | `run_checks.py`（Claude Code 版の配布物で見る） | High |
| 配布先ごとの導入手順、要る操作、使えない機能（[決まり](../policies/readme-policy.md)） | 人 | High |
| 人向けで、実行のときは読まれないことの明記 | 人 | High |
| 必須の節の順番 | 人 | Medium |

### 2.8 カタログとルートの README

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| 3 つのカタログの参照先が、プラグインの状態と配布先に合う。標準版が載っていない | `check.mjs`（`CATALOG_SOURCE`） | Critical |
| 書式、名前の重なり、版を書いていないこと、正本との食い違い | `check.mjs`（`CATALOG_FORM`） | High |
| 一覧があり、件数と名前がカタログと合う | `check.mjs`（`CATALOG_README`） | Critical |
| 一覧の版と導入のコマンド、対応する版の表 | `check.mjs`（`CATALOG_README`・`CATALOG_SUPPORT`） | High |
| Claude Code の自動更新の例、別のカタログへの依存の許可 | `run_checks.py` | High |
| 追加方法、制限、告知が、配布先ごとに書かれている | 人 | High |
| ほかのプラグインとの機能の重なり | 人 | High |

## 3. 旧構成だけの決まり（`plugins/<名前>/`）

正本が無いので `validate` は使えない。[layout.mjs](../../scripts/native/layout.mjs) に対象のディレクトリを渡し、全体は `check.mjs` で見る。新構成の置き場を求めない。

| 確かめること | 見るもの | 重大度 |
|---|---|---|
| プラグインの直下は `.claude-plugin/`・`.codex-plugin/`・`adapters/`・`commands/`・`skills/`・`agents/`・`hooks/`・`mcp/`・`references/`・`assets/`・`evals/`・`README.md`・`LICENSE` だけ | `layout.mjs` | High |
| Skill の直下は `SKILL.md`・`README.md`・`references/`・`agents/`・`evals/`・`assets/` だけ | `layout.mjs` | High |
| スクリプトは `references/scripts/<業務>/`。直下と Skill 直下の `scripts/` は使わない。`knowledge/`・`lib/`・`bin/`・拡張子別のフォルダも使わない | `run_checks.py`・`layout.mjs` | High |
| Python の環境は、プラグイン直下の `references/scripts/setup/` に 1 組。Skill の下に置かない | `run_checks.py` | High |
| ルートに `plugin.json` が無い。ある方の manifest の名前・版・ライセンスが同じ | `check.mjs`（`LEGACY_PACKAGE`） | Critical |
| フックは `adapters/` の専用の設定を manifest で明示し、`references/scripts/hooks/` の `.sh` を、決まった 3 つの形で起こす（ADR-034・035） | `check.mjs`（`LEGACY_PACKAGE`）・`run_checks.py` | High |
| プラグインの中を変える全てのコミットで、版が上がっている | `run_checks.py`（コミットごと）、`check.mjs`（基準との差。`LEGACY_VERSION`） | High |
| Codex の manifest とカタログに、Claude Code だけの依存の宣言が無い | `check.mjs`・`run_checks.py` | High |
| スキルの説明文は 300 文字まで。例外の注記があれば 700 文字まで | `run_checks.py` | High |
| 索引に「目的」「ファイル一覧」「利用ルール」の節がある | `run_checks.py` | High |
| 取り込み済みで凍結しているものが、変わっていない | 新構成の側の `validate`（`FROZEN_CHANGED`） | High |

## 4. 重大度と、その後

| 重大度 | 扱い |
|---|---|
| Critical | 直すまで、次の工程に進めない |
| High | 直すことを勧める。直さずに進めるには、利用者の明示の承認が要る |
| Medium | 記録し、直すかどうかを利用者に任せる |
| Low | 改善の案として伝える |

## 5. 未検査の扱い

終了コード 2、動かせなかった検査、組み立ての前で止まった `validate` のほかの区分、`run_checks.py` の `not_checked` は、合格に数えない。何を、なぜ確かめられなかったかと、確かめる方法を書く。形の検査に合格しても、導入・発火・通知の到達を確かめたことにはならない。

## 6. 自動で直してよいもの

直し方が 1 つに決まるものだけ。セクション記号の置き換えと、置き換え先が明らかなパスに限る。構造、説明文、秘密、文字コード、値の決まっていない波かっこは、人が決める。`distributions/` は直さず、正本を直して作り直す。
