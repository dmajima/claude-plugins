# 知識資産の JSON の項目（schema）

`knowledge/` の JSON の欄の名前と構造の定義。資産を読むスクリプト（`../../scripts/core/knowledge.py`・`../../scripts/checks/knowledge_lint.py`）は、この文書の欄に合わせる（この文書が欄の正本）。スクリプトの論理名との対応は、末尾の表のとおり。確認の間隔・期限切れの扱い・更新の手順は `maintenance.md` にある。

## 共通

鮮度の 6 欄（`version`・`last_reviewed`・`next_review_due`・`source_urls`・`tier`・`review_interval_days`。knowledge_lint が確かめる欄）は、配列の各項目（viewpoints.json の `items`、viewpoints-seeds.json の `seeds.items` と `seeds.file_items`、standards.json と compromised.json の `entries`、dynamic-classes.json の `classes` と `restrictions`、sources.json の `sources`）がすべて持つ。表の全体で 6 欄を持つものは `seeds`・`ipa_crosswalk`・`ipa_todokede_ref`・`ipa_10t_2026_tags`。sources の `version` は `version_checked` と同じ値。viewpoints-incidents.json の `incidents`・`incident_sources` と、standards.json の `families`・`ipa_crosswalk.rows` は表の行で 6 欄を持たず、鮮度はそれを引用する項目か表の全体の欄で管理する（確認日はすべて 2026-11-22）。

| 欄 | 型 | 意味 |
|---|---|---|
| `asset`・`title`・`schema_version`・`asset_version`・`last_updated` | 文字列・数値 | 資産の名前・題名・形式の版・資産の版・最終更新日 |
| `related_files` | 文字列の配列 | 分けた資産どうしの相互参照（viewpoints の 3 ファイル） |
| `notices` | オブジェクト | 扱いの注意（AI 要約の注記・帰属の表示など） |
| `version` | 文字列 | 確認した出典の版 |
| `last_reviewed` | 日付（ISO 8601） | 内容を確認した日 |
| `tier` | `monthly`・`yearly`・`multiyear` | 層 |
| `review_interval_days` | 整数 | 確認間隔（35・400・1,095） |
| `next_review_due` | 日付 | 次回確認の目安 |
| `source_urls` | 文字列の配列 | 出典の URL |

## viewpoints.json

| 欄 | 意味 |
|---|---|
| `values`・`id_scheme` | 欄の値の定義（`release`・`means`・`areas`・`coverage_scope`・`confidence`・`p1`・`p_level`）と ID の形 |
| `items[].id`・`title` | 観点の ID（`VP-<群>-<番号>`）と題名 |
| `group` | 群（ASW・SQL・IPA20・TLS・ST・LATER・CFG・INC・P3） |
| `origin_id` | 事案の調査のチェック項目の ID（`C-SC-01` など。INC だけ） |
| `release`・`release_basis` | 版区分（`0.1.0`・`0.1.x`・`0.2.0`・`対象外`・`範囲外`）とその根拠。区分の名前で、プラグインの版の番号ではない（`0.1.0` は今の版で判定する範囲、`0.1.x` と `0.2.0` は今の版で判定しない範囲） |
| `means` | 手段（静的・依存・設定・回帰） |
| `areas` | 判定するスキル（`static`・`config`・`deps`・`retest`） |
| `coverage_scope` | 網羅の出し方（`audit`・`retest`・`fixed_note`） |
| `p1`・`p_level` | 設定監査 P1 の区分（①〜⑥）と、設定監査の段（`P1`・`P2`・`P3`。当たらない観点は null） |
| `languages` | 観点の対象の言語（0.1.0 は全件 `all` で、観点を言語で絞らない。seed を当てる言語は viewpoints-seeds.json の `lang` と `seeds.languages` の `globs` が持つ）。ウェブ健康診断の記号の欄（`health_check`）は持たない（健康診断仕様は参考のみ） |
| `ipa_summary`・`measures` | IPA の記述の要約と、実施項目（ID・根本的解決か保険的対策か・要旨）。AI 要約 |
| `detection` | 検出の観点（コードと設定の兆候） |
| `root_causes` | 根本原因 |
| `fix` | 修正方針 |
| `verify` | 確かめ方 |
| `correction` | 現行仕様での補正 |
| `confidence_ceiling` | 確度の上限（`audit`・`retest` ごとに 推定・追跡済み・再現済み・判定不能） |
| `dynamic_class` | 対応する動的確認のクラス（dynamic-classes.json の ID） |
| `basis` | 根拠の ID（`ipa`・`cwe`・`owasp`・`asvs`・`llm`・`incidents`。`incidents` は viewpoints-incidents.json の事案の ID） |
| `research_priority` | 事案の調査の優先度の目安（重大度ではない） |
| `ipa_derived`・`attribution` | IPA 由来か、と出典の表示（IPA のほか、警察庁の統計の加工の表示も持つ。報告書の指摘の「出典の注記」に原典の URL と並べて出る） |
| `upstream` | 派生元からの取り込み（リポジトリ・コミット・パス・節・方式・出自） |
| `related`・`seeds` | 関連する観点と、この観点の候補を作る seed の ID（viewpoints-seeds.json。seed の無い観点は欄が無い） |
| `source_ids` | sources.json の出典の ID |
| `tier_override` | 層を明示するとき（例: ツールのオプションに依存する項目を月次に） |

## viewpoints-incidents.json

| 欄 | 意味 |
|---|---|
| `incidents` | 事案の ID（`SC-01` など）→ 内容（`label`）・時期（`period`）・出典の番号（`refs`） |
| `incident_sources` | 出典の番号（`R01` など）→ 題名・URL・公表日・取得方法（`title`・`url`・`published`・`retrieval`。題名に帰属や件数を含むものは題名を省略） |
| `ipa_10t_2026_tags` | 10 大脅威 2026（組織）の脅威名 → 観点の ID（`tags`。順位は持たない）と、表の全体の鮮度の 6 欄 |

## viewpoints-seeds.json

| 欄 | 意味 |
|---|---|
| `seeds.title`・`languages_status`・`rules` | 題名・言語の確定の状況・照合の規則（1 行ずつの re.search・一致は候補・値を載せない・テンプレートは seed の外 など） |
| `seeds.languages` | 言語（`python`・`javascript`・`typescript`・`vue`・`csharp`。PHP は 0.1.0 の seed に入れない）ごとの `globs`（対象のファイル）・`uses_rules_of`（あわせて当てる言語の seed。typescript は javascript、vue は javascript と typescript）・`scan`（vue は script の中だけ）・`note` |
| `seeds.items[]` | 言語の seed: `id`・`lang`（言語を 1 つ）・`pattern`（Python の re）・`flags`（`i` なら大文字と小文字を区別しない）・`viewpoints`・`hint`（兆候）・`fp_note`（誤検知の例）と鮮度の 6 欄 |
| `seeds.file_items[]` | 言語に依存しない seed: `id`・`kind`（`secret` 秘密の形、`config` 設定ファイルの兆候）・`globs`（当てるファイル）・`pattern`・`flags`・`viewpoints`・`hint`・`fp_note` と鮮度の 6 欄 |
| `seeds` の鮮度の 6 欄 | seed の表の全体の版・確認日など |

## standards.json

| 欄 | 意味 |
|---|---|
| `families` | 基準の版と出典（CWE・OWASP-TOP10・ASVS・OWASP-LLM） |
| `entries[].id`・`family` | 基準の ID（`CWE-89`・`A05:2025`・`ASVS-V6`・`LLM01:2026`） |
| `name_ja`・`name_en`・`name_status` | 名称。調査資料に名称の無い CWE は `name_ja` を null にし、`name_status` に未確認と書く |
| `description` | 本プラグインの短い説明（定義文の複製ではない） |
| `top25_2025_rank`・`kev_top_counts` | CWE Top 25（2025）の順位と、KEV の追加の多い CWE の年ごとの件数（調査の集計） |
| `ipa_items`・`viewpoints` | 対応する IPA 項目と観点 |
| `url` | 基準の頁（CWE は定義ページの決まった形で組み立てた URL。個別には開いて確かめていない。CWE-601 だけは 2026-11-23 に確認済み） |
| `ipa_crosswalk`・`ipa_todokede_ref` | IPA 項目の対応表（届出の分類は名前だけで、深刻度は持たない）と、届出状況の付表 2 の書誌（深刻度の表は持たない） |

## compromised.json

| 欄 | 意味 |
|---|---|
| `matching_rules` | 照合の規則（`adopted_only`・完全一致・可変のタグ・照会の結果・lockfile） |
| `entries[].adoption` | 持ち主の判定（`verdict` は `use` だけ・`decided` は判定の日）。判定で「使う」となった項目だけを置く（knowledge_lint が確かめる） |
| `entries[].id`・`name`・`ecosystem`・`package` | ID（`CMP-<番号>`。悪性と報告された部品の見分けに使うので、knowledge_lint が形を確かめる）・名前・エコシステム（`npm`・`pypi`。0.1.0 の照合はこの 2 つだけに当たるので、ほかのエコシステムの項目は置かない）・パッケージ（照合に使う名前） |
| `summary`・`incident` | 要旨と、事案の ID（viewpoints-incidents.json の `incidents`） |
| `ref_type` | `version`（0.1.0 の照合は可変のタグ〔`mutable_tag`〕の参照を見ないので、`version` の項目だけを置く） |
| `compromised_versions`・`compromised_range` | 侵害版の版と、版の範囲（0.1.0 の照合は範囲を使わないので null） |
| `compromised_refs_note` | 版の注記（照合に使わない）。注記だけの扱いの欄（例として挙がった名前など）は置かない |
| `safe_versions_noted` | 出典が挙げる安全な版 |
| `identifiers` | `cve`・`ghsa`・`osv`（GO-）・`mal`・`pysec` |
| `dates`・`window_utc`・`kev` | 公表・勧告の日付、影響期間、KEV の掲載 |
| `matching` | 機械的な照合に使う印（`enabled` は true だけ。照合に使わない注記だけの項目は置かない）とその注記 |
| `status` | 照合の状態（照合済み・一部未確認・未照合） |
| `check_urls` | 点検で取得する API の URL |
| `primary_sources`・`source_note` | 一次の出典（題名・URL・公表日・取得方法）と、出典の注記（一次情報が 1 件だけのときなど） |

## dynamic-classes.json

| 欄 | 意味 |
|---|---|
| `spec_basis`・`modes` | クラス表の根拠（本プラグインの方針）と、`passive`（応答の観察）・`active`（入力値を GET で送る。検証環境だけ）・`static_only`（動的に確かめない） |
| `common_preconditions` | 動的確認の共通の前提（文字列の配列） |
| `restrictions` | 制約の根拠（`DYN-R-<番号>`。本プラグインの方針と事業者の方針〔参考のみ〕・法令） |
| `classes[].id`・`title`・`mode` | クラスの ID（`DYN-P-`・`DYN-A-`・`STATIC-` で始まる）・題名・`modes` のどれか |
| `methods`・`env_allowed` | メソッド（`GET`・`HEAD`。static_only は空）と、送ってよい環境（`local`・`staging`。static_only は空）。健康診断の記号・危険度・能動受動の欄は持たない（健康診断仕様は参考のみ） |
| `viewpoints`・`source_ids`・`ipa_derived`・`attribution` | 対応する観点・出典の ID・IPA 由来か・出典の表示（確かめ方は本プラグインの整理） |
| `observes`・`side_effects` | 観察すること（入力値の例は持たない）と副作用 |
| `production` | 本番の扱い（本番には送らない） |
| `extra_conditions` | 追加の条件（例: 認可の確認の 法務の 6 条件） |
| `reason`・`retest_handling` | static_only の理由と retest での扱い |
| `if_dynamic_unavailable`・`confidence_ceiling` | 動的確認ができないときの扱いと確度の上限 |

## sources.json

| 欄 | 意味 |
|---|---|
| `tiers`・`uses`・`rules`・`extract_ids` | 層ごとの確認間隔・許容する用途の値の意味・鮮度と点検の規則・`extract` の ID の定義（欄の名前は未検証） |
| `sources[].id`・`title`・`publisher` | 出典の ID（`SRC-` で始まる）・題名・発行者 |
| `kind` | 種別（`law` 法令・`standard` 標準・`guide` ガイド・`tool` ツール・`api` API・`provider_policy` 事業者ポリシー・`compromised_list` 侵害版リスト） |
| `role` | `upstream`（派生元）のとき |
| `url`・`related_urls` | 出典の URL と関連の URL |
| `fetch_method` | 取得方法（`api`・`atom`・`html`・`pdf`） |
| `version_checked` | 確認した版 |
| `last_checked` | 自動の点検日（未実施なら null） |
| `auto_check`・`auto_check_note` | 自動点検の可否と理由 |
| `fetch_urls`・`fetch_urls_status`・`extract` | 自動点検で取得する URL と、その検証の状態と、取り出す欄の ID（`extract_ids` の ID。無ければ空） |
| `terms_checked`・`terms_status`・`terms_urls` | 根拠の確認: 利用条件を確かめた日・状態（確認済み・停止を確認 など）・規約と根拠の URL |
| `use`・`use_scope`・`use_conditions` | 許容する用途: `fit`（適合）・`conditional`（条件付き適合）・`reference_only`（参考のみ）・`on_hold`（保留）・`rejected`（不採用）と、判定した使い方・条件の要約。判定は `use_scope` の使い方に限る。`on_hold`・`rejected` の出典は `auto_check` を true にしない（knowledge_lint） |
| `report_notice` | 報告書の「参照資料」に出す出典の表示（CVSS・EPSS・GitHub Advisory・OSV・KEV・警察庁の統計。IPA の資料は AI 要約の注記を報告書が足す） |
| `affects` | 影響する参照（資産のファイルや、本フォルダ以外の参照。参考のみ・不採用で使わない出典は空） |

## スクリプトの論理名との対応

スクリプトの一部は欄を論理名で呼ぶ。論理名から本フォルダの欄への対応は `../../scripts/core/knowledge.py` が持つ。「同名」は名前が同じ欄。

| 論理名の配列 | 論理名 → 本フォルダの欄 |
|---|---|
| 全資産 | `version` → 同名・`checked_at` → `last_reviewed`・`next_check` → `next_review_due`・`source_url` → `source_urls`（配列）。lint の欄は `tier`・`review_interval_days` を加えた 6 欄。層の値 `multi_year` → `multiyear` |
| viewpoints の `items[]` | `items[]`: `id` → 同名・`name` → `title`・`area` → `areas`（配列。`retest` を含む）・`method`（static・deps・config・regression）→ `means`（静的・依存・設定・回帰）・`cwe`・`owasp`・`asvs`・`ipa` → `basis` の同名の欄・`languages`・`p_level` → 同名・`in_release` → `release`（`0.1.0` が true に当たる。ほかの値の扱いは `values.release`）。`health_check` は対応させない（健康診断仕様は参考のみ） |
| viewpoints の `items[].seeds[]` | 観点の `seeds` は seed の ID の配列で、本体は viewpoints-seeds.json の `seeds.items[]`・`seeds.file_items[]`: `rule_id` → `id`・`language` → `lang`（`items` だけ。`file_items` は `kind` と `globs`）・`pattern`・`flags` → 同名・`note` → `hint`・`fp_note` |
| standards の `items[]` | `entries[]`: `id`・`url` → 同名・`name` → `name_ja`（と `name_en`）・`summary` → `description` |
| compromised の `items[]` | `entries[]`: `ecosystem` → 同名・`name` → `package`（`name` は表示名）・`versions` → `compromised_versions`・`compromised_range`・`advisory` → `identifiers`・`sources` → `primary_sources`・`checked_at` → `last_reviewed` |
| dynamic-classes の `items[]` | `classes[]`: `class_id` → `id`・`method` → `methods`（配列）・`kind` → `mode`・`static_only` → `mode` が `static_only`・`env_allowed` → 同名・`derive` → 資産に欄は無い。`health_check` は対応させない |
| sources の `items[]` | `sources[]`: `id`・`kind`・`url`・`extract`・`version`・`last_reviewed`・`last_checked`・`tier`・`auto_check` → 同名・`fetch` → `fetch_method`（`api_json` は `api`）・`interval_days` → `review_interval_days`。論理名の `terms_ok` は使わず、根拠の確認と許容する用途（`use` ほか）に分けた |
