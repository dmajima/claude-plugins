# シナリオ実行手順（test-run-scenario 固有）

`test-run-scenario` が system / uat レベルの業務シナリオ E2E を実行する際の固有手順。
実行共通規範・エビデンス要件・データ配置・severity 判定・中間結果フォーマットは重複記載せず、`${PACKAGE_DIR}/references/` の各 SSOT を参照（本ファイルはシナリオ特有のフローと判断のみ扱う）。

---

## 1. 前段: 入力の解決と整列

1. 入力（`target-slug` / `run_id` / 対象ケースリスト / 対象アプリ情報）を確認
2. 対象ケースを実行順に整列
   - `depends_on` の依存グラフに従い依存元を先に実行（循環時はエラーでオーケストレータへ返す）
   - 同順位内は `priority`（high → medium → low）で並べる
3. 初回ブラウザ操作前に Playwright MCP を確認する。run 中に利用できなくなった場合は MCP が必要な未実行ケースを `skipped` + reason（MCP 未ロード）で返す。手動ケースは `manual-execution.md` 5・7 章に従う。

## 2. 1 ケース（1 シナリオ）の実行手順

各ケースは「1 本の業務シナリオ」。以下を順に行う。

```mermaid
flowchart TD
    A[depends_on 先の最新結果を確認] --> B{依存元が fail/blocked?}
    B -->|Yes| Z[blocked + reason で記録し次ケースへ]
    B -->|No| C[preconditions を確認・準備]
    C -->|不成立| Z
    C -->|成立| D[steps を 1 つずつ実行]
    D --> E[ステップ直後にスクリーンショット取得]
    E --> F[evidence/run_id/case_id へ move]
    F --> G{ステップは成功したか}
    G -->|失敗| H[以降のステップを打ち切り]
    G -->|成功| I{最終ステップ?}
    I -->|No| D
    I -->|Yes| J[expected 照合]
    H --> K[fail 確定: 到達ステップを actual に記録]
    J -->|一致| L[pass 確定]
    J -->|不一致| K
    K --> M[defect 3 点セット収集]
    L --> N[postconditions 実行]
    M --> N
    N --> O[結果エントリを組み立て]
```

### 2.1 preconditions（前提確認）

- ログイン状態・初期データ・アカウント権限などケースが宣言した前提を準備・確認
- 前提を成立させられない場合は当該ケースを `blocked` + reason（前提不成立の内容）で記録（`skipped` ではなく論理ブロックのため）
- テストデータの前提宣言と復元の原則は `${PACKAGE_DIR}/references/execution-policy.md` 5 章（テストデータ分離）に従う

### 2.2 steps（シナリオ実行とエビデンス取得）

- steps を先頭から 1 つずつ実行。業務シナリオは「ログイン → 業務操作（登録・検索・更新等）→ 結果確認 → ログアウト」のように複数機能・複数画面を跨ぐ
- **各ステップ実行直後**にスクリーンショット（`browser_take_screenshot`、filename 指定必須）を取得し、`evidence/{run_id}/{case_id}/` へ **move**（移送規約は `${PACKAGE_DIR}/references/data-locations.md` 5 章）
- 待機は固定スリープではなく `browser_wait_for` の条件待機を用いる（`${PACKAGE_DIR}/references/playwright-mcp.md` 7.2）
- 画面遷移でパラメータ・業務データが引き継がれることを遷移先の表示値で確認（system の主な確認観点）

### 2.3 expected 照合と postconditions

- 最終ステップまで到達したら expected と実際の表示・状態を照合
- postconditions（作成データの削除・状態復元・ログアウト等）を必ず実行し共有環境を汚染しない。復元失敗時はその旨を actual / reason に記録し隠蔽しない

## 3. シナリオ途中 fail 時の後続判断（本スキルの中核判断）

業務シナリオは「通し」で成立してこそ意味を持つため、途中ステップの失敗は 2 つのレベルで影響を扱う。

### 3.1 同一ケース内（シナリオ内の以降のステップ）

| 事象 | 判断 | 記録 |
|------|------|------|
| シナリオの途中ステップが失敗した | 当該ケースは `fail`。以降のステップは**実行不能として打ち切る**（無理に続行しない） | `actual` に「到達ステップ（例: ステップ 4 まで到達、ステップ 5 でエラー）」を明記。以降のステップは「未到達（先行 fail のため）」として actual に含める |
| 失敗ステップの証跡 | 追加でアクセシビリティスナップショット（`browser_snapshot`）・コンソールログ（`browser_console_messages`）をテキスト保存し evidence/ へ move | defect.evidence に含める |

- 「以降のステップを blocked にする」とは、シナリオ内の残ステップを**独立に成功扱いしない**こと。ケース全体の status は `fail`（欠陥を検出したため）で、残ステップの未検証は actual に明示する

### 3.2 後続ケース（depends_on による連鎖）

| 事象 | 判断 | 記録 |
|------|------|------|
| fail したケースを `depends_on` に持つ後続ケースがある | 後続ケースを `blocked` として扱う | `reason` に「依存元 {case_id} が fail のため実行不能」を記載（`defect` は付与しない） |
| depends_on 先が blocked（さらに上流の連鎖） | 連鎖的に blocked | `reason` に連鎖元を記載 |

- blocked と fail の使い分け（論理ブロック vs 欠陥検出）は `${PACKAGE_DIR}/references/yaml-schema-results.md` 6 章に従う

## 4. UAT 観点チェックリスト（uat レベルのケースで追加適用）

uat レベルのケースは system の確認に加え、**業務担当者が実際に使えるか**の受入観点で評価する。以下を確認し、逸脱は fail または所見として `actual` / defect に記録。

| 観点 | 確認内容 | 逸脱時の扱い |
|------|---------|-------------|
| 導線のわかりやすさ | 業務担当者が迷わず目的の操作に到達できる導線か（次操作の手がかり・ラベルの明確さ） | 業務遂行を妨げる導線不備は fail、軽微は所見 |
| エラーメッセージの妥当性 | エラー時に、原因と次に取るべき行動が業務担当者に伝わるメッセージか（内部例外の生表示でないか） | 業務担当者が回復不能な不親切メッセージは fail |
| 業務データでの動作 | サンプル値ではなく実運用相当の業務データ（桁数・全角/半角・実在しうる組合せ）で成立するか | 実業務データで破綻するなら fail |
| 帳票・出力物 | 出力帳票が業務要件（項目・書式・体裁）を満たすか | 業務要件を満たさない出力は fail |

- uat の fail は必ず**ユーザー影響（どの業務担当者のどの業務がどう困るか）**を `actual` と `defect.reproduction_steps` に含める
- severity は本番影響度で判定（`${PACKAGE_DIR}/references/severity-policy.md`）。「使いにくい」だけの軽微問題を過大評価しない
- **本スキルは受入判断そのものを行わない**。UAT の pass は「受入観点シナリオが検証で成立した」ことを示すに留め、サインオフは人間に委ねる（`${PACKAGE_DIR}/references/test-levels.md` 6 章）

## 5. 長大シナリオの中断耐性

システム/UAT シナリオは長時間に及ぶため、中断（タイムアウト・MCP 喪失・ユーザー停止）に備える。

- **1 ケース完了ごとに結果エントリを確定**し、途中まで完了したケースの結果を失わない構造で進める
- 実行中のケースがタイムアウト（既定 120 秒・`timeout_sec` で上書き可）した場合は当該ケースを `blocked` + reason（タイムアウト・到達ステップ・経過時間）で記録し、次ケースへ進む
- 探索開始の判断には [手動実施規約](../../../references/manual-execution.md) 3・6・7 章を適用する。環境未起動などで開始できない場合は `human-assisted` の `blocked` と理由を返す。「後で実施」ならオーケストレータに手順書生成を依頼し、`skipped` の理由に取得したパスまたは生成失敗の理由を記す。「中止」なら当該結果は作らず、ID と選択を引き継いで `ids` 再実行を案内する。
- この明示的な「中止」を除き、中断で以降のケースに到達できない場合も、**scope 全件のエントリを返す**（未到達ケースは `blocked`〔前提未到達〕または `skipped`〔MCP 喪失等の実行手段不在〕+ reason）。これは finish-run の scope vs results 突合の前提（`${PACKAGE_DIR}/references/execution-policy.md` 3 章）
- 各ケースの `actual` に進行状況（到達ステップ）を残し、オーケストレータ側で resume（`${PACKAGE_DIR}/references/retest-policy.md` 6 章）を判断可能にする

## 6. 達成チェックリスト（返却前）

中間結果 JSON をオーケストレータへ返却する前に以下を確認。

```
[ ] 探索開始時の「中止」を除き scope の全ケースに 1 エントリを返している（中断・未到達も blocked/skipped + reason で返す）
[ ] 各ケースの actual にシナリオ完遂状況（到達ステップ・完了/中断）を記録している
[ ] シナリオ途中 fail のケースは status=fail で、残ステップの未検証を actual に明示している
[ ] fail を depends_on に持つ後続ケースを blocked + reason（依存元 ID）にしている
[ ] fail ケースに defect 3 点セット（reproduction_steps / test_data / evidence）を収集している
[ ] uat の fail にユーザー影響を明記している（業務担当者への影響）
[ ] UAT を「受入完了」と結論していない（検証支援の位置付けを逸脱していない）
[ ] エビデンスをステップ直後に evidence/{run_id}/{case_id}/ へ move 済み（raw 出力先に残骸なし）
[ ] executed_by / duration_sec / evidence を各エントリに埋めている
[ ] playwright-test 経路で認証フィクスチャを使ったとき、今の作業のログイン状態の置き場が残っていない（消せなければ、場所と消し方を引き渡しに書いた）
[ ] test-results.yaml を直接編集していない（返却のみ）
[ ] 機微情報（認証情報・個人情報）を actual / reason に生値で書いていない（evidence-policy.md 5 章）
```

## 7. automation: playwright-test の実走経路（実走の入口・MCP 経路と併存）

本章は `automation: playwright-test` のケースを実走する経路を定める。1〜5 章の Playwright MCP による業務シナリオ E2E（`automation: playwright`）とは**併存**し、既存の MCP・manual-assist 経路を置き換えない。各ケースの `automation` 値で経路を選ぶ。

### 7.1 前提（実走のみ・テストコードは生成しない）

- `fixtures.yaml`（`{base}/{target-slug}/fixtures.yaml`）と SUT テストコード（`test_root` 配下の `.spec.ts` / `playwright.config.ts` / フィクスチャ）が既に存在すること。これらの**生成は test-fixture（Phase 1.6）の責務**であり、本スキルは**実走のみ**行い SUT テストコードを生成・改変しない
- system / uat シナリオの前提（ログイン状態・シードデータ）は fixtures.yaml の**認証フィクスチャ（`type: auth`・storageState）**・**シードフィクスチャ（`type: seed`）**で再現する（規約は `${PACKAGE_DIR}/references/playwright-test.md`）

### 7.2 実行（Bash）とシナリオの再現

- 実走は [入口のスクリプト](../../../scripts/run/run-playwright.mjs) から行い、`npx playwright test` を直接起こさない（標準出力やレポートに、入力したパスワードとログイン状態が残るため）。引数・終了コード・トレースが要るときの手順は `${PACKAGE_DIR}/references/playwright-test.md` 2.2
- Playwright は node の実行であり `run_via_job.sh` ラッパーは不要

```bash
# 対象のシナリオを、認証済みのプロジェクトで実走する例
node "${PACKAGE_DIR}/scripts/run/run-playwright.mjs" run \
  --sut "<SUT の project= ルート>" --target "<target-slug>" --task "<作業 ID>" \
  --evidence "<{base}/{target-slug}/evidence/{run_id}/{case_id}>" --timeout-sec <timeout_sec> \
  -- tests/<対象シナリオ>.spec.ts --project=authenticated
```

- `--sut` と `--evidence` は絶対パス、`--task` は委譲で受け取った作業 ID（`task=`）。`--` の後ろは Playwright に渡す引数で、必要に応じて `-g <title>` も使う
- 終わったら、結果に `left` が無いことを確かめる。あれば、消せなかった場所と消し方を引き渡しに書く。ログイン状態と生の出力は読まず、エビデンスへ写さない
- 業務シナリオ（ログイン → 業務操作 → 結果確認 → ログアウト）の通し実行は `.spec.ts` に載っている前提で実走。ログインは認証フィクスチャの storageState 再利用により毎回再ログインせず再現する
- uat レベルの受入観点（4 章の導線・エラーメッセージ妥当性・業務データ成立性）は、`.spec.ts` のアサーションで機械判定できる範囲を実走で確認し、目視が要る観点は MCP 経路または manual-assist に委ねる旨を actual に明記

### 7.3 結果マッピングとエビデンス化

| 入口の `outcome` | ケース status |
|--------------|--------------|
| `passed` | `pass`（actual にシナリオ完遂を記録） |
| `failed` | `fail`（`tests[].errors` と失敗時の画像から 3 章の後続判断・defect を組み立てる。到達ステップを actual に記録）。`actual`・再現手順へ写す前に、誤りの文と件名に、パスワード・トークン・個人情報が残っていないかを見る（`${PACKAGE_DIR}/references/playwright-test.md` 2.2） |
| `not-run` / `timed-out` / `refused` | `blocked` + reason |
| `not-installed` | `skipped` + reason（7.4） |

- エビデンス: 入口が `evidence/{run_id}/{case_id}/` に置いた、選んだ項目だけの結果（`80_playwright-result.json`）と画面の画像（`81_screenshot.png`）。標準出力の `evidence` のパスを、そのまま実績に書く。標準出力・トレース・HTML レポートは保存しない（`${PACKAGE_DIR}/references/evidence-policy.md` 5.4）
- 前提不足で実走しないときも、必須の `executed_by` は選択した経路 `playwright-test` を示す。`status: skipped` と具体的な `reason` を併記し、実行・合格件数には含めない。
- `executed_by` は `playwright-test` を記録（`playwright-mcp` と混同しない）

### 7.4 SKIPPED 規範（実行手段不在時・偽装禁止）

- Playwright 本体・テストランナー（`@playwright/test`）が未導入、または `fixtures.yaml` / SUT テストコードが不在の場合は、実行を偽装せず当該ケースを `skipped` + reason で返す（`${PACKAGE_DIR}/references/execution-policy.md` 2 章・`playwright-test.md`）。「未実施」を「問題なし」と書かない
- UAT の pass をもって「受入完了」と結論しないのは MCP 経路と同じ（4 章・`test-levels.md` 6 章）。playwright-test 経路の pass も「受入観点シナリオが検証で成立した」ことを示すに留める

---

## 8. 関連 references

| 参照先 | 内容 |
|-------|------|
| `${PACKAGE_DIR}/references/execution-policy.md` | 中間結果返却フォーマット（4 章）・タイムアウト・テストデータ分離・環境安全・条件付き動的検証 |
| `${PACKAGE_DIR}/references/test-levels.md` | system / uat の定義・入口/出口基準・UAT 免責（6 章） |
| `${PACKAGE_DIR}/references/playwright-mcp.md` | MCP ツール・スクリーンショット filename 規約・条件待機 |
| `${PACKAGE_DIR}/references/data-locations.md` | エビデンス移送（5 章）・パス規約 |
| `${PACKAGE_DIR}/references/evidence-policy.md` | defect 3 点セット・機微情報マスキング |
| `${PACKAGE_DIR}/references/severity-policy.md` | severity 判定基準 |
| `${PACKAGE_DIR}/references/yaml-schema-results.md` | results / defect / status enum |
| `${PACKAGE_DIR}/references/retest-policy.md` | resume（中断 run の再開）判定 |
| `${PACKAGE_DIR}/references/playwright-test.md` | Playwright Test + fixtures.yaml（認証・シードフィクスチャ）の実行規約（7 章の playwright-test 実走経路） |
