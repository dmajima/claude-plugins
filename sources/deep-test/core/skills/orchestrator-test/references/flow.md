# フェーズ遷移詳細（orchestrator-test）

`orchestrator-test` のフェーズ遷移・各フェーズの入出力・ゲート判定手順・NEEDS REVISION 時の遡行ループを定義する。
ゲートそのものの定義（4 種）と非対話既定値は `${PACKAGE_DIR}/references/execution-policy.md` が SSOT であり、本書は**オーケストレータ側の運用手順**（判定の実施方法・遷移制御）のみを定義する。
resume の途中復帰位置判定（5 章）と Phase 別の実行コマンド集（6 章）は `${SKILL_DIR}/references/flow-resume.md` へ移管した。**各 Phase の実行時・resume 時に** `flow-resume.md` を読み取ること（本書は状態遷移・フェーズ順序・ゲート判定・遡行ループの定義に徹する。節番号は 5 章・6 章を維持）。

---

## 1. フェーズ状態遷移図

```mermaid
stateDiagram-v2
    [*] --> Phase0: 起動（モード判定済み）
    Phase0 --> Phase1: フル / 再テスト / run-only（環境未検証時）
    Phase0 --> Phase1_5: フル（環境検証済み）
    Phase0 --> Phase2: design-only（環境検証済み・解析スキップ）
    Phase0 --> Phase4: 再テスト / run-only（環境検証済み）
    Phase0 --> Phase7: report-only
    Phase0 --> Resume判定: resume
    Phase1 --> 停止_ハンドオフ: 新規 MCP 登録あり
    Phase1 --> Phase1_5: フル
    Phase1 --> Phase4: 再テスト / run-only
    Phase1_5 --> Phase1_6: fixture 有効（web-app・認証EP / 外部依存あり）
    Phase1_5 --> Phase2: fixture 不要（unit のみ・非 web・材料なし）でスキップ
    Phase1_6 --> Phase2: fixtures.yaml 生成完了
    Phase1_6 --> Phase1_7: environment 有効（docker 資産あり）
    Phase1_5 --> Phase1_7: fixture 不要・environment 有効（docker 資産あり）
    Phase1_7 --> Phase2: environment.yaml 生成完了（provision。縮退時もフローは止めない）
    Phase2 --> Phase3
    Phase3 --> Phase2: NEEDS REVISION（ループ 3 回まで）
    Phase3 --> Phase4: PASS（design-only はここで完了）
    Phase3 --> 中断: ループ超過（非対話）/ ユーザー中断選択
    Phase4 --> Phase3: 承認済みケースゲート（draft 混入）
    Phase4 --> 中断: 人間承認ゲート否認
    Phase4 --> 停止_ハンドオフ: MCP ゲート未ロード
    Phase4 --> Phase5: 全ゲート通過
    Phase5 --> Phase6: finish-run 完了（run-only はここで完了）
    Phase6 --> Phase4: NEEDS REVISION（ids 再実行。ループ 3 回まで）
    Phase6 --> Phase7: PASS
    Phase7 --> 中断: validate 違反（確定済み run の欠落など）
    Phase7 --> Phase4: 整合性確認後、追加 run が別途必要な場合
    Phase7 --> [*]: 報告書生成・引き渡し
    Resume判定 --> Phase5: run と許可を再確認して残ケースのみ継続
    Resume判定 --> 中断: run 不一致または実行許可なし
    Resume判定 --> Phase4: 中断 run なし・approved ケースあり（run-only 相当を提案）
    Resume判定 --> Phase2: test-cases.yaml なし（フルフローを案内）
    停止_ハンドオフ --> [*]: 再起動後 resume で復帰
```

## 2. フェーズ入出力一覧

各フェーズの受け渡しデータの詳細構造は `state-handoff.md` を参照。

| フェーズ | 入力 | 処理（委譲先） | 出力 |
|---------|------|--------------|------|
| Phase 0: target 解決 | 起動引数・依頼内容 | 基準ディレクトリ解決 → slug 選択（対話）→ venv 準備 → 新規開始時のみ `init` | `{base}` / `{target-slug}` / 解決済みパス集合 |
| Phase 1: setup 確認 | target-slug・必要レベルの見込み | `Skill: test-setup` | 環境検出結果（MCP / ランナー / venv） |
| Phase 1.5: 解析 | target-slug・（`spec=` / `diff=` があれば）仕様 / 差分 | `Skill: test-analyze` | `analysis.yaml` / `target-analysis.md`（read-only の対象理解材料） |
| Phase 1.6: フィクスチャ基盤（条件付き） | target-slug・`analysis.yaml`（材料）・SUT `project` ルート | `Skill: test-fixture` | `fixtures.yaml`（マニフェスト）+ SUT テストコード（フィクスチャ / config）。fixture 不要時は空マニフェストで no-op |
| Phase 1.7: 環境（条件付き） | target-slug・`analysis.yaml`（材料）・SUT `project` ルート・見込み `levels` | `Skill: test-environment`（provision。up は Phase 5 手順 0・down は Phase 6 判定後 = 状態機械上は Phase4→Phase5 / Phase6→Phase7 遷移の間に位置する） | `environment.yaml`（マニフェスト）+ 派生成果物（`environment/compose.test.yml`・`environment/.env.test`）。docker 資産なし / unit のみ / docker 不可は no-op（`applicability` + `reason`） |
| Phase 2: 設計 | 対象説明・要件情報・（差し戻し時）レビュー指摘 | `Skill: test-design` | `test-plan.md` / `test-cases.yaml`（draft） |
| Phase 3: 設計レビュー | test-cases.yaml のパス・対象説明 | `Skill: test-review`（設計文脈） | PASS / NEEDS REVISION + 指摘リスト |
| Phase 4: 対象確定 + ゲート | モード・（ids 時）ケース ID | `select` → 3 ゲート判定 | 確定 scope（approved のみ）・ゲート通過記録 |
| Phase 5: 実行 | scope・run_id・環境情報（`environment.yaml` があれば project 名・base URL・イメージ情報から組み立てる） | `start-run` → `Skill: test-run-*`（逐次）→ `record` → `finish-run` | 確定 run（test-results.yaml 反映済み） |
| Phase 6: 結果レビュー | run_id・fail 概要・集計 | `Skill: test-review`（結果文脈） | PASS / NEEDS REVISION + 指摘リスト |
| Phase 7: 報告 | target-slug・（形式指定があれば）形式 | `validate` → `Skill: test-report` | 報告書パス（セッション作業領域直下） |

### 2.1 Phase 別の要点（委譲・操作の要点）

SKILL.md 実行フロー（mermaid・モード表）に対応する各 Phase の運用要点（SKILL.md「Phase 別の要点」から移管）。実行コマンド・Skill args・判定手順は `flow-resume.md` 6 章（実行コマンド集）。

| Phase | 内容 | 委譲先 / 操作 |
|-------|------|-------------|
| 0: target 解決 | `{base}` 解決 → resume は進捗で照合した slug のみ。新規実行で既存 slug は **対話** で選択（非対話: 唯一の既存 slug、複数はエラー中断）→ venv 準備 → `init` | results_manager |
| 1: setup 確認 | run を含むモードで環境未検証の場合のみ。検出結果（MCP ロード状況・ランナー・venv）を受領。新規 MCP 登録または登録済み・未ロードによる RESTART_REQUIRED 受領時は再起動ハンドオフを出力して**停止**。総合判定 **PARTIAL**（一部チェック失敗 + 一部成功）受領時は、対話では利用不可の項目と該当レベルの skipped 見込みを伝え、非対話では同じ内容を記録する。いずれも追加の回答待ちを設けず後続フェーズへ進み、実行許可は Phase 4 で別途照合する（詳細判定は test-setup の検出結果に従う） | Skill: test-setup |
| 1.5: 解析 | フルフローで対象ソースを read-only 解析し、`analysis.yaml` / `target-analysis.md`（下流消費材料）を生成。決定は行わず提案（hint）に留める。`spec=` / `diff=` 指定時は仕様乖離 / 変更影響も材料化 | Skill: test-analyze |
| 1.6: フィクスチャ基盤（条件付き） | フルフローで fixture が有効な場合のみ（unit のみ・design-only / run-only / retest / report-only はスキップ）。`analysis.yaml` を消費し、再現可能な Playwright Test 基盤（`fixtures.yaml` + SUT テストコード）を生成 / 拡充。非 web・認証も外部依存もなしは no-op（空マニフェスト） | Skill: test-fixture |
| 1.7: 環境（条件付き） | フルフローで docker 資産が見込まれる場合のみ委譲（unit のみ・design-only / run-only / retest / report-only はスキップ。run-only / retest / resume は provision 済み `environment.yaml` があれば up / down のライフサイクル呼出のみ）。`analysis.yaml` を消費し、SUT の docker 資産から非破壊でテスト用派生環境（`environment.yaml` + `environment/compose.test.yml`・`.env.test`）を provision。資産なし / docker 不可は no-op（`applicability` + reason）でフローを止めない。受領後は `environment.yaml` の parse 検証を venv Python で行う（失敗は再委譲 1 回 → 環境なし縮退・venv 不在は目視縮退。`flow-resume.md` 6 章 Phase 1.7 節） | Skill: test-environment |
| 2: 設計 | test-plan.md + test-cases.yaml（全ケース draft）の生成 | Skill: test-design |
| 3: 設計レビュー | PASS → test-review が approved 化まで実施。NEEDS REVISION → test-design へ差し戻し（**上限 3 回**、超過時は対話=対話 / 非対話=エラー中断） | Skill: test-review（design） |
| 4: 対象確定 + ゲート | `select` で scope を機械確定（LLM 判断禁止）→ 承認済みケースゲート → 人間承認ゲート（**対話**。非対話時も実行許可が必要。未確認なら停止）→ MCP ゲート（ツール検索による実判定。未ロードは再起動ハンドオフで**停止**、unit のみは判定不要） | results_manager + 対話 + ツール検索機能 |
| 5: 実行 | 手順 0: `environment.yaml` が applicable なら environment up（`action=up`。失敗は縮退でフローを止めない。down は Phase 6 判定後 = PASS または指摘許容 → down・許可済みの ids 再実行中は維持）→ 手順 0.5（非対話時のみ）: 手動系ケース（`automation: manual-assist` / `exploratory`）の手順書一括生成（生成失敗はフェイルオープンで続行）→ `start-run` → レベル順**逐次**で test-run-* を Skill 起動（並列禁止。レベル内の `cases=` は自動 → 手動の順・手動系ケースを含むレベルには非対話・生成成功時のみ `manual-sheet={path}` を付与）→ 中間結果を 1 件ずつ `record`（設計照合の不一致は保留。証跡等の欠落時だけ当該実行スキルへ追加取得を指示して再 record）→ `finish-run`（欠落検出時は原因を確認。探索開始時の「中止」は `manual-execution.md` 3 章に従い自動補完せず `interrupted` とする） | Skill: test-run-* + results_manager + Skill: test-environment（up / down） |
| 6: 結果レビュー | 欠陥分析・severity 妥当性の検証。NEEDS REVISION の遡行は 4 章（上限 3 回） | Skill: test-review（results） |
| 7: 報告 | `validate`（違反があれば差し戻して生成しない）→ test-report 起動（形式選択は test-report が実施、非対話既定 Markdown）。報告書はセッション作業領域直下 | results_manager + Skill: test-report |

## 3. ゲート判定手順（オーケストレータ側の運用）

ゲートの定義・配置・非対話時挙動は `${PACKAGE_DIR}/references/execution-policy.md` 1 章が SSOT。本節は判定の実施方法のみを定める。

| ゲート | 判定材料 | 判定手順 | 不通過時の遷移 |
|-------|---------|---------|---------------|
| 設計レビューゲート | test-review（設計文脈）の返却（PASS / NEEDS REVISION） | 返却 JSON の `verdict` を読む。判定があいまいな返却（verdict 欠落）は NEEDS REVISION として扱う | 4 章の修正ループへ |
| 承認済みケースゲート | `select` 出力の `draft_cases` | `draft_cases` が空 → 通過。非空 → test-review（設計文脈）を draft ケースに対して実施（PASS 時の approved 化は test-review が実施）→ `select` を再実行して確認 | Phase 3（対象は draft ケースのみ） |
| 人間承認ゲート | `select` 出力の `cases` / `details` | 対話で提示（ケース数・レベル別内訳・想定所要時間 = details の timeout_sec 合計を上限とする概算・破壊的操作ケース数 = select 出力の `destructive` 集計・手動実施ケース件数 = select 出力の `details.automation` の `manual-assist` / `exploratory` を destructive と同型で機械集計〔提示項目の定義は execution-policy.md 1.3・処理規範は `${PACKAGE_DIR}/references/manual-execution.md`〕）。非対話時も実行許可が必要。未確認なら停止 | 中断（scope・実績は未変更のまま） |
| MCP ゲート | scope のレベル構成 + ツール検索結果 | scope が unit のみ → 判定不要で通過。それ以外 → ツール検索機能で `mcp__playwright__` 系を検索（手順・判定基準は `${PACKAGE_DIR}/references/playwright-mcp.md` 4 章） | 再起動ハンドオフを出力して停止（run 開始前なら start-run しない。run 中の喪失は `execution-policy.md` 2 章に従い、MCP が必要な未実行ケースを skipped として記録） |

ゲート判定の順序は固定: `select` → 承認済みケースゲート → 人間承認ゲート → MCP ゲート → environment up（`environment.yaml` が applicable のときのみ実施する Phase 5 手順 0。ゲートではなく、失敗は縮退でフローを止めない）→ 手動手順書の一括生成（非対話時のみ実施する Phase 5 手順 0.5。ゲートではなく、生成失敗はフェイルオープンで続行）→ `start-run`。
新規開始時は Phase 0 と environment up 前に `summary` で未完了 run がないことを確認する。`start-run` は**全ゲート通過後**にのみ実行し、[開始と再開の手順](flow-resume.md)に従って親が slug・run_id・実績リンクを進捗に保存する。保存失敗・未完了 run 競合時は実行を委譲しない。resume は既存 ID を照合し、再採番しない。

## 4. NEEDS REVISION 時の遡行ループ

### 4.1 設計文脈（Phase 3 → Phase 2）

```mermaid
flowchart TD
    R["test-review（設計文脈）"] -->|PASS| OK["approved 化 → Phase 4"]
    R -->|"NEEDS REVISION"| C{"ループ回数 < 3 ?"}
    C -->|Yes| D["test-design へ差し戻し\n（指摘リスト + 対象ケース ID を引き渡す）"]
    D --> R
    C -->|No 対話| Q["対話:\n続行（追加ループ）/ 中断 / 指摘を許容して進行"]
    C -->|No 非対話| E["エラー中断"]
```

- **ループ回数の数え方**: 「test-design への差し戻し」を 1 回と数える（初回設計は 0 回目。Phase 4 での承認確認に伴う再レビューは含めない）
- 差し戻し時は test-review の指摘リスト（指摘内容・根拠・対象ケース ID・信頼度）をそのまま test-design に引き渡す（要約で情報を落とさない）
- test-design は変更したケースの revision を 1 増やし、draft に戻す。test-review が再レビューで PASS と判定したときだけ approved に更新する。引き渡しには対象 ID と両段階の変更を記録する（規則は `${PACKAGE_DIR}/references/yaml-schema-cases.md` 3 章）
- 差し戻し後の再レビューの構成（指摘元エージェントのみ / フル並列 / 本体差分チェック）は `${PACKAGE_DIR}/skills/test-review/references/review-procedures.md` の差し戻し再レビュー規定に従う
- 「指摘を許容して進行」を選んだら、未解消の指摘を引き渡しに記し、`results_manager.py annotate --source test-review/design` で注釈として一度だけ登録する。注釈は実行結果や承認状態を変えず、報告書を生成した場合に「所見・注記」へ自動で出力される。
- 許容しても設計は PASS にならない。design-only なら設計段階で終了する。実行を含むモードでは Phase 4 の `select` で `draft_cases` があれば、設計レビューを再実施する。PASS を得られなければ draft を保持し、追加の差し戻しや実行をせず停止する。PASS 後も再度 `select` で全件の承認状態を確認し、本人の実行許可と MCP ゲートを含む全条件を満たした場合だけ実行する。
- ループ超過時の 質問の選択肢の文言例（各選択肢に帰結を 1 行で添える）:
  - 「続行（追加ループ）: 指摘の修正と再レビューをもう 1 回実施します」
  - 「中断: ここで処理を終了します（test-cases.yaml は draft のまま保存済み。resume 対象ではなく design-only 等での再開になります）」
  - 「指摘を許容して進行」　指摘を注記に残します。未承認のケースは再レビューし、承認と実行許可がそろわなければ実行しません。

### 4.2 結果文脈（Phase 6 → Phase 4 → Phase 5）

結果は append-only（上書き不可）。追加 run は Phase 6、Phase 7 のいずれが起点でも **Phase 4** へ戻り、`select --mode ids` から 3 章の固定順でゲートを通す。対象・環境・副作用が今回の実行許可に含まれることを確認する。初回限定の許可や許可不明のままなら停止し、環境起動・手順書作成・`start-run` を行わない。非対話時も同じ。

| 指摘の種類 | 遡行方法 |
|-----------|---------|
| 再現手順・検証データ・エビデンスの不備（fail の 3 点セット品質） | 該当ケースを `ids` モードで再実行（新規 run）し、充足した defect で再記録する |
| severity の妥当性への疑義 | defect-analyst の指摘（`${PACKAGE_DIR}/references/severity-policy.md` 基準）を採用する場合も、実績の書き換えはせず該当ケースを `ids` 再実行で再記録する |
| 分析・所見レベルの指摘（実績の変更不要） | オーケストレータが results_manager.py の `annotate` サブコマンドで注釈として登録する（例: `annotate --source test-review/results --text "..."`）。報告書の所見・注記に機械出力される（遡行しない） |

- ループ上限は設計文脈と同じ **3 回**。超過時の選択肢は 4.1 と同一（対話 = ユーザー判断 / 非対話 = エラー中断）
- 結果レビューで「指摘を許容して進行」を選んだ場合は、未解消の指摘を引き渡しに記し、`annotate --source test-review/results` で未登録の指摘だけを追記する。追加実行や既存結果の変更は行わず、Phase 7 で `validate` に通った場合に報告書の「所見・注記」へ自動で出力する。

### 4.3 最終検証での記録欠落

`completed` の `scope_results_mismatch` は整合性違反として報告と実行を停止し、記録の復旧を確認する。確定済み run への追記・再確定はできず、別 run の追加でも元の違反は解消しない。`validate` で違反の解消を確認し、追加実行が必要なら 4.2 に従う。`report-only` では再実行しない。`interrupted` / `in_progress` は 5 章に従い、設計照合を通過した `resumable_runs` の未記録分だけ実行許可を再確認する。

## 5. resume の途中復帰位置判定

resume の途中復帰位置判定（判定手順・注意事項）は `${SKILL_DIR}/references/flow-resume.md` **5 章**へ移管した。**resume モードの実行時のみ** 同ファイルを読み取ること（節番号は 5 章を維持）。

## 6. 実行コマンド集（Phase 別）

Phase 別の実行コマンド・Skill args は `${SKILL_DIR}/references/flow-resume.md` **6 章**へ移管した。各 Phase の**実行時・resume 時に** 同ファイルを読み取ること（本書 2.1 章「Phase 別の要点」の運用要点に対応。節番号は 6 章を維持）。

## 7. 関連 references

| 参照先 | 内容 |
|-------|------|
| `${PACKAGE_DIR}/references/execution-policy.md` | ゲート 4 種の定義・修正ループ上限・非対話既定値表（SSOT） |
| `${PACKAGE_DIR}/references/retest-policy.md` | resume 規約・対象判定マトリクス・承認済みケースゲートの規約（SSOT） |
| `${PACKAGE_DIR}/references/playwright-mcp.md` | MCP 実利用可否判定手順・再起動ハンドオフの文面 |
| `${SKILL_DIR}/references/flow-resume.md` | resume の途中復帰位置判定（5 章）・Phase 別の実行コマンド集（6 章）〔本書から移管。実行時・resume 時に Read〕 |
| `state-handoff.md` | フェーズ間の受け渡しデータ構造 |
