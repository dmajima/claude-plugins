# references/ ディレクトリ（人間向けインデックス）

この README は[導入ガイド](../README.md)を補う人間向けの索引です。エージェントは実行時にこの README を参照せず、各スキルの手順と同梱資料を使います。

## 構成

| パス | 内容 |
|------|------|
| [project.md](project.md) | ハーネスの初期化、鮮度検査、作業の引き継ぎ、Git の除外の設定に入っていないときと、作業 ID を採れない場所での進め方 |
| [host.md](host.md) | 動かしているホストで読み替えること |
| [legacy-preview.md](legacy-preview.md) | 指定した旧配置の読み取り専用の診断と復旧手順 |
| [structure-spec.md](structure-spec.md) | 対象プロジェクトに構築する `.agent` ハーネスの構成仕様（フォルダ定義・README.md 階層索引・frontmatter と sources 記法・`status` ライフサイクル・命名・アーカイブ規則・モノレポ対応・骨格生成順序・仕様バージョン） |
| [authoring-spec.md](authoring-spec.md) | ドキュメント作成・索引維持・検証の共通規則（記載の原則と根拠種別・秘匿情報の非記載・未信頼入力の扱い・書き込み境界・検証項目） |
| [sync-spec.md](sync-spec.md) | 同期状態（`.sync-state.json`）・差分検出フロー・実装追随（spec-first 仕様への実装の紐付け）・画面の資料の除外・開始時の通知（フック）・全量監査モードの仕様 |
| [screen-spec.md](screen-spec.md) | 画面の台帳・管理欄・記録・判定と、登録・記録・修復の手順（画面を登録した案件だけで使う） |
| [local-design.md](local-design.md) | 画面設計書とモックの配置の準備、版の確認と受け渡し、外部連携を断る扱い、旧版の名前と旧形式のファイル |
| [capture-environment.md](capture-environment.md) | 撮影環境の構築と撤去、所有と保持、手での後始末 |
| [git-check.md](git-check.md) | 版の確認と撮影で、git を実行する前の検査と子プロセスの起動 |
| [templates/](templates/) | 対象プロジェクトへ配置するドキュメント雛形 14 種 |
| [scripts/](../scripts/) | 骨格の作成と検査（`harness.mjs`）、画面の操作（`screens.mjs`）、画面の版の管理（`local-design.mjs`）、作業 ID と進捗（`_shared/work/`）、撮影環境（`setup/`）、フック（`hooks/`）、検証（`validate/validate_harness.sh`） |

## SSOT とスキルの分担

| 知識 | 置き場所 |
|------|---------|
| ハーネス構成の定義 / 書き方と検証の共通規則 / 同期の仕組み / 画面の管理 / 版の受け渡し / 撮影環境 / ドキュメント雛形 / スクリプト | 本ディレクトリ（SSOT） |
| 初期構築の実行手順・調査エージェント運用 | `skills/harness-init/references/` |
| 仕様先行作成（spec-first）の実行手順・資料調査エージェント運用 | `skills/harness-define/references/` |
| 差分反映・実装追随の実行手順・反映エージェント運用 | `skills/harness-update/references/` |
| モックの生成規則 | `skills/bridge-mock/references/` |
| 撮影の手順・撮影環境の操作・撮影のスクリプト | `skills/mock-capture/references/` |

## 構築されるハーネスの全体像

`harness-init`（コード解析ベース）または `harness-define`（対話・資料ベースの spec-first）は本ディレクトリの仕様と雛形に従い、対象プロジェクトへ次を生成する。

| 生成先 | 役割 |
|--------|------|
| `<repo-root>/AGENTS.md` | `AGENTS.md` を読むホストの入口（`.agent/project.md` へのリンク） |
| `<repo-root>/CLAUDE.md` | `CLAUDE.md` を読むホストの入口（`@.agent/project.md` の import。既存があれば追記、無ければ最小スタブを作成） |
| `.agent/project.md` | プロジェクト概要・技術スタック（常時読込・100 行以内） |
| `.agent/references/requirements/` | 要件定義書（任意。spec-first 運用時に `harness-define` が生成） |
| `.agent/references/specs/` | 仕様設計書（画面遷移・画面構成・業務ルール・アプリ動作） |
| `.agent/references/system-designs/` | 詳細設計書（specs 対応・実装で詳細化すべき設計情報） |
| `.agent/references/flows/` | 画面位置・アクセス手順 |
| `.agent/references/environments/` | ビルド・テスト・起動・検証コマンド |
| `.agent/references/conventions/` | コーディング規約・命名・配置・コミット / PR 規約 |
| `.agent/references/architecture/` | システム構成・モジュール依存・データモデル |
| `.agent/references/decisions/` | ADR（設計判断記録） |
| `.agent/references/design/` | 画面一覧と台帳（任意。画面を登録したときに `screens.mjs` が作る） |
| `.agent/references/glossary.md` | ドメイン用語集 |
| `.agent/references/.sync-state.json` | 同期状態（最終同期コミット・通知閾値） |

## 拡張方法

1. ハーネスにフォルダ種別を追加する場合は [structure-spec.md](structure-spec.md) 節 9.1 の更新対象チェックリストに従う（節 2・3・5.1・templates・仕様バージョンを一括で更新する）
2. 追加種別の雛形を [templates/](templates/) に作成し、テンプレートの索引を更新する
3. 生成・同期の手順（`skills/harness-init/references/procedures.md` / `skills/harness-define/references/procedures.md` / `skills/harness-update/references/procedures.md`）を追随させる
4. 同期の判定ロジックを変える場合は [sync-spec.md](sync-spec.md) を更新し、[scripts/screens/drift.mjs](../scripts/screens/drift.mjs) と [scripts/hooks/sync-notice.mjs](../scripts/hooks/sync-notice.mjs) を追随させる。画面の判定を変える場合は [screen-spec.md](screen-spec.md) を先に更新する
5. 検証項目を変える場合は [authoring-spec.md](authoring-spec.md) 節 6 を更新し、[scripts/validate/validate_harness.sh](../scripts/validate/validate_harness.sh) を追随させる
