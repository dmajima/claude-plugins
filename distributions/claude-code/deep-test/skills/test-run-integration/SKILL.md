---
name: test-run-integration
description: "結合テスト（TC-ITA・TC-ITB）の指定ケースを許可された環境で実行し、中間結果 JSON と実施できなかった理由を返す。「結合テストを実行」「内部結合テストを実施」「結合のケースを実行して」で使う。Use when running integration test cases. SKIP when designing cases (test-design) or running unit tests (test-run-unit)."
compatibility: Node.js 24 以上と Git 2.25 以上が要る（作業フォルダの確認と、Playwright Test の実走）。画面の操作には Playwright MCP が要る。
allowed-tools:
  - Read
  - Grep
  - Glob
  - mcp__playwright__browser_navigate
  - mcp__playwright__browser_navigate_back
  - mcp__playwright__browser_click
  - mcp__playwright__browser_type
  - mcp__playwright__browser_press_key
  - mcp__playwright__browser_hover
  - mcp__playwright__browser_select_option
  - mcp__playwright__browser_snapshot
  - mcp__playwright__browser_take_screenshot
  - mcp__playwright__browser_console_messages
  - mcp__playwright__browser_network_requests
  - mcp__playwright__browser_evaluate
  - mcp__playwright__browser_wait_for
  - mcp__playwright__browser_fill_form
  - mcp__playwright__browser_handle_dialog
  - mcp__playwright__browser_tabs
  - mcp__playwright__browser_resize
  - mcp__playwright__browser_close
---

[実行環境と再開条件](../../references/execution-context.md)、[ホスト別の補足](../../references/host.md)、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)を先に確認する。どのホストでも、同じ手順と作業 ID を使う。

# test-run-integration スキル

内部結合テスト（IT-a / `integration-internal` / `TC-ITA`）と外部結合テスト（IT-b / `integration-external` / `TC-ITB`）を、Playwright MCP + API 呼び出しで実施する実行スキル。
モジュール間・画面間の連携フロー（IT-a）と外部システム・API 連携（IT-b）を確認し、ケース単位の中間結果 JSON を返却する（実績 YAML への書き込みは行わない）。
## 責務

| 責務 | 内容 |
|------|------|
| IT-a フロー実行 | 複数画面にまたがる遷移フロー・モジュール間のデータ受け渡し（登録値と参照値の突合）を Playwright で確認する |
| IT-b 連携実行 | 外部システム・API 連携（外部 IF の呼び出し結果が画面・データに反映されるか）を確認する |
| スタブ判断 | 外部接続不可時に test-levels.md 5 章のスタブポリシーに従い「スタブ実行 / skipped」を判断し、スタブ実行時は実接続未検証を明記する |
| API 補助確認 | 画面経由で確認できない応答・データ反映を 許可された HTTP クライアントで直接確認する（認証情報のフル値は扱わない） |
| エビデンス収集 | 画面スクリーンショット + API レスポンス（機微情報マスク済み）をケース単位で収集・移送する |
| defect 収集 | fail 時に defect 3 点セット（環境情報含む再現手順・検証データ・エビデンス）をその場で収集する |
| 結果返却 | ケースごとの中間結果 JSON を組み立ててオーケストレータへ返却する |
## 責務外（他スキルが担当）

| 責務外 | 担当 |
|--------|------|
| 結合（IT-a / IT-b）以外のテストレベルの実行 | `test-run-unit` / `test-run-functional` / `test-run-scenario` / `test-run-performance` / `test-run-security` |
| 実績 YAML（test-results.yaml）への書き込み | `orchestrator-test`（results_manager.py 経由で一元実行） |
| 報告書生成 | `test-report` |
| Playwright MCP の登録・再起動ハンドオフ・環境構築 | `test-setup` |
| MCP ゲート判定（run 前の実利用可否判定） | `orchestrator-test`（本スキルは二重防御としての確認のみ行う） |
| 認証情報の保存・取得・適用 | 利用者本人が安全なテスト用実行環境を準備する。保管済みでも自動適用しない |
| テストケースの設計・修正（test-cases.yaml の生成・更新） | `test-design` |
| 実行結果のレビュー・severity 妥当性の検証 | `test-review`（結果文脈） |
| run_id 採番・再テスト対象選択 | `orchestrator-test` |
## トリガー条件

- `orchestrator-test` の run フェーズから、scope に integration-internal（TC-ITA）または integration-external（TC-ITB）のケースを含む実行として Skill 経由で委譲された場合
- ユーザーが「結合テストレベルのケースを実行して」等と直接依頼した場合（後述の実行モード判定に従う）
## 前提

- run_id がオーケストレータ側で採番済みであること（本スキルは採番しない）
- scope のケースが `review_status: approved` であること（承認済みケースゲートはオーケストレータで通過済み）
- MCP ゲートをオーケストレータで通過済みであること（本スキルでも二重防御として確認する）
- IT-a: 連携対象モジュールがすべて同一テスト環境に統合済みで、対象 URL が渡されていること（未統合は blocked）
- IT-b: IT-a の前提に加えて、外部接続先（テスト用エンドポイント）の情報が渡されていること（疎通不可時はスタブポリシーで判断）
- IT-a / IT-b の対象 URL は、test-environment（Phase 1.7）が生成する environment.yaml の `endpoints[]` 由来の base URL（テスト用派生環境）として受領する場合がある（受領形・実行手順は不変。出所の注記のみ）
- 本番環境・実外部本番システムではないことが確認済みであること（本番実行は既定で禁止。execution-policy.md）
## 実行モード判定

| 入力 | 起動形態 | 動作 |
|------|---------|------|
| オーケストレータから Skill 委譲（target-slug / run_id / 対象ケースリスト / 対象アプリ・外部接続先情報を受領） | 委譲（標準） | 非対話で scope 全ケースを実行し、中間結果 JSON を返却する |
| ユーザー直接起動で必須入力（target-slug / run_id / 対象ケース / 対象 URL）が欠落 | 単独 | 実行せず、`orchestrator-test`（`run-only` など）経由の起動を案内する。run_id 採番・実績記録はオーケストレータの責務のため、単独実行では実績が記録されない旨を伝える |

- ケース定義本体が引数で渡されない場合は、`.agent/.local/work/<ID>/workspace/deep-test/{target-slug}/test-cases.yaml` から該当ケースを読み取り機能で参照する（読み取りのみ）
- `automation: manual-assist` / `exploratory` のケース: 対話時はユーザーに手動確認を依頼し `executed_by: human-assisted` で記録する（提示 3 要素・聴取・エビデンス受領・記録規約は `${PACKAGE_DIR}/references/manual-execution.md` に従う）。非対話時は skipped + reason（非対話既定値表は execution-policy.md。オーケストレータから `manual-sheet=` で手順書パスを受領した場合は reason に含める）
- `automation: playwright-test` のケース: fixtures.yaml と SUT テストコード（`test_root` 配下の `.spec.ts` / `playwright.config.ts`）を前提に、実走の入口（`run-playwright.mjs`）で実走する。外部依存（IT-b）は fixtures.yaml のモックフィクスチャ（route.fulfill）で差し替え、実接続なしに再現可能な検証を行う。pass / fail と、選んだ項目だけの結果・画面の画像をエビデンス化して `executed_by: playwright-test` で記録し、Playwright・ランナー未導入または fixtures.yaml 不在時は skipped + reason（手順は `${SKILL_DIR}/references/integration-execution.md` 8 章）。既存の MCP・API 補助確認・manual-assist 経路は不変
- API 直接確認には 対象・権限・応答を照合できる HTTP クライアントを使う（Bash と `curl` は実行例の前提）。認証が必要なら本人が用意した許可済みのテスト専用接続に限る。対話・非対話とも、前提が欠ければ当該確認のみ未実施とし、理由を actual / reason と特記事項に残す。独立した画面確認を続ける
## 実行フロー

```mermaid
flowchart TD
    A["入力受領（target-slug / run_id / scope: TC-ITA / TC-ITB 混在可）"] --> B{"MCP ツール利用可否（二重防御）"}
    B -->|"未ロード"| SKIP["MCP が必要なケースを skipped + reason で返却"]
    B -->|"利用可"| C{"ケースの level"}
    C -->|"integration-internal（IT-a）"| D["画面間遷移フロー実行・データ受け渡し突合"]
    C -->|"integration-external（IT-b）"| E{"外部接続先の疎通"}
    E -->|"接続可"| F["外部 IF 連携確認（画面反映 + 必要時 API 補助確認）"]
    E -->|"接続不可"| G["スタブポリシー判断（test-levels.md 5 章）"]
    G -->|"スタブで目的達成可"| F2["スタブ実行（実接続未検証を明記）"]
    G -->|"目的達成不能・スタブ未整備"| H["skipped + reason"]
    D --> I["結果エントリ組み立て（fail は 3 点セット）"]
    F --> I
    F2 --> I
    H --> I
    I --> J{"未実行ケースあり?"}
    J -->|"Yes"| C
    J -->|"No"| K["playwright/ 残骸確認・browser_close"]
    K --> L["検証チェックリスト → 中間結果 JSON 返却"]
```

### 1. 入力確認
target-slug / run_id / 対象ケースリスト（IT-a / IT-b）/ 対象アプリ・外部接続先情報を受領する。

### 2. MCP 二重防御
初回ブラウザ操作前に Playwright MCP のツール（`browser_*`）の実利用可否を確認する。ゲート通過後の run 中に MCP が使えなくなった場合、MCP が必要な未実行ケースは skipped + reason で返す。手動ケースは `manual-execution.md` 5・7 章に従う。

### 3. ケース逐次実行
共通手順（preconditions 確認 → steps 実行 → expected と実際の照合 → postconditions 実行 → 結果組み立て）に従い、level 別に実行する（詳細は `${SKILL_DIR}/references/integration-execution.md`）。

- **IT-a**: 画面間遷移・モジュール間データ受け渡しの突合（integration-execution.md 1 章）
- **IT-b**: 外部接続先の疎通確認 → 外部 IF 連携。接続不可時はスタブポリシー（test-levels.md 5 章）で判断（integration-execution.md 2〜3 章）
- **API 補助確認**: 画面で確認できない項目を 許可された HTTP クライアントで直接確認。疎通確認の前に実行環境と接続の条件を確認する（integration-execution.md 4 章）

### 4. エビデンス
各ステップ後に browser_take_screenshot（filename: `{case_id}_{NN}_{label}.png`）を取得し**直後に** `.agent/.local/work/<ID>/workspace/deep-test/{target-slug}/evidence/{run_id}/{case_id}/` へ移送する。API レスポンスは機微情報をマスクしたうえでテキスト保存する（integration-execution.md 5 章）。

### 5. fail 時
defect 3 点セット（reproduction_steps: 環境情報含む完全な再現手順 / test_data / evidence〔画面スクリーンショット + マスク済み API レスポンス〕）をその場で収集し、severity を判定する。

### 6. タイムアウト
ケースタイムアウト（既定 120 秒・`timeout_sec` で上書き可）超過は blocked + reason として記録し、次ケースへ進む。

### 7. 後片付け
`playwright/`（raw 出力先）の残骸を確認し、browser_close でページを閉じる。

### 8. 返却
検証チェックリストを通過後、中間結果 JSON を返却する。

### playwright-test 実走経路（automation: playwright-test）
上記 1〜8 は `automation: playwright` / `api`（Playwright MCP + API 補助確認）の経路である。`automation: playwright-test` のケースは実走の入口（`run-playwright.mjs`）で実走し、実行手順・エビデンス化・SKIPPED 判定は `${SKILL_DIR}/references/integration-execution.md` 8 章（playwright-test 実走経路）に従う（既存経路と併存・置き換えない）。
## 検証（チェックリスト）

中間結果 JSON の返却前に以下を確認し、未達項目は解消してから返却する。

```
[ ] 探索開始時に本人が「中止」を選んだケースを除き、scope 内の各ケースに 1 エントリを返している
[ ] fail 全件に defect 3 点セット（reproduction_steps / test_data / evidence）と severity がある
[ ] IT-a のデータ受け渡し確認は登録値と参照値の突合結果を actual に記録している
[ ] スタブ実行したケースは actual にスタブ利用と「実接続未検証」を明記し、返却時の特記事項にも含めている
[ ] blocked / skipped / na 全件に reason がある
[ ] API レスポンス等のテキストエビデンスは機微情報をマスクしてから保存している（マスク漏れを 検索機能で確認済み）
[ ] 認証情報のフル値を JSON・reason・actual・エビデンス・チャット出力に含めていない
[ ] エビデンスをステップ直後に移送済みで、playwright/（raw 出力先）に残骸がない
[ ] evidence のパスが実在するファイルを指している（{target-slug}/ 直下基準の相対パス）
[ ] priority: high の pass ケースにもエビデンスがある
[ ] executed_by（playwright-mcp / api）・case_revision を全エントリに記録している
[ ] playwright-test 経路は実走の入口から行い、結果に left が無い（消せなければ、場所と消し方を引き渡しに書いた）。標準出力・トレース・HTML レポートをエビデンスにしていない
[ ] test-results.yaml を編集・書き込みしていない
```
## 引き渡し（中間結果 JSON 返却）

最終応答に、execution-policy.md 4 章の中間結果返却フォーマットに従う JSON を 1 つのコードブロックで含めて返す。オーケストレータがこれを results_manager.py record の入力として 1 件ずつ記録する。

```json
{
  "skill": "test-run-integration",
  "run_id": "<受領した run_id をそのまま設定>",
  "results": []
}
```

- `results[]` は記録対象の 1 ケースにつき 1 エントリ。フィールド定義・必須制約は execution-policy.md 4 章および yaml-schema-results.md を正とする（本書では複製しない）
- `executed_by` はブラウザ経由の確認が主体なら `playwright-mcp`、API 直接検証が主体のケース（`automation: api`）なら `api`、`automation: playwright-test` のケースを Playwright Test で実走した場合は `playwright-test`（manual-assist ケースを人手確認した場合のみ `human-assisted`）
- スタブ実行・API 補助確認の未実施など、報告書の未確認事項につながる特記事項は JSON とあわせて明記して返す（未確認事項への転記はオーケストレータ / test-report が行う）
## 重要な制約

- **test-results.yaml への書き込み禁止**（編集・書き込みとも）。結果は返却のみとし、記録はオーケストレータが一元実行する
- run_id を採番しない（受領値をそのまま返す）
- 実行手段不在時に実行を偽装しない（skipped + reason）。スタブ実行の pass を実接続の検証完了と混同しない
- 実行不能なら skipped / blocked と理由を返す。探索開始時に本人が「中止」を選んだ場合だけ結果を作らず、対象 ID と選択をオーケストレータへ伝える（`manual-execution.md` 3 章）
- **認証情報のフル値を扱わない**: 秘密値の提示を求めず、保管先を探索しない。チャット出力・ログ・エビデンス・コマンド文字列への生の値の記載を禁止する
- エビデンス保存前に機微情報（トークン・個人情報）をマスクする（マスク形式は evidence-policy.md 5 章）
- エビデンス移送は**ステップ実行直後**に行う（raw 出力先に滞留させない）
- 本番環境・実外部本番システムへの実行は既定で禁止
- スタブの新設は「簡易に用意できる」範囲に限り、対象プロジェクトのソース変更を伴わないこと
- 対象アプリケーション・外部システムのデータを確認目的以外で変更しない（破壊的操作はケース設計時に明示されたもののみ）
## 参照

| 参照先 | 内容 |
|-------|------|
| `${PACKAGE_DIR}/references/common-references.md` | worker スキル共通参照の集約インデックス |
| `${PACKAGE_DIR}/references/test-levels.md` | IT-a / IT-b の定義・入口基準の違い・スタブポリシー（5 章。判断基準の唯一の定義場所） |
| `${SKILL_DIR}/references/integration-execution.md` | IT-a / IT-b の実行手順・スタブ判断の運用・API 補助確認・マスキング手順・playwright-test 実走経路（本スキル固有） |
| `${PACKAGE_DIR}/references/playwright-test.md` | Playwright Test + fixtures.yaml（モックフィクスチャ）の実行規約（`automation: playwright-test` 経路。既定の MCP 経路と併存） |

> ツールの名前は、プレフィクスを除いて書いている。実際の名前と、`playwright` 以外の登録名での読み替えは `${PACKAGE_DIR}/references/playwright-mcp.md` 2 章、使うツールの正本の一覧は同 5 章に従う。
