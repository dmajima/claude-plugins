# knowledge（知識資産）

> IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code がスキル動作中に参照することはありません。
スキルとエージェントの読み方は同じフォルダの CLAUDE.md にあります。

IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## 概要

bug-bounty の診断（静的レビュー・依存の照合・設定監査・修正後の再確認）が根拠にする知識を、版・確認日・出典 URL・次回確認の目安つきで持つフォルダです（仕様書 8 章）。

- JSON が正本で、Markdown は JSON から作った人向けの写しです（内容は同じ）。300 行を超える写しは索引と群・詳細のファイルに分け、双方を相互にリンクしています（LD-52）
- 攻撃の手順・ペイロード・回避の方法と、検査の手順・入力の例・判定の仕方（ウェブ健康診断仕様の検査文字列を含む）は持ちません。持つのは、コードと設定の兆候・根本原因・修正方針・確かめ方です
- 実行時に外部から更新しません。参照資料の点検（`/bug-bounty:check-refs`。メンテナがリリースの前など必要なときに実行）は報告するだけで、更新はメンテナがレビューつきのリリースで配ります
- 出典の本文・PDF・Excel・画像・表・コード・API の生の応答は同梱しません。IPA 由来の項目は自作の要約で、資料名・版・節・URL・確認日と「〜を基に作成（AI 要約）」の表示を持ちます
- 出典ごとの利用条件は、持ち主（ユーザー）が 2026-12-12 に確かめました。`sources.json` に根拠の確認（`terms_checked`・`terms_status`・`terms_urls`）と許容する用途（`use`・`use_scope`・`use_conditions`）を分けて記録し、使い方は「出典の記録の規則」の節に従います

## ファイル構成

```text
knowledge/
├── CLAUDE.md                    # スキル・エージェント向けの読み方
├── README.md                    # 本ファイル（人向け）
├── viewpoints.json              # 観点表（正本）
├── viewpoints-incidents.json    # 観点表の付表: 事案・事案の出典・10 大脅威の関連タグ（正本）
├── viewpoints-seeds.json        # 観点表の付表: seed（正本）
├── viewpoints.md                # 観点表の索引（凡例・群と件数・項目の一覧）
├── viewpoints-asw.md            # 群 ASW の詳細（作り方の 11 種と実施項目）
├── viewpoints-sql.md            # 群 SQL の詳細
├── viewpoints-ipa20-tls.md      # 群 IPA20・TLS の詳細
├── viewpoints-st-later-cfg.md   # 群 ST・LATER・CFG の詳細
├── viewpoints-inc-*.md          # 群 INC の詳細（sc: サプライチェーン、fw-cf: フレームワークと設定・認証情報、jp-ai-ed: 国内の事案・AI・エッジ機器）
├── viewpoints-p3.md             # 群 P3 の詳細（範囲外）
├── viewpoints-incidents.md      # 事案・事案の出典・関連タグ（人向けの写し）
├── viewpoints-seeds.md          # seed（人向けの写し）
├── standards.json               # 基準対応（正本）
├── standards.md
├── compromised.json             # 既知の侵害版の一覧（正本。0.1.0 は 0 件）
├── compromised.md               # 扱い・照合の規則・項目を入れるときの手順
├── dynamic-classes.json         # 動的確認のクラス表（正本）
├── dynamic-classes.md           # 扱い・mode・共通の前提・制約の根拠・一覧
├── dynamic-classes-details.md   # クラスごとの詳細
├── sources.json                 # 出典一覧（正本）
├── sources.md                   # 層と確認間隔・規則・一覧
└── sources-details.md           # 出典ごとの詳細
```

## 資産の一覧と件数（0.1.0。確認日 2026-11-22・出典の利用条件の確認 2026-12-12）

| 資産 | 内容 | 件数 |
|---|---|---|
| viewpoints | 観点（IPA「安全なウェブサイトの作り方」11 種と実施項目、「安全な SQL の呼び出し方」5、20 ヶ条の設定監査に当たる 16 項目、TLS 暗号設定ガイドライン 4、静的の追加 3、後続 6、設定監査 P1 の追加 6、事案由来 46、範囲外 6）。ウェブ健康診断仕様は参考のみで観点にしない | 103 項目（0.1.0 は 60、0.1.x は 17、0.2.0 は 11、対象外 1、範囲外 14） |
| viewpoints-incidents（付表） | 事案 31（調査の 30 件と国内の統計）、事案の出典 49、IPA 10 大脅威 2026 の関連タグ 6 | — |
| viewpoints-seeds（付表） | 言語の seed（`items`）65: python 20・javascript 21・typescript 1・csharp 23（typescript のファイルには javascript の seed も、vue の script には javascript と typescript の seed も当てる）。言語に依存しない seed（`file_items`）35: config 27・secret 8 | 100 seed |
| standards | CWE 59、OWASP Top 10:2025 の 10、ASVS 5.0.0 の章 17、OWASP GenAI LLM Top 10 2026 の 10、IPA 項目の対応表、届出状況の付表 2 の書誌（深刻度の表は持たない） | 96 項目 |
| compromised | 既知の侵害版（持ち主の判定で「使う」となった項目だけ。0.1.0 は判定の済んだ項目が無い。依存の勧告の照会は別に働く） | 0 項目 |
| dynamic-classes | passive 4・active 5・static_only 16 と、制約の根拠 2 | 25 クラス |
| sources | 法令 2・標準 7・ガイド 13・API 6・事業者ポリシー 5・ツール（派生元）2・侵害版リスト 1（自動点検 2。許容する用途は適合 5・条件付き適合 23・参考のみ 6・保留 1・不採用 1） | 36 出典 |

```mermaid
flowchart LR
  SRC["sources.json（出典の固定の一覧）"] --> VP["viewpoints.json"]
  SRC --> ST["standards.json"]
  SRC --> DC["dynamic-classes.json"]
  SRC --> CM["compromised.json"]
  VP -->|"basis の ID"| ST
  VP -->|"dynamic_class"| DC
  VP -->|"basis.incidents"| VI["viewpoints-incidents.json（事案・出典・関連タグ）"]
  VP -->|"seeds の ID"| VS["viewpoints-seeds.json（seed）"]
  CM -->|"incident"| VI
  VP --> AUD["audit-static・audit-config・audit-deps"]
  VS --> AUD
  DC --> RET["audit-retest"]
  CM --> AUD
  VP --> REP["報告書の網羅の状況・固定注記・参照資料の鮮度"]
```

## 鮮度の管理

| 層 | 確認間隔 | 主な対象（仕様書 8.5） |
|---|---|---|
| 月次（`monthly`） | 35 日 | 侵害版リスト・ツールの版とオプション・クラウドの事業者の方針・情報源の API・派生元 |
| 年次（`yearly`） | 400 日 | 10 大脅威・TLS 暗号設定ガイドライン・OWASP・CWE・ASVS・法令・事案の出典 |
| 数年（`multiyear`） | 1,095 日 | 作り方・安全な SQL の呼び出し方・20 ヶ条 |

- `next_review_due` は `last_reviewed` に確認間隔を日数で足した日です（数年の層は 3 年を 1,095 日として数えます）
- today が `next_review_due`（次回確認の目安）より後なら期限切れです（当日は期限内）。期限切れでも診断は止まらず、資料も使います。利用者の報告書では「確認の目安を過ぎた資料」として、最も古い確認日と件数が「参照資料の鮮度」の行に出ます（詳細の報告書の実施概要には資産ごとの内訳も出ます）
- 確認の間隔は、資料が根拠にする出典の変わる速さで決めたもので、点検の頻度ではありません。点検は定期の実行に登録しないので、点検とリリースの間が空くと目安を過ぎた件数が増えますが、古さを隠さないため間隔は延ばしません
- 観点などの項目の層は、その項目が根拠にする出典の層のうち最も短いものです（例外は `tier_override` で明示）。侵害版リストは期限切れでも使います
- 初版の `last_reviewed` は設計時の調査（2026-11-22。一次情報で照合）で確かめた日です。メンテナによる確認はリリース前のレビューで行います
- `last_checked`（点検の日）は、初版では点検を確かめていないためすべて null です。`/bug-bounty:check-refs` の報告を確かめたメンテナがリリースで記入します。点検の報告の「前回の成功日」はこの値の最新から導きます（記録が無ければ「記録なし」）。利用者の報告書には出しません

## 自動点検の範囲

付録 B 9.6 (1) と LD-04 に従い、自動点検は `auto_check` が true で、許容する用途（`use`）が適合・条件付き適合・参考のみの構造化された出典だけです。取り出すのは公開のメタデータ（版・日付・識別子）だけで、内容を取り込みません。ほかは手動確認の枠で、期限切れの一覧に出ます。

| 対象 | 取得先 | 0.1.0 |
|---|---|---|
| 派生元の新しいコミット・リリース | `sources.json` の SRC-UP-CBH・SRC-UP-ABH の `fetch_urls`（GitHub の API。参考のみの出典で、人が確かめるための比較だけ） | 取得する |
| 侵害版の各項目 | `compromised.json` の `check_urls`（OSV と GitHub Advisory Database の API） | 一覧が 0 件のため取得しない（SRC-OSV・SRC-GHSA の `auto_check` は false。項目を戻すときに true） |

KEV・EPSS は取り出しの型が無いため手動確認の枠、NVD は 0.1.0 で使いません。保留（侵害版の一覧）・不採用（JVN iPedia・MyJVN）の出典は取得しません（構造化された出典は「確認不能」と報告します）。

## 更新の手順（メンテナ）

1. `/bug-bounty:check-refs` で点検し、報告（要更新・要確認・点検不能）を確かめる（リリースの前など必要なとき。`../ops/check-refs.md`）
2. 差分のあった出典を一次情報で照合する。侵害版の一覧の変更は、2 つ以上の一次情報の一致と人の確認に加え、持ち主の判定で「使う」となった項目だけを入れる（`compromised.md` の「項目を入れるとき」）。出典を足す・利用条件が変わるときは、根拠の確認と許容する用途を記録し（一律に可としない）、使い方を「出典の記録の規則」に合わせる
3. JSON を直し、`version`・`last_reviewed` を更新して、`next_review_due` を確認間隔から計算し直す
4. Markdown を JSON から作り直し、内容を同じに保つ（JSON も Markdown も 300 行以内。超えるときは分けて、索引と群・詳細のファイルの相互のリンクと、JSON の `related_files` を保つ。LD-52）
5. 点検の報告を確かめた日を `sources.json` の `last_checked` に記入する
6. 事案の記述は事実・一次の URL・確認日だけにし、被害の数値と攻撃者の帰属を書かない。組織の名称は出典の題名にだけ書く
7. IPA の資料からの直接の引用は避ける（使う場合は 1 箇所 100 字以内・1 ファイル 5 箇所以内、引用符と直後の出典。本版は 0 箇所）
8. レビューつきのコミットでリリースする（実行時の書き換えはしない）

## JSON の項目の定義

この節の欄の名前と構造は、資産を読むスクリプト（core/knowledge.py・checks/knowledge_lint.py）が合わせる正本です（LD-51）。実装の取り決め（5.14）の論理名との対応は、この節の末尾の表のとおりです。

### 共通

鮮度の 6 欄（`version`・`last_reviewed`・`next_review_due`・`source_urls`・`tier`・`review_interval_days`。AC-27 の lint の欄）は、配列の各項目（viewpoints.json の `items`、viewpoints-seeds.json の `seeds.items` と `seeds.file_items`、standards.json と compromised.json の `entries`、dynamic-classes.json の `classes` と `restrictions`、sources.json の `sources`）がすべて持ちます。表の全体で 6 欄を持つものは `seeds`・`ipa_crosswalk`・`ipa_todokede_ref`・`ipa_10t_2026_tags` です。sources の `version` は `version_checked` と同じ値です。viewpoints-incidents.json の `incidents`・`incident_sources` と、standards.json の `families`・`ipa_crosswalk.rows` は表の行で 6 欄を持たず、鮮度はそれを引用する項目か表の全体の欄で管理します（確認日はすべて 2026-11-22）。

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

### viewpoints.json

| 欄 | 意味 |
|---|---|
| `values`・`id_scheme` | 欄の値の定義（`release`・`means`・`areas`・`coverage_scope`・`confidence`・`p1`・`p_level`）と ID の形 |
| `items[].id`・`title` | 観点の ID（`VP-<群>-<番号>`）と題名 |
| `group` | 群（ASW・SQL・IPA20・TLS・ST・LATER・CFG・INC・P3） |
| `origin_id` | 事案の調査のチェック項目の ID（`C-SC-01` など。INC だけ） |
| `release`・`release_basis` | 版区分（`0.1.0`・`0.1.x`・`0.2.0`・`対象外`・`範囲外`）とその根拠 |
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

### viewpoints-incidents.json

| 欄 | 意味 |
|---|---|
| `incidents` | 事案の ID（`SC-01` など）→ 内容（`label`）・時期（`period`）・出典の番号（`refs`） |
| `incident_sources` | 出典の番号（`R01` など）→ 題名・URL・公表日・取得方法（`title`・`url`・`published`・`retrieval`。題名に帰属や件数を含むものは題名を省略） |
| `ipa_10t_2026_tags` | 10 大脅威 2026（組織）の脅威名 → 観点の ID（`tags`。順位は持たない）と、表の全体の鮮度の 6 欄 |

### viewpoints-seeds.json

| 欄 | 意味 |
|---|---|
| `seeds.title`・`languages_status`・`rules` | 題名・言語の確定の状況（LD-37・LD-51）・照合の規則（1 行ずつの re.search・一致は候補・値を載せない・テンプレートは seed の外 など） |
| `seeds.languages` | 言語（`python`・`javascript`・`typescript`・`vue`・`csharp`。PHP は 0.1.0 の seed に入れない）ごとの `globs`（対象のファイル）・`uses_rules_of`（あわせて当てる言語の seed。typescript は javascript、vue は javascript と typescript）・`scan`（vue は script の中だけ）・`note` |
| `seeds.items[]` | 言語の seed: `id`・`lang`（言語を 1 つ）・`pattern`（Python の re）・`flags`（`i` なら大文字と小文字を区別しない）・`viewpoints`・`hint`（兆候）・`fp_note`（誤検知の例）と鮮度の 6 欄 |
| `seeds.file_items[]` | 言語に依存しない seed: `id`・`kind`（`secret` 秘密の形、`config` 設定ファイルの兆候）・`globs`（当てるファイル）・`pattern`・`flags`・`viewpoints`・`hint`・`fp_note` と鮮度の 6 欄 |
| `seeds` の鮮度の 6 欄 | seed の表の全体の版・確認日など |

### standards.json

| 欄 | 意味 |
|---|---|
| `families` | 基準の版と出典（CWE・OWASP-TOP10・ASVS・OWASP-LLM） |
| `entries[].id`・`family` | 基準の ID（`CWE-89`・`A05:2025`・`ASVS-V6`・`LLM01:2026`） |
| `name_ja`・`name_en`・`name_status` | 名称。調査資料に名称の無い CWE は `name_ja` を null にし、`name_status` に未確認と書く |
| `description` | 本プラグインの短い説明（定義文の複製ではない） |
| `top25_2025_rank`・`kev_top_counts` | CWE Top 25（2025）の順位と、KEV の追加の多い CWE の年ごとの件数（調査の集計） |
| `ipa_items`・`viewpoints` | 対応する IPA 項目と観点 |
| `url` | 基準の頁（CWE は定義ページの決まった形で組み立てた URL。個別には開いて確かめていない。CWE-601 だけは 2026-11-23 に確認済み） |
| `ipa_crosswalk`・`ipa_todokede_ref` | IPA 項目の対応表（届出の分類は名前だけで、深刻度は持たない）と、届出状況の付表 2 の書誌（深刻度の表は持たない。LD-134） |

### compromised.json

| 欄 | 意味 |
|---|---|
| `matching_rules` | 照合の規則（`adopted_only`・完全一致・可変のタグ・照会の結果・lockfile） |
| `entries[].adoption` | 持ち主の判定（`verdict` は `use` だけ・`decided` は判定の日）。判定で「使う」となった項目だけを置く（U26。knowledge_lint が確かめる） |
| `entries[].id`・`name`・`ecosystem`・`package` | ID（`CMP-<番号>`）・名前・エコシステム（`npm`・`pypi`・`github-actions`・`github-release`・`docker-hub`・`vscode-extension`・`os-package`・`multiple` など）・パッケージ（照合に使う名前） |
| `summary`・`incident` | 要旨と、事案の ID（viewpoints-incidents.json の `incidents`） |
| `ref_type` | `version` か `mutable_tag`（可変のタグ） |
| `compromised_versions`・`compromised_range` | 侵害版の版、または版の範囲 |
| `compromised_refs_note`・`affected_examples`・`affected_examples_note` | 版の注記と、例として挙がった名前とその注記（照合に使わない） |
| `safe_versions_noted` | 出典が挙げる安全な版 |
| `identifiers` | `cve`・`ghsa`・`osv`（GO-）・`mal`・`pysec` |
| `dates`・`window_utc`・`kev` | 公表・勧告の日付、影響期間、KEV の掲載 |
| `matching` | 機械的な照合に使う印（`enabled` は true だけ。照合に使わない注記だけの項目は置かない）とその注記 |
| `status` | 照合の状態（照合済み・一部未確認・未照合） |
| `check_urls` | 点検で取得する API の URL |
| `primary_sources`・`source_note` | 一次の出典（題名・URL・公表日・取得方法）と、出典の注記（一次情報が 1 件だけのときなど） |

### dynamic-classes.json

| 欄 | 意味 |
|---|---|
| `spec_basis`・`modes` | 根拠の仕様書の節と、`passive`（応答の観察）・`active`（入力値を GET で送る。検証環境だけ）・`static_only`（動的に確かめない） |
| `common_preconditions` | 動的確認の共通の前提（文字列の配列） |
| `restrictions` | 制約の根拠（`DYN-R-<番号>`。本プラグインの方針と事業者の方針〔参考のみ〕・法令） |
| `classes[].id`・`title`・`mode` | クラスの ID（`DYN-P-`・`DYN-A-`・`STATIC-` で始まる）・題名・`modes` のどれか |
| `methods`・`env_allowed` | メソッド（`GET`・`HEAD`。static_only は空）と、送ってよい環境（`local`・`staging`。static_only は空）。健康診断の記号・危険度・能動受動の欄は持たない（健康診断仕様は参考のみ） |
| `viewpoints`・`source_ids`・`ipa_derived`・`attribution` | 対応する観点・出典の ID・IPA 由来か・出典の表示（確かめ方は本プラグインの整理） |
| `observes`・`side_effects` | 観察すること（入力値の例は持たない）と副作用 |
| `production` | 本番の扱い（本番には送らない） |
| `extra_conditions` | 追加の条件（例: 認可の確認の legal の 6 条件） |
| `reason`・`retest_handling` | static_only の理由と retest での扱い |
| `if_dynamic_unavailable`・`confidence_ceiling` | 動的確認ができないときの扱いと確度の上限 |

### sources.json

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
| `report_notice` | 報告書の「出典とデータ源」に出す出典の表示（CVSS・EPSS・GitHub Advisory・OSV・KEV・警察庁の統計。IPA の資料は AI 要約の注記を報告書が足す） |
| `affects` | 影響する参照（資産のファイルや、本フォルダ以外の参照。参考のみ・不採用で使わない出典は空） |

### 実装の取り決め（5.14）の論理名との対応

5.14 の欄は論理名で、本フォルダの欄への対応は core/knowledge.py が持ちます（LD-51）。「同名」は名前が同じ欄です。

| 5.14 の配列 | 論理名 → 本フォルダの欄 |
|---|---|
| 全資産（AC-27） | `version` → 同名・`checked_at` → `last_reviewed`・`next_check` → `next_review_due`・`source_url` → `source_urls`（配列）。lint の欄は `tier`・`review_interval_days` を加えた 6 欄。層の値 `multi_year` → `multiyear` |
| viewpoints の `items[]` | `items[]`: `id` → 同名・`name` → `title`・`area` → `areas`（配列。`retest` を含む）・`method`（static・deps・config・regression）→ `means`（静的・依存・設定・回帰）・`cwe`・`owasp`・`asvs`・`ipa` → `basis` の同名の欄・`languages`・`p_level` → 同名・`in_release` → `release`（`0.1.0` が true に当たる。ほかの値の扱いは `values.release`）。`health_check` は対応させない（健康診断仕様は参考のみ。U25） |
| viewpoints の `items[].seeds[]` | 観点の `seeds` は seed の ID の配列で、本体は viewpoints-seeds.json の `seeds.items[]`・`seeds.file_items[]`: `rule_id` → `id`・`language` → `lang`（`items` だけ。`file_items` は `kind` と `globs`）・`pattern`・`flags` → 同名・`note` → `hint`・`fp_note` |
| standards の `items[]` | `entries[]`: `id`・`url` → 同名・`name` → `name_ja`（と `name_en`）・`summary` → `description` |
| compromised の `items[]` | `entries[]`: `ecosystem` → 同名・`name` → `package`（`name` は表示名）・`versions` → `compromised_versions`・`compromised_range`・`advisory` → `identifiers`・`sources` → `primary_sources`・`checked_at` → `last_reviewed` |
| dynamic-classes の `items[]` | `classes[]`: `class_id` → `id`・`method` → `methods`（配列）・`kind` → `mode`・`static_only` → `mode` が `static_only`・`env_allowed` → 同名・`derive` → 資産に欄は無い。`health_check` は対応させない（U25） |
| sources の `items[]` | `sources[]`: `id`・`kind`・`url`・`extract`・`version`・`last_reviewed`・`last_checked`・`tier`・`auto_check` → 同名・`fetch` → `fetch_method`（`api_json` は `api`）・`interval_days` → `review_interval_days`。5.14 の `terms_ok` は使わず、根拠の確認と許容する用途（`use` ほか）に分けた（U25） |

## 版区分の付け方

- 仕様書 8.2（sec の必須リストと設定監査 P1・P2）と 8.3（事案由来の対策）に当たる観点だけを `0.1.0` にしました。それ以外は `0.1.x`・`0.2.0`・`範囲外` にし、網羅の状況では「対象外（この版では未対応）」または「範囲外」と出ます（スコープは機能の一覧で凍結されているため、追加は後続の版へ送る前提です）
- 例: メールヘッダ・インジェクション（CWE-93）は 8.2 の 0.1.0 の注入系に無いため `0.1.x`、デシリアライズ（CWE-502）・管理・診断用のエンドポイントの公開・リバースプロキシのヘッダの除去も `0.1.x` です。HTTP ヘッダ・インジェクション（CWE-113）は、能動の確認のヘッダ注入に静的の観点を持たせるため U10・LD-60 で `0.1.0` に加え、同じ理由で開放リダイレクトの静的の観点 VP-ST-03 を足しました（LD-61。回帰も同じ観点で行います）
- LLM Top 10・API Top 10・ASVS V9・V10・ファイルアップロードは `0.2.0`（別枠）です
- 依存の照合は、0.1.0 の lockfile 3 形式（requirements.txt の == で固定した行・package-lock.json の lockfileVersion 2・3・pnpm-lock.yaml）だけです。4 形式目以降（yarn.lock・poetry.lock・uv.lock・NuGet の packages.lock.json・composer.lock など）は 0.1.x で、C# の NuGet の依存は 0.1.0 では「未確認」（OUT_OF_RELEASE_SCOPE の細目: lockfile 形式）になります（LD-37）
- seed の言語は Python・JavaScript/TypeScript（Vue の単一ファイルの script を含む）・C# です（LD-37）

## 出典の記録の規則（2026-12-12 の利用条件の確認）

1. 出典名・URL・著作者と提供者・版と公表日（または取得日）・対象の項目の ID・適用の条件を記録する（`sources.json` と各項目の `version`・`source_urls`・`source_ids`）。個別の事実と独自の判断を分け、言い換え・翻訳だけのものを独自の作成とみなさない
2. 原典に由来する説明を出すときは出典を示す。CC BY 系の素材を再利用・配布するときは著作者・出典・ライセンス・変更の表示を残す（GitHub Advisory Database は CC BY 4.0）。CC BY-SA の本文（OWASP・MDN）は持たない。参照のリンクだけでプラグインの全体に同じライセンスがかかることはない
3. IPA を参照した記述は資料名・IPA・URL を表示し、原文に近い要約は独自の要点に置き換えて AI 要約の注記（固定文 FT-C3）を付ける（IPA の FAQ の Q6 を、原文の転載や一括の取り込みの根拠にしない）。CVSS は出典・版・スコア・ベクトルを併記して原典の値と独自の評価を分け、FIRST の所有と許諾の旨を表示する。EPSS は FIRST と Empirical Security・スコアの日付・版を、警察庁の統計は出典・公共データ利用規約・加工の主体と加工の旨を表示する（`sources.json` の `report_notice`）
4. 機械で記録する場合も、根拠の確認と許容する用途を分け、一律に可としない。判定は `use_scope` の使い方に限り、参考のみは人が確かめる参照先として残して内容・機能を組み込まず、保留・不採用は使わない。会社の中の試験を「非商用」「個人の利用」とみなさず、第三者の素材・リンク先・別の版・社外への配布は個別に確かめ直す

## 出典と帰属

- 方式 2（再構成）: Claude-BugHunter（https://github.com/elementalsouls/Claude-BugHunter 、コミット 8258d29。Sachin Sharma。MIT / CC BY 4.0）の original の hunt-* の「Common Root Causes」節を、日本語で防御用途に書き直して根本原因の欄に使いました（hunt-sqli・hunt-xss・hunt-rce・hunt-ssrf・hunt-idor・hunt-csrf・hunt-auth-bypass）。攻撃の手順・入力値の例・回避の方法は持ち込んでいません。そのため `viewpoints.json`（`notices.attribution`）と、方式 2 の記述を含む群のファイル（viewpoints-asw.md・viewpoints-st-later-cfg.md・viewpoints-inc-sc.md・viewpoints-inc-fw-cf.md の H1 の直下）は MIT AND CC-BY-4.0 の表示を持ちます
- 方式 1（参照。考え方のみ）: community の寄稿（hunt-session・hunt-open-redirect・hunt-source-leak・hunt-k8s・hunt-host-header・hunt-springboot）と、original の hunt-exceptional-conditions・hunt-cloud-misconfig・hunt-llm-ai は、考え方だけを参照しました（community の寄稿の権利処理が未確認のため、方式 1 に限っています）。ここに謝意を記します
- 各項目の `upstream` の欄に、元のパス・節・方式・コミットを記録しています。出典台帳（references/provenance/）への記載と、ライセンス本文（references/licenses/）の同梱はプラグインの別の作業です
- 上流（派生元の出どころ）の Agentic-Bug-Hunter（https://github.com/awarexone/Agentic-Bug-Hunter 、旧 https://github.com/shuvonsec/claude-bug-bounty 、82f4512）からの取り込みはありません（点検の対象としてだけ sources.json に載せています）

## 未確認の事項

| 事項 | 状況 |
|---|---|
| TLS 暗号設定ガイドラインの要求値 | 調査資料に値が無いため持たない。原典のチェックリストで確かめる |
| CWE の名称の一部と URL | 調査資料に名称の無い 19 件は日本語の名称が未確認（CWE-601 は英語の名称を CWE の頁で確認済み）。URL は定義ページの形で組み立てたもの（CWE-601 は頁を確認済み） |
| OWASP Top 10:2025 と ASVS 5.0.0 の対応 | 本プラグインの整理で、OWASP の CWE の対応表・ASVS の要件 ID とは照合していない（CWE-601 と A01:2025 の対応だけは確認済み） |
| 判定・再判定の待ち | 既知の侵害版の 22 件（配布物の外のメンテナの下書きで持ち主の判定を待つ。「使う」の項目だけを戻す。U26）・MyJVN（再開と配布物の利用条件の確認の後に再判定）・OWASP Top 10:2025 のライセンスの表記の差（本文や翻訳を入れる計画に変わるときだけ解消して再判定） |
| 派生元の点検の URL（GitHub の API） | 応答の形とリリースの有無は未検証 |
| 「出典台帳の last_checked」の指す先 | 仕様書 5.3・AC-28 の記述は、本フォルダの sources.json の `last_checked` を指す想定で作った（provenance の出典台帳と取り違えないよう要確認） |
