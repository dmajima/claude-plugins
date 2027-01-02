# セキュリティ動的チェック手順（test-run-security 固有）

`test-run-security` が OWASP 観点の動的チェックを実行する際の固有手順。
実行共通規範・エビデンス要件・データ配置・severity 判定・機微情報マスキング・中間結果フォーマットは重複記載せず、`${PACKAGE_DIR}/references/` の各 SSOT を参照する（本ファイルは観点別チェックの実務と操作境界のみを扱う）。

---

## 0. 実行してよい操作 / 禁止操作の境界（最初に確認）

本スキルは「稼働中アプリの非破壊的な動的チェック」に限定される。実行前に必ず本境界を確認する。

### 0.1 実行してよい操作

- 承認済みケース（test-cases.yaml）に**記載された範囲**の確認操作（対象システム所有者の合意範囲内）
- 保護リソースへの未認証アクセス**可否の確認**（到達できるかの判定。到達後にデータを改変しない）
- HTTP ヘッダ・Cookie 属性・レスポンス内容の**観察**（`curl -I` / `browser_network_requests`）
- **無害な**検証用ペイロードの入力と、その**反射・エラー表示の観察**（下記 3 章の無害ペイロードのみ）
- エラーページ・HTML コメント・公開ディレクトリの**閲覧**

### 0.2 禁止操作（実行しない）

| 禁止 | 理由 |
|------|------|
| 実データの改変・削除・作成を伴う攻撃 | 破壊的操作。環境汚染・データ破壊のリスク |
| DoS・総当たり（ブルートフォース）・大量リクエスト | 可用性への破壊的影響 |
| 権限昇格の**実行**（他者データの実際の窃取・改変） | 到達可否の確認に留め、実害を発生させない |
| エクスプロイトの実証・攻撃連鎖 | ペネトレーションテストの領域（対象外。`${PACKAGE_DIR}/references/test-levels.md` 8 章） |
| 承認済みケースに記載のない対象・操作 | 所有者の合意範囲外 |
| 本番環境への実行 | 既定で禁止（`${PACKAGE_DIR}/references/execution-policy.md` 環境安全） |

- 禁止操作に該当する検証は**実施せず**、その旨を actual / reason に記録する（「未確認: 破壊的検証のため実施せず」等）
- 判断に迷う操作は実行せず、ケースの承認範囲を確認する（範囲外なら skipped + reason）

## 1. 前段: 環境・範囲・MCP の確認

1. 対象が**テスト環境**であることを確認する（本番 URL なら実行しない。test-levels.md 4.8 入口基準）
2. 実行対象が承認済みケースの範囲内であることを確認する
3. 本人の実行許可と MCP ゲート通過を確認する。run 中は Playwright MCP のロード状態を初回ブラウザ操作前に確認する。利用できなくなっていれば MCP が必要な未実行ケースを `skipped` + reason（MCP 未ロード）で返す（`${PACKAGE_DIR}/references/execution-policy.md` 条件付き動的検証）。承認範囲内の HTTP ヘッダ確認だけで完結する `automation: api` は、利用可能な `curl` または同等の許可済み HTTP クライアントで継続できる。`executed_by: api` として実際に使った手段を `actual` に記し、機微情報を除いて保存する

## 2. 観点別チェック手順

### 2.1 認証（未認証アクセス制御・認証エラー時の情報露出）

| チェック | 手順 | 欠陥の判断 |
|---------|------|-----------|
| 未認証アクセス制御 | ログアウト状態（または新規セッション）で保護 URL へ `browser_navigate`。到達可否を観察する | 未認証でも保護コンテンツに到達できる → fail（認可不備） |
| 認証エラー時の情報露出 | 誤った認証情報でログイン試行し、エラーメッセージを観察する | 「ユーザーが存在しない」等でアカウント有無を示唆する / 内部例外を露出する → fail |

- 到達可否の**確認**に留め、到達後にデータを操作しない（0.2 禁止操作）

### 2.2 セッション管理（ログアウト後の無効化・Cookie 属性）

| チェック | 手順 | 欠陥の判断 |
|---------|------|-----------|
| ログアウト後のセッション無効化 | ログイン → 保護 URL と、セッション Cookie の名前を記録（値は写さない） → ログアウト → 記録した保護 URL へ再アクセス（同一セッション） | ログアウト後もセッションが有効で保護コンテンツに到達 → fail（セッション残存） |
| Cookie 属性 | `browser_network_requests` のレスポンスヘッダ、または Bash `curl -I` で、`Set-Cookie` の名前と属性を観察する（値は写さない） | `Secure` / `HttpOnly` / `SameSite` の欠如 → fail |

Cookie 属性の確認コマンド例（Bash）:

```bash
# Set-Cookie 行の名前と属性を観察する。値は伏せて表示する（-k は自己署名証明書のテスト環境向け。読み取りのみ）
curl -sk -I "https://localhost:5001/login" | grep -i '^set-cookie:' | sed -E 's/=[^;]*/=********/'
# 期待: Secure; HttpOnly; SameSite=Lax|Strict 等が付与されていること
```

- セッション ID・Cookie 値そのものは機微情報。記録・報告時はマスクする（5 章）
- ログアウトの前後や、ログインの前後で比べるときも、値を写さず、「同じ・違う」「残っている・消えた」だけを記録する

### 2.3 入力検証（XSS 反射・SQL エラー露出・パストラバーサル基礎）

| チェック | 手順 | 欠陥の判断 |
|---------|------|-----------|
| XSS 反射確認 | 入力欄・クエリパラメータに**無害な**マーカー文字列を入力し、エスケープされずに反射・実行されるか観察する | 無害マーカーが HTML/JS として解釈される（`browser_handle_dialog` で無害 alert を検知等）→ fail |
| SQL エラーメッセージ露出 | 単一引用符等の境界文字を入力し、DB エラーメッセージがそのまま露出するか観察する | SQL 例外・スタックトレースが画面に露出 → fail（情報露出。実際のインジェクションは行わない） |
| パストラバーサル基礎 | ファイル参照パラメータに `../` 等の基礎パターンを入力し、想定外パスへ到達するか観察する | 範囲外ファイルの内容が返る兆候 → fail（内容の窃取・改変は行わず、到達兆候の観察に留める） |

**無害ペイロードの原則**:

- 破壊を伴わない検知用マーカーのみを用いる（例: XSS 検知は `alert()` のように**視覚的検知だけ**で副作用のない最小ペイロード。データ改変・外部送信・Cookie 窃取スクリプトは使わない）
- SQL・パストラバーサルは「エラー露出・到達兆候の**観察**」に留め、データ抽出・改変を行わない（0.2 禁止操作）
- 反射確認で使用したペイロード文字列はエビデンス・reproduction_steps に残す（再現のため。ただし機微情報は含めない）

### 2.4 セキュリティヘッダ（CSP・X-Frame-Options・HSTS 等）

`browser_network_requests` のレスポンスヘッダ、または Bash `curl -I` で主要セキュリティヘッダの有無・設定値を観察する。

```bash
# 主要セキュリティヘッダの観察（読み取りのみ）
curl -sk -I "https://localhost:5001/" | grep -iE '^(content-security-policy|x-frame-options|strict-transport-security|x-content-type-options|referrer-policy):'
```

| ヘッダ | 欠如/不備の例 |
|-------|-------------|
| `Content-Security-Policy` | 未設定 / `unsafe-inline` 等の緩い設定 |
| `X-Frame-Options` / CSP `frame-ancestors` | 未設定（クリックジャッキング耐性なし） |
| `Strict-Transport-Security`（HSTS） | 未設定（HTTPS 強制なし） |
| `X-Content-Type-Options: nosniff` | 未設定 |

- 欠如・不備は fail とし、`owasp_category` に該当カテゴリ（例: A05:2021 Security Misconfiguration）を記録する

### 2.5 情報露出（スタックトレース・コメント内機密・ディレクトリリスティング）

| チェック | 手順 | 欠陥の判断 |
|---------|------|-----------|
| エラーページのスタックトレース | 意図的にエラーを誘発（不正入力・存在しない URL）し、スタックトレース・内部パスが露出するか観察する | 詳細スタックトレース・フレームワーク内部情報の露出 → fail |
| コメント内機密 | ページ HTML ソース・JS のコメントに認証情報・内部 URL・TODO 等の機密が含まれるか観察する | 機密がコメントに残存 → fail（露出値はマスクして記録） |
| ディレクトリリスティング | 一般的な公開ディレクトリ（例: `/uploads/`）へアクセスし、一覧が表示されるか観察する | ディレクトリ一覧が閲覧可能 → fail |

## 3. 判定と severity

- 検出した欠陥は `status: fail` とし、`defect.extras.owasp_category` に該当カテゴリを記録する（フィールド定義は `${PACKAGE_DIR}/references/yaml-schema-results.md` 4 章）
- severity は**悪用可能性と影響範囲**で判定する。判定基準の SSOT は `${PACKAGE_DIR}/references/severity-policy.md` 4.2（OWASP 対応表。本ファイルに複製しない）
- 悪用の成立（実際に権限外データへ到達できた等）を確認できた場合は 1 段階の引き上げを検討し、理由を defect に記録する（severity-policy.md 4.2）
- 対象外領域（ペネトレーションテスト・SCA・SAST）は「未確認」として扱い「問題なし」と結論しない（test-levels.md 8 章。報告書側の未確認事項記載は report-format.md）

## 4. エビデンス

| エビデンス | 内容 |
|-----------|------|
| リクエスト/レスポンス記録 | 確認したヘッダ・Set-Cookie・エラーレスポンス（テキスト。機微情報マスク済み） |
| スクリーンショット | 未認証到達画面・エラー画面・反射結果等 |
| コンソールログ | XSS 検知時等の `browser_console_messages` テキスト |

- すべてステップ実行直後に `evidence/{run_id}/{case_id}/` へ move する（`${PACKAGE_DIR}/references/data-locations.md` 5 章）
- テキスト系エビデンスは**保存前に**機微情報を置換する（5 章）

## 5. 機微情報マスキング手順（本スキルは特に高頻度）

セキュリティテストのエビデンスは認証情報・トークン・セッション ID・個人情報を含む頻度が高い。マスク形式・対象・タイミングの SSOT は `${PACKAGE_DIR}/references/evidence-policy.md` 5 章。本スキルでの適用手順:

| タイミング | 手順 |
|-----------|------|
| テキストエビデンス保存時 | Set-Cookie 値・Authorization ヘッダ・トークン・パスワード・個人情報を、保存前にマスク形式（9 文字以上=先頭4+`****`+末尾4 / 8 文字以下=`********`）へ置換する |
| スクリーンショット | 機微情報が画面に表示される手順を避ける設計にする。表示が避けられない場合は当該領域を扱いに注意し、報告転載時にマスク画像へ差し替える |
| actual / reason / defect | マスク値のみを記載する。生値を書かない。マスクで再現に必要な情報が欠ける場合は「値の取得方法・格納場所」を reproduction_steps に記載する（evidence-policy.md 5.3） |

- 報告書への転載時マスクは必須（report-format.md）。本スキルは中間データ返却時点で既にマスク済みの値のみを渡す

## 6. 達成チェックリスト（返却前）

```
[ ] 実行環境がテスト環境であることを確認済み（本番でない）
[ ] 実行操作が承認済みケースの範囲内（所有者合意範囲内）に限定されている
[ ] 破壊的攻撃（実データ改変・削除・DoS・総当たり）を実行していない
[ ] XSS 等は無害ペイロードのみを使用し、データ改変・窃取を行っていない
[ ] fail に extras.owasp_category を記録している
[ ] severity を severity-policy.md 4.2（OWASP 対応表）で判定している（引き上げ時は理由を記録）
[ ] 対象外領域（ペネトレーションテスト・SCA・SAST）を「未確認」とし「問題なし」と書いていない
[ ] エビデンスの機微情報をマスク済み（テキストは保存前に置換）
[ ] actual / reason / defect に機微情報の生値を書いていない（Playwright Test の誤りの文と件名を写す前に、値が残っていないことを見た）
[ ] fail に defect 3 点セット（reproduction_steps / test_data / evidence）を収集している
[ ] 探索開始時の「中止」を除き、scope の全ケースに 1 エントリを返している（skipped/blocked は reason 付き）
[ ] executed_by / evidence を各エントリに埋めている
[ ] playwright-test 経路で認証フィクスチャを使ったとき、今の作業のログイン状態の置き場が残っていない（消せなければ、場所と消し方を引き渡しに書いた）
[ ] test-results.yaml を直接編集していない（返却のみ）
```

## 7. automation: playwright-test の実走経路（認証フィクスチャ storageState・MCP 経路と併存）

本章は `automation: playwright-test` のケースを実走する経路を定める。0〜6 章の Playwright MCP + `curl` による動的チェック（`automation: playwright`）とは**併存**し、既存の MCP・`curl`・manual-assist 経路を置き換えない。0 章の実行してよい操作 / 禁止操作の境界（非破壊のみ）は playwright-test 経路でも**不変**で適用する。各ケースの `automation` 値で経路を選ぶ。

### 7.1 前提（実走のみ・テストコードは生成しない）

- `fixtures.yaml`（`{base}/{target-slug}/fixtures.yaml`）と SUT テストコード（`test_root` 配下の `.spec.ts` / `playwright.config.ts` / フィクスチャ）が既に存在すること。これらの**生成は test-fixture（Phase 1.6）の責務**であり、本スキルは**実走のみ**を行い SUT テストコードを生成・改変しない
- 認証状態別の検証には fixtures.yaml の**認証フィクスチャ（`type: auth`・storageState）**を用いる（規約は `${PACKAGE_DIR}/references/playwright-test.md` 3.1）

### 7.2 認証フィクスチャ（storageState）を用いた認証済み / 未認証の切替テスト

`playwright.config.ts` の `projects` を用いて、同一のセキュリティ観点テストを**認証済み context** と**未認証 context** の 2 状態で実走し、挙動差を検証する。

| context | 構成 | 用途 |
|---------|------|------|
| 認証済み | 本体プロジェクトの `use.storageState`（auth フィクスチャが `auth.setup.ts` で保存した storageState を再利用） | 認証前提の機能が正しく利用でき、権限境界が保たれるか |
| 未認証 | storageState を与えないプロジェクト（新規 context・ログインなし。設定例は `${PACKAGE_DIR}/references/playwright-test.md` 2.1 の `unauthenticated`） | 保護リソースへ未認証で到達できてしまわないか（認可不備の検出） |

- **未認証アクセス制御**（2.1）: 未認証 context で保護 URL へアクセスし、到達できず（リダイレクト / 401 / 403 等）が期待どおりか検証する。認証済み context では正しく到達できることを対で確認する。**到達可否の観察に留め、到達後にデータを改変しない**（0.2 禁止操作は不変）
- **セッション無効化**（2.2）: storageState を意図的に無効化（期限切れ / ログアウト相当）した context で保護 URL への再アクセスが遮断されるかを検証する
- **Cookie 属性・セッション ID・トークン**（2.2）: 値を `expect` や件名に渡さず、名前・属性・真偽だけを比べる。Cookie を丸ごと比べる書き方は、不合格のときに値が誤りの文に出る。SUT の spec がその書き方なら、test-fixture での直しを引き渡しに書く（書き方は `${PACKAGE_DIR}/skills/test-fixture/references/fixture-patterns.md` 1.4）
- ロール別（admin / general 等）storageState が fixtures.yaml にある場合は、権限に応じた到達可否の差（水平 / 垂直権限境界）を context を切替えて確認する。**他者データの実際の窃取・改変は行わず、到達可否の確認に留める**（0.2）
- storageState は**セッショントークンを含む機微情報**。エビデンス・reproduction_steps では値をマスクし、生値を書かない（5 章）

### 7.3 実行（Bash）とエビデンス化

- 実走は [入口のスクリプト](../../../scripts/run/run-playwright.mjs) から行い、`npx playwright test` を直接起こさない（標準出力やレポートに、入力したパスワードとログイン状態が残るため）。引数・終了コード・トレースが要るときの手順は `${PACKAGE_DIR}/references/playwright-test.md` 2.2
- 認証済み / 未認証は `--project=` で切替える。プロジェクト名は、先に SUT の `playwright.config.ts` で確かめる（無い名前を渡すと、全てのテストが動かない）。未認証のプロジェクトが無ければ、`blocked` + reason とし、test-fixture での追加を案内する。Playwright は node の実行であり `run_via_job.sh` ラッパーは不要

```bash
# 認証済みと未認証のプロジェクトで、同じ保護アクセス確認の spec を実走する例
node "${PACKAGE_DIR}/scripts/run/run-playwright.mjs" run \
  --sut "<SUT の project= ルート>" --target "<target-slug>" --task "<作業 ID>" \
  --evidence "<{base}/{target-slug}/evidence/{run_id}/{case_id}>" --timeout-sec <timeout_sec> \
  -- tests/<対象>.access.spec.ts --project=authenticated --project=unauthenticated
```

- `--sut` と `--evidence` は絶対パス、`--task` は委譲で受け取った作業 ID（`task=`）。`--` の後ろは Playwright に渡す引数で、必要に応じて `-g <title>` も使う
- 終わったら、結果に `left` が無いことを確かめる。あれば、消せなかった場所と消し方を引き渡しに書く。ログイン状態と生の出力は読まず、エビデンスへ写さない

| 入口の `outcome` | ケース status |
|--------------|--------------|
| `passed`（期待どおりの認可挙動。未認証は遮断・認証済みは到達） | `pass` |
| `failed`（未認証で保護リソースに到達等の欠陥を検出） | `fail`（`extras.owasp_category` を記録・severity は severity-policy.md 4.2・`tests[].errors` と失敗時の画像から 3 点セットを組み立てる）。`actual`・再現手順へ写す前に、誤りの文と件名に、パスワード・トークン・個人情報が残っていないかを見る（`${PACKAGE_DIR}/references/playwright-test.md` 2.2） |
| `not-run` / `timed-out` / `refused` | `blocked` + reason |
| `not-installed` | `skipped` + reason（7.4） |

- エビデンス: 入口が `evidence/{run_id}/{case_id}/` に置いた、選んだ項目だけの結果（`80_playwright-result.json`）と画面の画像（`81_screenshot.png`）。標準出力の `evidence` のパスを、そのまま実績に書く。標準出力・トレース・HTML レポートは保存しない（`${PACKAGE_DIR}/references/evidence-policy.md` 5.4）。ほかの記録を残す場合は、保存前にトークン・Set-Cookie 等の機微情報をマスクする（5 章）
- 前提不足で実走しないときも、必須の `executed_by` は選択した経路 `playwright-test` を示す。`status: skipped` と具体的な `reason` を併記し、実行・合格件数には含めない。
- `executed_by` は `playwright-test` を記録する（`playwright-mcp` と混同しない）

### 7.4 SKIPPED 規範（実行手段不在時・偽装禁止）

- Playwright 本体・テストランナー（`@playwright/test`）が未導入、または `fixtures.yaml`（認証フィクスチャ）/ SUT テストコードが不在の場合は、実行を偽装せず当該ケースを `skipped` + reason で返す（`${PACKAGE_DIR}/references/execution-policy.md` 2 章・`playwright-test.md`）。「未実施」を「問題なし」と書かない
- 対象外領域（ペネトレーションテスト・SCA・SAST）を playwright-test 経路の pass で「問題なし」と結論しないのは MCP 経路と同じ（3 章・`test-levels.md` 8 章）

---

## 8. 関連 references

| 参照先 | 内容 |
|-------|------|
| `${PACKAGE_DIR}/references/test-levels.md` | security の定義・入口/出口基準・スコープ境界（8 章） |
| `${PACKAGE_DIR}/references/severity-policy.md` | 4.2 セキュリティテストの severity 判定（OWASP 対応表） |
| `${PACKAGE_DIR}/references/evidence-policy.md` | fail 時 defect 3 点セット・機微情報マスキング（5 章） |
| `${PACKAGE_DIR}/references/execution-policy.md` | 中間結果返却フォーマット（4 章）・環境安全・条件付き動的検証 |
| `${PACKAGE_DIR}/references/playwright-mcp.md` | browser_network_requests / browser_handle_dialog・エビデンス出力 |
| `${PACKAGE_DIR}/references/data-locations.md` | エビデンス移送（5 章）・パス規約 |
| `${PACKAGE_DIR}/references/yaml-schema-results.md` | results / defect / extras（owasp_category） |
| `${PACKAGE_DIR}/references/playwright-test.md` | Playwright Test + fixtures.yaml（認証フィクスチャ storageState）の実行規約（7 章の playwright-test 実走経路） |
