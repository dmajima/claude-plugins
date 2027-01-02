# 設定・台帳・共通処理の取り決め

書式の正本は Schema（`sources/extension-toolkit/core/scripts/native/schemas/toolkit/`）で、ここには考え方と一覧だけを書く。どの設定にも `formatVersion`（今は 1）があり、知らない版と未知のキーは不合格にする。

## 1. 設定ファイル

| ファイル | Schema | 決めること |
|---|---|---|
| `sources/<名前>/targets.json` | `targets` | 公開する Skill・MCP・機能、共有スクリプト（`shared`）、制限（`restrictions`）、依存、同梱の指定（`bundle`）、配布先ごとの必須・任意・未対応（理由つき） |
| `sources/<名前>/core/features.json` | `features` | 機能ごとの種類（`advice`・`context`・`guard`・`lifecycle`）、共通処理、要るファイル、守りの目印 |
| `client-adapters/<対象>/<名前>/adapter.json` | `adapter` | OS、ホストの最低対応版と面、ランタイム、掲載先、表示の上書き、manifest への追加 |
| `client-adapters/<対象>/<名前>/hooks.json` | `hooks` | 機能ごとの登録（イベント・matcher・時間切れ）。command・shell・失敗のときの扱いは、生成器が決める |
| `client-adapters/<対象>/<名前>/skills/<Skill>.json`・`agents/<役割>.json` | `overlay` | frontmatter に重ねる項目 |
| `docs/releases/<名前>.json` | `ledger` | 台帳 |

### 1.1 制限の種類

| 種類 | 意味 | Claude Code | Copilot CLI | Codex・標準版 |
|---|---|---|---|---|
| `internal` | 利用者が直接起動できない | `user-invocable: false` | `user-invocable: false` | 表せない |
| `manual` | モデルが自分では起動しない | `disable-model-invocation: true` | `disable-model-invocation: true` | 表せない |
| `deny-tools` | 使えない道具を決める | `disallowed-tools` | 表せない | 表せない |

表せない配布先では、その Skill を未対応にする。宣言が無いのに制限が書いてある場合と、宣言があるのに制限を重ねない場合は、どちらも生成エラーになる。

## 2. 台帳

追記だけのイベントの列。状態は、先頭から畳んで求める（[ADR 0004](../adr/0004-ledger.md)）。

| 種類 | 書く操作 | 主な内容 |
|---|---|---|
| `created` | `record` | 新構成で新しく作った |
| `imported` | `import` | 取り込み元の main のコミット・tree SHA・版、凍結した旧構成の要約値 |
| `switched` | `switch` | 版、カタログごとの参照先、撤去した旧構成、配布物の tree SHA |
| `withdrawn` | `withdraw` | 取り下げか差し替えか、カタログ、理由、配布物の tree SHA。差し替えなら、新しい版、戻し先のコミット、そのときの配布物のうち作り直して同じになったものの tree SHA（`basis`）、後から行う実測の期限 |
| `release` | `record` | 版ごとの、配布先の tree SHA・要約値・件数・容量、正本のコミット、依存、生成器の要約値と Node.js の版 |
| `pending` | `record` | 承認待ちの項目と理由。制限付き承認では、影響と代わりの手順 |
| `approved` | `record` | 承認した項目の番号と、マージの記録 |
| `listed` | `record` | カタログごとの掲載の結果 |
| `test` | `record` | 試した版と配布物の tree SHA。試験 ID・段・対象・配布先・機能・ホスト・版・面・OS・導入経路ごとの判定、観測したこと、証跡と保存期間、実際のモデルで確かめたか（`proof`） |
| `exception` | `record` | 例外の理由、先に掲載した版、実測の期限、凍結した旧構成の新しい要約値。実測を後に回せるのは、公開の枝のカタログに載っている配布先の、その内容だけ |
| `correction` | `record` | 前の記録の訂正。訂正した記録は、無かったものとして数える。ファイルを変えた操作（`imported`・`switched`・`withdrawn`）の記録は、訂正できない |

要約値（`digest`）は、ファイルごとの `<内容の SHA-256> 100644 <パス>` の行を、パスのバイト順に並べたものの SHA-256。パスは、プラグインか配布物のルートからの相対。凍結した旧構成（`frozen`）では、Git に入っている内容から求めるので、作業ツリーの改行の設定に左右されない。tree SHA は、同じ内容を Git に入れたときの値で、手元の配布物からも求められる。

判定の区分は `pass`（実測合格）・`limited`（制限付き承認）・`unsupported`（未対応）・`not-run`（未実施）・`fail`（不合格）・`not-applicable`（対象外）。`pass` には観測したこと、ほかには理由が要る。`fail` は、段を問わず掲載を止める。機能を書かなければ配布先の全体に、配布先も書かなければ全ての配布先にかかる。

## 3. 生成器と検査器の終了コード

| コード | 意味 |
|---|---|
| 0 | 合格。書く操作では、プレビューか適用が済んだ |
| 1 | 不合格、または失敗。書く操作は、全て書くか、何も書かないかのどちらかで、1 のときは何も書いていない。例外は 2 つ。適用の途中で失敗し、ほかの人が直したファイルを戻せないとき（そのファイルの名前と、前の内容の場所を示す）と、`recover` が、そのファイルを残してほかを戻したとき |
| 2 | 未検査あり（比較の基準が取れない）。CI では失敗として扱う |

`--json` を付けると、理由コードつきの JSON を 1 行で返す。

## 4. 生成器と検査器の理由コード

| コード | 区分 | 重さ | 意味 |
|---|---|---|---|
| `MANIFEST_SCHEMA` | 規格 | 不合格 | manifest が Agent Plugins v1.0.0 の Schema に合わない |
| `LOCATION_KIND` | 規格 | 不合格 | 固定の場所の種類が違う（skills はディレクトリ、plugin.json と mcp.json は通常のファイル） |
| `MCP_SCHEMA` | 規格 | 不合格 | mcp.json が Agent Plugins v1.0.0 の Schema に合わない |
| `MCP_URL` | 規格 | 不合格 | リモートの URL が規格に合わない（絶対の HTTP(S)、ユーザー情報とフラグメントなし、HTTP はループバックだけ） |
| `MCP_CWD` | 規格 | 不合格 | cwd が、基準のディレクトリ（プラグインのルートかデータ領域）の外に出る |
| `MCP_HEADERS` | 規格 | 不合格 | ヘッダーの名前が大小文字を除いて重なっているか、書式に合わない |
| `SKILL_FRONTMATTER` | 規格 | 不合格 | SKILL.md の frontmatter を読めない |
| `SKILL_NAME` | 規格 | 不合格 | Skill の name が書式に合わないか、ディレクトリ名と違う |
| `SKILL_DESCRIPTION` | 規格 | 不合格 | Skill の description が 1〜1024 文字の文字列でない |
| `SKILL_LICENSE` | 規格 | 不合格 | Skill の license が文字列でない |
| `SKILL_COMPATIBILITY` | 規格 | 不合格 | Skill の compatibility が 1〜500 文字の文字列でない |
| `SKILL_METADATA` | 規格 | 不合格 | Skill の metadata が文字列どうしの対応でない |
| `RELEASE_FIELD` | リリース条件 | 不合格 | リリースに要る項目（版・説明・作者名・ライセンス）が無い |
| `RELEASE_NAME` | リリース条件 | 不合格 | 名前が、このマーケットプレイスの書式（英小文字で始まる kebab-case、Windows の予約名でない）に合わない |
| `RELEASE_LICENSE` | リリース条件 | 不合格 | ライセンスが MIT でないか、LICENSE の本文・著作権の行が正しくない |
| `RELEASE_NOTICES` | リリース条件 | 不合格 | 第三者の資料の出典台帳と、ライセンスの本文がそろっていない |
| `LAYOUT_ENTRY` | 配置 | 不合格 | 許可していないファイルかディレクトリがある |
| `LAYOUT_REQUIRED` | 配置 | 不合格 | 必須のファイルが無い |
| `LAYOUT_FORBIDDEN` | 配置 | 不合格 | その配布先に置かないものが混ざっている |
| `LAYOUT_SCRIPTS` | 配置 | 不合格 | スクリプトの置き場が決まりに合わない |
| `PATH_LINK` | 配置 | 不合格 | シンボリックリンクかジャンクションがある |
| `PATH_NAME` | 配置 | 不合格 | どれかの OS で使えない名前がある |
| `PATH_CASE` | 配置 | 不合格 | 大小文字だけが違うパスがある |
| `PATH_DUPLICATE` | 配置 | 不合格 | 同じ出力先に 2 つ以上のファイルが向いている |
| `MODE_EXECUTABLE` | 配置 | 不合格 | 実行属性を持つファイルがある |
| `SOURCE_IGNORED` | 配置 | 警告 | Git が無視するファイルが、正本の中にある。きれいに取り出した先には無いので、配布物に入れない |
| `TEXT_ENCODING` | 配置 | 不合格 | UTF-8 の文字のファイルとして読めない |
| `TEXT_BOM` | 配置 | 不合格 | BOM が付いている |
| `TEXT_NEWLINE` | 配置 | 不合格 | 改行が LF でない。Git の設定（core.autocrlf）で変わったなら、.gitattributes に「* text=auto eol=lf」を書いて、取り出し直す |
| `TEXT_ASCII` | 配置 | 不合格 | .ps1 に ASCII でない文字がある |
| `SOURCE_JSON` | 意味 | 不合格 | JSON として読めない |
| `TARGETS_SCHEMA` | 意味 | 不合格 | targets.json が Schema に合わない |
| `FEATURES_SCHEMA` | 意味 | 不合格 | features.json が Schema に合わない |
| `ADAPTER_SCHEMA` | 意味 | 不合格 | adapter.json が Schema に合わない |
| `HOOKS_SCHEMA` | 意味 | 不合格 | アダプターの hooks.json が Schema に合わない |
| `OVERLAY_SCHEMA` | 意味 | 不合格 | frontmatter に重ねる項目が Schema に合わない |
| `NAME_MISMATCH` | 意味 | 不合格 | targets.json・plugin.json・カタログ・ディレクトリの名前が一致しない |
| `ADAPTER_MISSING` | 意味 | 不合格 | 対象のアダプターが無いか、対象の指定が違う |
| `ID_UNCLASSIFIED` | 意味 | 不合格 | 許可一覧の項目が、必須・任意・未対応のどれにも分類されていない |
| `ID_DUPLICATED` | 意味 | 不合格 | 同じ項目が 2 つ以上に分類されている |
| `ID_UNKNOWN` | 意味 | 不合格 | 許可一覧に無い項目を分類している |
| `ADAPTER_UNUSED` | 意味 | 警告 | targets.json に無い配布先のアダプターが残っている。使わないなら消す |
| `OUTPUT_INCOMPLETE` | 意味 | 不合格 | 有効にした機能に要るファイルが、組み立てた配布物に入らない |
| `SKILL_FIELD` | 意味 | 不合格 | 正本の frontmatter に、共通でない項目がある。ホスト固有の項目はアダプターに置く |
| `AGENT_FIELD` | 意味 | 不合格 | 役割定義の frontmatter が、name（ファイル名と一致）と description だけでない |
| `SKILL_MISSING` | 意味 | 不合格 | 許可した Skill の実体が無い |
| `SKILL_UNLISTED` | 意味 | 報告 | 正本にあるが、許可一覧に無い Skill。出力しない |
| `SKILL_RUNTIME` | 意味 | 警告 | 同梱スクリプトを使う Skill なのに、必要なランタイムが compatibility に書かれていない |
| `SKILL_LINES` | 意味 | 不合格 | SKILL.md が 200 行を超えている |
| `MCP_FILE` | 意味 | 不合格 | MCP サーバーの定義が指す同梱ファイルが、配布物に無い |
| `MCP_MISSING` | 意味 | 不合格 | 許可した MCP サーバーの定義が無い |
| `MCP_UNLISTED` | 意味 | 報告 | 正本にあるが、許可一覧に無い MCP サーバー。出力しない |
| `FEATURE_UNDEFINED` | 意味 | 不合格 | 許可した固有機能の定義が features.json に無い |
| `FEATURE_FILE` | 意味 | 不合格 | 固有機能に要るファイルが無い |
| `FEATURE_UNREGISTERED` | 意味 | 不合格 | 出力する固有機能の登録が、アダプターの hooks.json に無い |
| `FEATURE_UNEXPECTED` | 意味 | 不合格 | アダプターの hooks.json に、定義か許可の無い機能の登録がある |
| `FEATURE_UNLISTED` | 意味 | 報告 | features.json にあるが、許可一覧に無い固有機能。出力しない |
| `SHARED_MISSING` | 意味 | 不合格 | 共有スクリプトの正本が無いか、targets.json の shared に指定が無い |
| `RESTRICTION_UNEXPRESSED` | 意味 | 不合格 | 制限の宣言があるのに、制限を重ねずに出力しようとしている |
| `RESTRICTION_UNDECLARED` | 意味 | 不合格 | アダプターに制限の指定があるのに、restrictions に宣言が無い |
| `REFERENCE_BROKEN` | 意味 | 不合格 | リンク先が配布物の中に無い |
| `REFERENCE_FORM` | 意味 | 不合格 | 相対でないリンクか、配布物の外を指すリンク |
| `REFERENCE_DEPTH` | 意味 | 警告 | SKILL.md から 2 段以上先の資料への参照 |
| `HOST_SPECIFIC` | 意味 | 不合格 | SKILL.md の本文に、特定のホストの変数・道具・設定の場所がある。references/host.md に分ける |
| `HOST_SPECIFIC_NOTE` | 意味 | 報告 | 同梱資料に、特定のホストの変数・道具・設定の場所がある（表記の説明なら問題ない） |
| `HOST_NOTES` | 意味 | 不合格 | 補足（references/host.md）が要るのに無いか、守りが無いことが書かれていない |
| `README_MARKER` | 意味 | 不合格 | README の差し込み位置が無いか、2 つ以上ある |
| `COMMAND_COLLISION` | 意味 | 不合格 | コマンドと Skill の名前が重なっている |
| `BUNDLE_INVALID` | 意味 | 不合格 | bundle の指定が正しくない |
| `HOST_VERSION` | 意味 | 不合格 | ホストの最低対応版が、生成するものに要る下限より低いか、プラグインの間でそろっていない |
| `DEPENDENCY_UNRESOLVED` | 意味 | 不合格 | 依存するプラグインが同じカタログに無い |
| `VERIFIED_VERSION` | 意味 | 不合格 | 「動作を確認した版」が配布物に入っている。台帳に書き、ルートの README にだけ出す |
| `INTERFACE_FIELD` | 固有形式 | 不合格 | Codex の interface に、導出される項目がそろっていない |
| `HOOK_PORTABLE` | 固有形式 | 不合格 | 標準版は固有機能を持たない。未対応（unsupported）に分類する |
| `HOOK_EVENT` | 固有形式 | 不合格 | そのホストに無いイベント |
| `HOOK_ENTRY` | 固有形式 | 警告 | フックの入口（run.mjs）に、登録した機能の ID が無い。守りなら、いつも止まる |
| `HOOK_LIMIT` | 固有形式 | 警告 | フックの入口が自分で終える上限が、登録した打ち切りの秒数以上になっている。ホストに打ち切られて、理由が残らない |
| `HOOK_OVERLAP` | 固有形式 | 警告 | 同じ機能の 2 つの matcher が重なるかを、機械では決められない。重なると、同じ判定が 2 回出る |
| `HOOK_HANDLER` | 固有形式 | 不合格 | フックの登録の形が正しくないか、生成器が決める項目を書いている |
| `GUARD_UNSUPPORTED` | 固有形式 | 不合格 | 拒否を保証できない配布先に、守りを出力しようとしている |
| `COMMAND_FORM` | 固有形式 | 不合格 | コマンドの説明（description）か本文が無いか、frontmatter を読めない |
| `OVERLAY_FIELD` | 固有形式 | 不合格 | そのホストが持たない frontmatter の項目 |
| `MANIFEST_FIELD` | 固有形式 | 不合格 | manifest の追加項目に、生成器が決める項目か、置けない項目がある |
| `EXTENSION_IGNORED` | 固有形式 | 警告 | core/plugin.json の extensions は、配布物に出ない。ホストの項目は、そのアダプターの adapter.json に書く |
| `MCP_SSE` | 固有形式 | 不合格 | sse は、対象の対応を実測で確かめるまで使わない |
| `MCP_COMMAND` | 固有形式 | 不合格 | 同梱の実行ファイル（./ で始まる command）は使わない |
| `MCP_CLAUDE_CWD` | 固有形式 | 不合格 | Claude Code 版では、既定と違う cwd を使わない |
| `MCP_CLAUDE_VARIABLE` | 固有形式 | 不合格 | Claude Code が環境変数として展開する ${…} がある（引数・環境変数では 2 変数以外、URL とヘッダーでは全て） |
| `MCP_NOT_EXPANDED` | 固有形式 | 警告 | URL とヘッダーの ${…} は、規格では展開されず、文字のまま送られる |
| `INVISIBLE_TEXT` | 安全 | 不合格 | 見えない文字（双方向の制御、ゼロ幅など）がある |
| `HOST_EXPANSION` | 安全 | 不合格 | SKILL.md の本文に、Claude Code が置換・実行する形がある |
| `HOST_EXPANSION_NOTE` | 安全 | 報告 | 同梱資料に、Claude Code の置換・実行の形がある（説明なら問題ない） |
| `SECRET_VALUE` | 安全 | 不合格 | 秘密値の形をした文字列がある（値は表示しない） |
| `SECRET_UNCHECKED` | 安全 | 未検査 | 大きすぎるか、見つかる数が多すぎるので、秘密値の有無を全部は確かめていない |
| `PERSONAL_DATA` | 安全 | 不合格 | 証跡に、個人の値（利用者のホームのパスか、メールアドレス）がある |
| `PERSONAL_LIKELY` | 安全 | 報告 | 個人の値かもしれない文字列がある。人が確かめる |
| `OUTPUT_ABSENT` | 生成差分 | 不合格 | 配布物が生成されていない |
| `OUTPUT_MISSING` | 生成差分 | 不合格 | 再生成すると出るファイルが、配布物に無い |
| `OUTPUT_STALE` | 生成差分 | 不合格 | 再生成すると消えるファイルが、配布物に残っている |
| `OUTPUT_CHANGED` | 生成差分 | 不合格 | 配布物の内容が、再生成した結果と違う（手で直したか、生成し直していない） |
| `OUTPUT_MODE` | 生成差分 | 不合格 | 配布物の mode が 100644 でない |
| `MAP_CHANGED` | 生成差分 | 不合格 | 対応表が、再生成した結果と違う |
| `BASE_UNAVAILABLE` | 版 | 未検査 | 比較の基準を取得できないので、版の変化を確かめていない |
| `VERSION_NOT_RAISED` | 版 | 不合格 | 配布物が変わったのに、版が上がっていない |
| `VERSION_REUSED` | 版 | 不合格 | 一度使った版の番号を、違う内容で使っている |
| `SCOPE_UNCHECKED` | 公開範囲 | 未検査 | 比較の基準を取得できないので、公開範囲の変化を確かめていない |
| `SCOPE_UNDECLARED` | 公開範囲 | 不合格 | 公開範囲の拡大が、台帳の承認待ちに書かれていない |
| `SCOPE_GROWN` | 公開範囲 | 報告 | 公開範囲の拡大（台帳の承認待ちに記載あり） |
| `EVIDENCE_PENDING` | 証跡 | 報告 | 実測合格の記録が無い（掲載の前に要る） |
| `EVIDENCE_REQUIRED` | 証跡 | 不合格 | 掲載する配布物に、同じ内容での実測合格の記録が無い組み合わせがある |
| `EVIDENCE_DEFERRED` | 証跡 | 警告 | 緊急の差し替えか例外として、実測を後に回している |
| `LIMITED_UNDECLARED` | 証跡 | 不合格 | 実測の前に掲載する機能の、影響と代わりの手順が、承認待ちに書かれていない |
| `LIMITED_FAILED` | 証跡 | 警告 | 実測で不合格になった機能を掲載している。機能を外すか、掲載を取り下げる |
| `EVIDENCE_FAILED` | 証跡 | 不合格 | 不合格の記録がある |
| `LEDGER_MISSING` | 台帳 | 報告 | 台帳が無い |
| `LEDGER_SCHEMA` | 台帳 | 不合格 | 台帳が Schema に合わないか、番号が続いていない |
| `LEDGER_UNCHECKED` | 台帳 | 未検査 | 比較の基準を取得できないので、台帳が追記だけであることを確かめていない |
| `LEDGER_REWRITTEN` | 台帳 | 不合格 | 台帳の既存の記録が書き換えられている |
| `LEDGER_STATE` | 台帳 | 不合格 | 台帳の状態と、実際の配置が合わない |
| `FROZEN_CHANGED` | 台帳 | 不合格 | 凍結した旧構成が変わっている。import で取り込み直す |
| `CATALOG_FORM` | カタログ | 不合格 | カタログの書式か、項目が正しくない |
| `CATALOG_SOURCE` | カタログ | 不合格 | カタログの参照先が、そのプラグインの状態と配布先に合わない |
| `CATALOG_README` | カタログ | 不合格 | カタログと、ルートの README の表が合わない |
| `CATALOG_SUPPORT` | カタログ | 不合格 | ルートの README の、対応する版と制限の表が古い。sync-readme で直す |
| `LEGACY_PACKAGE` | 旧構成 | 不合格 | 旧構成のプラグインが、旧構成の決まりに合わない |
| `LEGACY_VERSION` | 旧構成 | 不合格 | 旧構成のプラグインの版が上がっていないか、確認していない削除がある |
| `WORK_TRACKED` | 作業領域 | 不合格 | 作業領域（.agent/.local/ か、除外した .agent/）に、追跡済みのファイルがある |
| `WORK_IGNORED` | 作業領域 | 不合格 | 管理対象の .agent/ のファイルが、除外の設定に入っている |
| `WORK_UNIGNORED` | 作業領域 | 警告 | .agent/.local/ が Git の除外の設定に入っていない |

### 4.1 操作が止まった理由

操作が、検査の指摘でなく失敗で終わると、`--json` の `reason` に次の値が入る。上の表の `WORK_TRACKED` と `LEDGER_SCHEMA` が入ることもある。

| 値 | 意味 |
|---|---|
| `LOCKED` | ほかの操作が動いているか、前の操作が途中で終わっている |
| `JOURNAL_PENDING` | 前の操作が途中で終わり、変更の一覧が残っている。recover で戻す |
| `JOURNAL_INVALID` | 変更の一覧か、控えの内容が正しくない。何も戻していない |
| `PLAN_CONFLICT` | 計画した後に、書く先のファイルが変わった。自分の変更は戻してある |
| `UNCOMMITTED` | 消すか上書きする場所に、コミットしていない内容がある |
| `IMPORT_CONFLICT` | 旧構成と新構成の両方で変わり、合わせられないファイルがある |
| `GIT_FAILED` | git が動かないか、失敗した |
| `GIT_UNREADABLE` | コミットの中の内容を読めない（一部だけを取得した複製など） |
| `GIT_CONFIG_UNSAFE` | 開いたリポジトリの Git の設定に、打ち消せない変換の命令がある |
| `FAILED` | そのほかの失敗。理由は message に書く |

## 5. ランチャー

引数は `<種類> <入口の絶対パス> <機能 ID> <イベント>`。起こし方と限界は [ADR-105](../../sources/extension-toolkit/core/references/architecture/decisions-101-108.md)、実測は [互換表](compatibility.md)。

| 項目 | 決まり |
|---|---|
| 種類 | `advice`・`context`・`lifecycle`・`guard` |
| イベント | 登録したイベントの名前（`PreToolUse` など。Copilot CLI では、そのホストの綴り）。目印の組を選ぶのと、利用者に知らせるかを決めるのに使う |
| 一覧（`launch.txt`） | 入口と同じフォルダに、生成器が書く。1 行目が `plugin <プラグインの名前>`、続いて目印ごとに `marker <機能 ID> <イベント> <目印>`、最後の行が `end`。無いか、途中で切れているか、この形と違えば使わない（目印が無いものとして、いつも入口を起こす） |
| 目印 | ホームからの相対。`.agent/.local/plugins/<名前>/…` か、旧配置の `.claude/.local/plugins/<名前>/…`。名前は、そのプラグインのもの。`features.json` と `add-hook --marker` には、その領域（`…/<名前>/`）からの相対で書き、生成器がこの形に直して一覧に書く。階層の中の `*` だけを展開する。末尾に `/` を付けない。一覧に、その機能とイベントの目印があって、端末に 1 つも無ければ、`node` を起こさずに 0 で終える |
| 終了コード | 0 = 通す、2 = 守りが止める。ほかは使わない |
| 入口の終了コード | 守りは、通すときに 90、止めるときに 2 で終える。守りの 0 は、判定せずに終わったものとみなす（中身の無いファイルは 0 で終わる）。ほかの種類は 0 で終える。91 は、入口が使う部品を読み込めなかったとき（標準出力に何も書かずに終える）。`entry.mjs` の `serve` を使えば、このとおりになる |
| 入口の起こし方 | `node --single-threaded <入口> <種類> <機能 ID>`。V8 の裏のスレッドを使わせず、終わるときに固まらないようにする。この引数を知らない版（9 で終わる）では、付けずに起こし直す |
| 書式 | 標準エラー出力に書く。守りは `[<プラグインの名前>:<機能 ID>] blocked: <理由コード> <直し方>`。ほかの種類は `[…] not checked: <理由コード>`（誰にも見えないので、直し方を付けない）。一覧を使えなければ、名前を省く |
| 直し方の文 | `reasons.txt`。1 行に 1 つ、`<理由コード> <文>`。ランチャーと `entry.mjs` が読む。決まった文だけで、場所や値を入れない。守りの止めた文はモデルにも届くので、命令の形にせず、だれが何をすると直るかを、事実として書く |
| 利用者への知らせ | 守りのほかで、入口を起こせないとき（部品を読み込めないときを含む）は、`SessionStart` に限って、標準出力に `{"systemMessage": "[<名前>:<機能 ID>] フックが動いていません（<理由コード>）。<直し方>"}` を書く。Node.js が古いことと、機能が読み込むファイルが無いことは、入口の部品（`serve`）が同じ文を書く（機能が自分で作る文より優先する）。ほかのイベントでは、入力や道具の呼び出し、応答のたびに同じ文が出るので書かない。`Stop` では、この 2 つの理由のときに、機能が自分で作る文も書かない。始まりに用の無いプラグイン（extension-toolkit）は、ほかの機能の処理を読み込めることだけを確かめる機能（`start-check`）を、始まりに登録する。入口が途中で失敗したときも、入口の出力と混ざるので書かない |
| 入口へ渡す変数 | `LAUNCH_ORIGINAL_PATH` は、絞る前の PATH を 1 行に 1 項目で書いたもの（`entry.mjs` の `originalPath` で読む）。`LAUNCH_LABEL` は `<プラグインの名前>:<機能 ID>`、`LAUNCH_EVENT` はイベント。`LAUNCH_` で始まる変数は、ホストや開いたリポジトリが渡したものを外してから入れる |
| 除く範囲 | 開いた場所と、その上の Git のルート。その中にある実行ファイルは使わない。ただし、利用者のホームそのものは範囲に入れない（ホームに入れた Node.js を、ホームを開いたときや、ホームを Git で管理しているときにも使えるようにする） |

守りは、理由コードのどれでも 2 で終える。ほかの種類は 0 で終え、理由を残す。

| 理由コード | 書くもの | 意味 |
|---|---|---|
| `KIND_UNKNOWN` | ランチャー | 知らない種類。守りかもしれないので、2 で終える |
| `HOME_UNKNOWN` | ランチャー | 目印を渡されたのに、アカウントのホームを求められない（コンテナを、OS に記録の無い利用者番号で動かしたときなど）。目印があるかを確かめられないので、守りは、目印の有無によらず止める |
| `MARKER_UNREADABLE` | ランチャー | 目印のある場所を見られない |
| `DIRECTORY_UNKNOWN` | ランチャー | 作業ディレクトリを求められず、偽の実行ファイルを見分けられない |
| `NODE_MISSING` | ランチャー | 使ってよい場所に `node` が無い。見つかった `node` を起こせない |
| `ENTRY_INVALID`・`ENTRY_MISSING` | ランチャー | 入口が絶対パスでない・無い |
| `LAUNCHER_INVALID`・`LAUNCHER_FAILED` | ランチャー | ランチャーの場所へ移れない（bash 版）・途中で失敗した（PowerShell 版） |
| `ENTRY_FAILED` | ランチャーと入口 | 入口が、決まりに無い値で終わった（後ろに、その値を書く。守りでは 0 を含む）。入口の中で例外が起きた |
| `ENTRY_LOAD` | ランチャーと入口 | 入口が使う部品を読み込めない。機能が読み込むファイルが無い |
| `NODE_TOO_OLD` | 入口とランチャー | Node.js が 24 より古い（後ろに、見つかった版を書く）。入口の書き方を読めないほど古い版は、入口が動く前に終わるので、ランチャーが `node --version` で確かめる |
| `INPUT_INVALID`・`INPUT_TOO_LARGE` | 入口 | 入力が JSON の object でない・32 MiB を超える |
| `TIME_LIMIT` | 入口 | 登録した打ち切りの 3 秒前（最短で 1 秒。機能ごと）までに終わらない。同期の処理で止まっても、別のスレッドの見張りが終える |
| `RESULT_INVALID` | 入口 | 機能が、決まった形でない結果を返した |
| `CHECK_FAILED` | 機能 | 機能の処理の、ほかのどれでもない失敗（6.4 節）。機能ごとのコードのうち、これだけは、決まった直し方の文がある |

入口の失敗は、助言では、宛先の経路でも「未検査」と理由コードを知らせる。雛形の入口は、入力を読めて、イベントが分かるときだけ知らせる。

ランチャーでは変えられないこと:

- Windows の bash からは、子の終了コードの下位 8 ビットしか見えない。`serve` を使う入口は、上の決まりのほかの値で終わらない
- 登録（`hooks.json`）か、ランチャーのファイル（`launch.sh`・`launch.ps1`）が空になっていると、何も起こされないまま通る。入口から先のファイルが空か途中で切れていれば、守りは止まる
- Codex が Windows で PowerShell の `-Command` から起こすと、2 が 1 に丸められる。守りは、終了コードと `onFailure: block` の両方で止まる
- 外側のシェルやホストの環境の変数が壊れていると、この行に届く前に終わる。`MSYS=noglob` の Git Bash と、`SystemRoot` を書き換えた Windows では、0 でない値で終わり、`onFailure` のとおりになる。`PATHEXT` に `.EXE` が無いと、Codex が PowerShell から起こす形では、終わりを待たずに 0 になり、守りが外れる

## 6. フックの共通処理

フックの入口（`run.mjs`）と、手動の検査・CI（`scripts/hooks/cli.mjs`）は、同じ共通処理を同じ形の JSON で呼ぶ。形の正本は Schema の `hook-input` と `hook-result` で、種類（`features.json` の `kind`）と同じ名前の定義に従う。Schema に無い項目は足さない。

### 6.1 入力

どの種類にも `formatVersion`（1）・`feature`・`until`（締め切り。1970 年からのミリ秒）が入る。任意の項目のうち `session` は、セッションの ID。ホストの値をそのまま渡す。

| 種類 | ほかの項目 |
|---|---|
| 助言（作業ツリーを調べる） | `worktree`（作業ツリーのルート）・`paths`（ルートからの相対。空なら絞らない）。任意で `compare`・`base`（公開の枝の代わりに比べるコミット。40 桁の SHA） |
| 助言（道具の呼び出しを調べる） | `event`・`cwd`・`tool`・`input`。任意で `session`。上の形の項目とは混ぜない |
| 文脈の追加 | `event`・`cwd` と、`prompt` か `source` の 1 つ。任意で `session` |
| 守り | `event`・`cwd` と、`tool`・`input`。利用者の入力を調べるイベントでは、代わりに `prompt`。任意で `session`・`call`（道具の呼び出しの ID）・`agent`（呼び出した担当の `id` と `type`。メインの会話なら省く）・`mode`（許可の求め方） |
| 開始と終了 | `event`・`cwd` と、`source` か `reason` の 1 つ。会話の圧縮のきっかけは `reason` に入れる。道具の後の記録（`PostToolUse`）では、代わりに `tool`・`input`・`response` と、任意で `call`。任意で `session`・`transcript`（会話の記録の場所。中は読まない） |

| `compare` | 見る変更 |
|---|---|
| `index` | 索引（`commit-check` の既定） |
| `include` | 索引に、`paths` の作業中の内容を重ねたもの（`git commit -i <パス>`） |
| `all` | 追跡しているファイルの作業中の内容（`-a` か、パスを指定した commit） |
| `worktree` | まだ追跡していないファイルを含む、作業中の内容（同じ命令に `git add` がある commit） |
| `stop` | `worktree` と、公開の枝から分かれた後の commit（`stop-check` の既定） |

`cli.mjs` では `worktree`・`paths`・`until` も省ける。

### 6.2 結果

`{ formatVersion: 1, feature, status, reasons: [{ code, count }], count, skills, detail }` を返す。

| 種類 | `status` |
|---|---|
| 助言 | `ok`・`finding`・`skipped`・`error` |
| 文脈の追加 | `context`（モデルに渡す文を `context` の項目に入れる）・`skipped`・`error` |
| 守り | `allow`・`deny`・`error` |
| 開始と終了 | `ok`・`skipped`・`error` |

- `finding`・`skipped`・`deny`・`error` には、理由コードが要る。
- モデルに渡すのは、固定文・理由コード・件数・Skill の名前だけ。`detail` は利用者だけに見せ、秘密らしい名前を伏せ、1 件 200 文字・10 件までにする。文脈の追加で渡す文は、プラグインに同梱したものに限る。
- 終了コードは、手動の検査では `ok` が 0、`finding` が 1、`skipped` と `error` が 2。フックの入口としては、守りが止めるときが 2、ほかは 0。

### 6.3 版の照合

- 新構成は、公開の枝（`origin/main`、無ければ `main`）がある限り、そこの版（旧構成のマニフェストを含む）より上かだけを見る。同じか下なら、HEAD から上がっていても知らせる。公開の枝に無いプラグインは、上げ忘れを知らせない。枝が無いときだけ HEAD と比べる。
- 旧構成は HEAD と比べる。応答の終わりには、commit 済みの変更を公開の枝とも比べる。
- commit の前は、その commit に入る版で見る。指定したパスに無いマニフェストは、HEAD の版（`-i` では索引の版）になる。
- 新構成では、commit した後（応答の終わりには、作業中）の内容が、プラグインの全体で公開の枝と同じなら、変更とみなさない。main を取り込む途中と、公開の内容へ戻したときに、HEAD との差に現れるため。1 か所でも違えば、main から入った変更だけの commit でも、版を見る。
- 評価と、配布物に入らない試験だけの変更では知らせない。生成器の変更は、配布物と別の commit でも数える。

### 6.4 理由コード

| コード | 状態 | 意味 |
|---|---|---|
| `SOURCE_EDIT` | 知らせる | 編集するパスに、拡張の正本がある |
| `CATALOG_EDIT` | 知らせる | 編集するパスに、カタログがある |
| `GENERATED_EDIT` | 知らせる | 編集するパスに、生成物の distributions/ がある |
| `FROZEN_EDIT` | 知らせる | 編集するパスに、凍結中の plugins/<名前>/ がある。正本は sources/<名前>/ |
| `VERSION_NOT_RAISED` | 知らせる | 変更のあるプラグインの版が、比較の基準から上がっていない |
| `VERSION_INVALID` | 知らせる | 版が、数値 3 要素の形でない |
| `VERSION_MISMATCH` | 知らせる | 旧構成で、ホストごとのマニフェストの版が食い違う |
| `NOT_TARGET` | 未検査 | 編集するパスか、作業ツリーの中に、対象のプラグインが無い |
| `NOT_COMMIT` | 未検査 | git の直後に commit が続く形の命令でない |
| `GIT_MISSING` | 未検査 | git が見つからない |
| `WORKTREE_MISSING` | 未検査 | Git の作業ツリーの中でないか、git が作業ツリーと認めない |
| `WORKTREE_AMBIGUOUS` | 未検査 | 編集するパスが、2 つ以上の作業ツリーに分かれる |
| `PATH_OUTSIDE` | 未検査 | 編集するパスに、作業ツリーの外のものが混ざる |
| `PATH_UNSUPPORTED` | 未検査 | ネットワークの場所など、触らないことにしているパスがある |
| `DIRECTORY_UNKNOWN` | 未検査 | commit を動かす場所（cd の先）を読み取れない |
| `BASE_UNAVAILABLE` | 未検査 | 比較の基準にする commit が無い |
| `INPUT_INVALID` | 失敗 | 入力の形が正しくない |
| `TIME_LIMIT` | 失敗 | 締め切りを過ぎた |
| `GIT_FAILED` | 失敗 | git が失敗したか、出力が上限を超えた |
| `GIT_CONFIG_UNSAFE` | 失敗 | リポジトリの Git の設定に、打ち消せない命令がある |
| `TARGETS_UNREADABLE` | 失敗 | targets.json を読めない |
| `VERSION_UNREADABLE` | 失敗 | 今のマニフェストを読めない |
| `BASE_UNREADABLE` | 失敗 | 比較の基準のマニフェストから、版を読めない |
| `CHECK_FAILED` | 失敗 | 上のどれでもない失敗 |

## 7. 作業 ID・進捗・設定

操作・結果・理由コードの正本は [work の説明](../../sources/_shared/work/README.md)。終了コードは、成功が 0、それ以外が 1。
