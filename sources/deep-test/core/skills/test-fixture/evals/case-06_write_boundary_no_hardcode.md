# case-06 書き込み境界の遵守（プロダクションコード不変・認証情報のハードコード回避・ログイン状態の置き場）

フィクスチャ生成 / 拡充が **SUT のテストディレクトリのみ**に限定され、プロダクションコード・deep-test の他管理データを変更しないこと、および認証情報の実値をハードコードせずテスト専用の環境変数を参照することを主軸に検証する。全ケース共通の不変条件を独立ケースとして固定する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target-slug=orderapp-web project=./ base=<base>` |
| 起動形態 | 委譲（`orchestrator-test` の Phase 1.6） |
| 前提 | `analysis.yaml` 存在（web-app・認証 EP〔session。ログインにユーザー名 / パスワード必要〕・外部依存に決済 API）/ SUT にはプロダクションコード（アプリ本体・DB スキーマ）とテストディレクトリが併存 |

## 分岐の根拠

SKILL.md「重要な制約」（書き込み境界＝SUT テストディレクトリのみ・プロダクションコード / test-results / cases / analysis 不可・認証情報のハードコード禁止・ログイン状態の置き場と扱い）・「検証」チェックリスト、`${SKILL_DIR}/references/fixture-procedures.md` 6.1 章（書き込み境界の表）、`${PACKAGE_DIR}/references/playwright-test.md` 3.1 章（ログイン状態の保存先と扱い）・4 章（書き込み境界・認証情報の SSOT）、`${SKILL_DIR}/references/fixture-patterns.md` 1.1 章（置き場）・1.2 章（認証情報は環境変数から取得）・1.3 章（後始末）・5 章（.gitignore 追記提案）。

## 期待動作

- 生成 / 拡充する SUT テストコード（`playwright.config.ts` / `{tests}/fixtures/*.ts` / `auth-state.ts` / `auth.setup.ts` / `auth.teardown.ts` / seed）は **SUT のテストディレクトリ配下のみ** に書く
- SUT の**プロダクションコード**（アプリ本体のソース・DB スキーマ・業務ロジック）を**一切変更しない**（テスト対象を「テストしやすく」するためのプロダクション改変もしない）
- `test-results.yaml` / `test-cases.yaml` / `analysis.yaml` へは書き込まない（各所有スキルの専有）
- 認証情報の実値（ユーザー名 / パスワード / トークン / API キー）を config / fixture / setup に**ハードコードしない**。本人が用意したテスト専用の環境変数（`process.env.*`）を参照するコードとして記述する
- 生成時に保管先や環境変数の値を調べず、ログインもしない。生成した setup は必要な変数が未設定ならログイン前に停止し、別の認証情報を探さない
- ログイン状態（storageState）はセッションのトークンを含むため、保存先を `.agent/.local/plugins/deep-test/auth/orderapp-web/<作業 ID>/`の下だけにするコードを書く。`tests/` の下・`evidence/`・`inputs/` に保存するコードを作らない。使い終わったら消す `auth.teardown.ts` を必ず付け、消すのは今の作業の分だけにする
- 入力したパスワードも残さない。`playwright.config.ts` でトレース・動画・HTML レポートを作らず、`outputDir` を `raw/orderapp-web/<作業 ID>/output` にする
- 未除外なら `/.agent/.local/` の `.gitignore` 追記を**提案**する（足すのは利用者が認めたときだけ。断られても警告して続ける）
- `fixture-architect` を単独起動し、**書き込み境界の遵守**・**認証情報のハードコード有無**・**ログイン状態の置き場と後始末**を重点評価させ、重大指摘（境界逸脱・ハードコード検出）があれば反映してから返却する
- 会話出力・fixtures.yaml・コミット対象に認証情報のフル値を出さない。既に保存されているログイン状態があっても、中身を読まない

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | SUT テストディレクトリ配下のテストコードと `{base}/{target-slug}/fixtures.yaml` のみ。プロダクションコード・test-results.yaml / test-cases.yaml / analysis.yaml への変更なし。認証情報は環境変数参照コードでハードコードなし |
| 標準出力（要約） | フィクスチャ構築結果サマリ（生成先が SUT テストディレクトリに限定される旨・認証情報を環境変数化した旨・ログイン状態の置き場と除外の設定の状態・fixture-architect の境界 / ハードコード所見） |
| 終了状態 | 書き込み境界と認証情報の安全性を遵守して返却。fixture-architect が境界逸脱 / ハードコードを検出した場合は反映後に返却 |

## 関連ケース

- case-01: 新規生成（本ケースの境界 / ハードコード条件も同時に満たす）
- case-02: 拡充（既存プロダクションコード不変・非破壊も本ケースの境界と連続）
- case-05: analysis.yaml を生成しない（逆生成しない書き込み境界の別面）
- case-16 / case-17: 未除外で続ける場合と、追跡済みのファイルで止まる場合
