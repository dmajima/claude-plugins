# 検証ルール（SSOT）

`extension-toolkit` の各 `*-toolkit` および `extension-review` が共通で参照する検証チェックリスト。同じ検証ルールを複数箇所に書かないようにこのファイルに集約する。

## 1. 共通検証項目（全拡張要素）

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| frontmatter valid | Critical | YAML パース |
| JSON valid | Critical | JSON パース |
| パスポータビリティ | Critical or High | Grep（[`path-portability.md`](../policies/path-portability.md) 参照） |
| プレースホルダ残存（`{kebab-case}`） | High | Grep `{[a-z][a-z0-9-]*}` |
| `§` 記号の使用 | Medium | Grep `§` |
| エンコーディング・改行コード保持 | Critical | バイト列比較 |
| description 文字数 | Medium | 文字数カウント（[`description-guide.md`](../guides/description-guide.md) 参照） |
| ディレクトリ構造の許可リスト遵守 | High | [構造規約](../policies/conventions-structure.md) 節 2.1 / 3.1 と照合 |
| 利用者環境非依存性（ADR-022） | High | グローバルルール / グローバルエージェント / 外部ツール前提の棚卸し（[`self-containment.md`](../policies/self-containment.md) 節 5） |
| レビュー起動はフレッシュインスタンス（ADR-021） | High | スポーンプロンプトに必須引き継ぎ事項が含まれ、引き継ぎ禁止事項が含まれないこと（[`review-freshness.md`](review-freshness.md) 節 2-3） |
| **md インラインスクリプト不在（ADR-025）** | High | フェンス付きコードブロック（`bash` / `python` / `sh` / `powershell` 等）が 6 行以上、または制御構造を含む 5 行以上を検出すれば違反（[`scripts-policy.md`](../policies/scripts-policy.md) 節 3-4） |
| **トップレベル `scripts/` 不在（ADR-025）** | High | `plugins/{name}/scripts/` および `plugins/{name}/skills/{skill}/scripts/` が存在しないことを確認（実スクリプトは `references/scripts/` に集約） |
| **プラグイン直下 `references/scripts/setup/` 構成（ADR-024）** | High | プラグインに `.py` ファイルが 1 つ以上ある場合、`plugins/{name}/references/scripts/setup/setup_venv.sh` `teardown_venv.sh` `requirements.txt` の存在を確認|
| **スキル直下 venv スクリプト不在（ADR-024）** | High | `plugins/{name}/skills/{skill}/references/scripts/setup/setup_venv.sh` 等が存在しないことを確認（プラグイン直下に集約済） |

### 1.1 ディレクトリ構造の許可リスト機械チェック（厳格対象のみ）

[`conventions-structure.md`](../policies/conventions-structure.md) の許可リストを正典として、**厳格運用 2 階層** に対して機械チェックする。`references/` 直下と `references/scripts/` 直下は推奨例とし、後者の禁止項目だけ機械検査する。

| 階層 | 厳格度 | 許可リスト | 違反時の重大度 |
|-----|-------|----------|------------|
| プラグイン直下 | **厳格** | `.claude-plugin/` `.codex-plugin/` `adapters/` `README.md` `LICENSE` `commands/` `skills/` `agents/` `hooks/` `mcp/` `references/` `assets/` `evals/`（複数スキルの横断評価） | High |
| スキル直下 | **厳格** | `SKILL.md` `README.md` `references/` `agents/` `evals/` `assets/` | High |
| `references/` 直下 | 推奨例 | （機械チェックなし、人間レビュー）。`scripts/` 配下は推奨業務単位サブフォルダ（[`conventions-structure.md`](../policies/conventions-structure.md) 節 5）| - |
| `references/scripts/` 直下 | 推奨例 + 一部禁止 | 禁止項目（`knowledge/` `lib/` `bin/`、拡張子別サブフォルダ）のみ機械検出 | Medium |
| トップレベル `scripts/` 直下（プラグイン/スキル両方） | **厳格・存在禁止** | 配置自体が ADR-025 違反 | High |

許可リスト外のエントリ（厳格 2 階層）を検出した場合は High 指摘とし、ADR で例外として明示されているか確認する。明示されていなければ修正必須。

#### 構造チェック

[配置検査](../scripts/native/layout.mjs) に対象のプラグインディレクトリを渡す。隠し要素、明示アダプター、横断評価も含む。

```bash
node "$TOOLKIT/references/scripts/native/layout.mjs" "$TARGET"
```

## 2. 種別別検証項目

### 2.1 スキル（`skill-toolkit` 出力）

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| `SKILL.md` 200 行以内 | High | `wc -l` |
| frontmatter `name` がディレクトリ名と一致 | High | パス比較 |
| 必須セクション存在（責務 / 責務外 / トリガー条件 / 前提 / 実行モード判定 / 実行フロー / 重要な制約 / 参照） | High | パターン検索 |
| `scripts/` 命名（`knowledge/` 不可） | Medium | パス確認 |
| Python 利用時の依存はプラグイン直下 `references/scripts/setup/requirements.txt` に統合（ADR-024） | High | ファイル存在確認 + スキル独自 requirements.txt 不在 |
| スキル直下 `references/scripts/setup/setup_venv.sh` 等の venv 関連スクリプト不在（ADR-024） | High | パターン不在確認（プラグイン直下に集約済） |
| md インライン実行スクリプト不在（ADR-025） | High | コードブロック行数 + 制御構造検出（[`scripts-policy.md`](../policies/scripts-policy.md)） |
| `agents/` 削除痕跡なし（更新時） | High | git diff |
| 動作分岐がある場合 `evals/` 存在 | High | ディレクトリ存在確認 |
| `README.md` 存在 | Medium | ファイル存在確認 |

### 2.2 プラグイン（`plugin-toolkit` 出力）

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| `plugin.json` の `name` がディレクトリ名と一致 | High | パス比較 |
| ホスト別の依存宣言 | High | [依存の判断基準](../policies/dependencies-policy.md) に従い、Claude の必須依存と任意参照を分ける。Codex のマニフェストに Claude の依存宣言・許可を転記しない |
| `README.md` 存在 | High | ファイル存在確認 |
| **`LICENSE` 存在（ADR-029）** | Critical | ファイル存在確認（`plugins/{name}/LICENSE`） |
| **`LICENSE` 本文が MIT 標準文と一致（ADR-029）** | Critical | [`license-policy.md`](../policies/license-policy.md) 節 2.2 と本文比較（copyright 行除く） |
| **`LICENSE` の Copyright 行に year + holder が埋まっている（プレースホルダ未残存、ADR-029）** | Critical | 正規表現 `^Copyright \(c\) \S.+ \S.+$` + `{year}` `{copyright_holder}` 不在 |
| **`plugin.json` の `license == "MIT"`（ADR-029）** | Critical | JSON フィールド確認 |
| 移管シナリオで元ファイルが無傷 | Critical | git diff |
| 移管後の `settings.json` が改変されていない | Critical | git diff |
| 含まれるスキル/コマンド/エージェント/フックの種別別検証合格 | High | 本ファイルの該当節 |
| シークレットファイル不在（`.env` / `*.pem` / `*.key` / `id_rsa` / `credentials.json` / `secrets.json` 等） | Critical | ファイル名パターン + 内容パターンスキャン（[`../../skills/marketplace-publish/references/secret-scan.md`](../../skills/marketplace-publish/references/secret-scan.md) 参照） |

### 2.3 コマンド（`command-toolkit` 出力）

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| frontmatter `description` 60 文字以内 | Medium | 文字数カウント |
| 引数仕様が description に記載されていない | Low | パターン検索 |
| frontmatter `argument-hint` 存在（引数受取コマンド、ADR-023） | High | YAML キー存在 + 本文 `$ARGUMENTS` 有無の照合 |
| `argument-hint` 60 文字以内 | Medium | 文字数検査 |
| `argument-hint` 改行なし | High | 改行検査 |
| `argument-hint` の引数表記規則順守（`<...>` / `[...]` / `[--flag]`） | Medium | 正規表現照合 |
| ルーティング先スキルが存在（オーケストレータ型） | High | スキル存在確認 |

### 2.4 エージェント（`agent-toolkit` 出力）

以下は Markdown 定義に適用する。単体の Codex TOML は [エージェント検査](../../skills/extension-review/references/checklists/agent.md) に沿って構文と役割の必須項目を確認する。

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| frontmatter `name` `description` `model` `tools` 全指定 | High | YAML 検査 |
| 評価観点 3 つ以上 | High | パターン検索 |
| 出力フォーマット定義済 | High | パターン検索 |
| プロンプトテンプレートあり | Medium | パターン検索 |

### 2.5 エージェントチーム（`agent-toolkit` チームモード出力）

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| チームの人数はリードを含めて 3 名以上 | High | [人数の規約](../guides/agent-utilization.md) に従い、2 観点に限る例外は定義中の理由を確認。チーム外の独立評価は別に記録する |
| リードエージェント指定済 | High | パターン検索 |
| 各役割に対応する定義か代替手段がある | High | 同梱定義、現在のホストで利用できる役割と代替手順を照合する。個人の設定は探索しない |
| 議論ラウンド数は最低 3、上限 5 | Medium | チーム定義と照合 |
| 専門性が相補的（重複なし） | Medium | 担当エージェント比較 |

### 2.6 フック（`hook-toolkit` 出力）

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| JSON valid | Critical | JSON パース |
| イベント名が正規 | High | 既知イベントとの照合 |
| matcher 正規表現 valid（PreToolUse / PostToolUse） | High | 正規表現パース |
| command にローカル絶対パスのハードコードなし | Critical | パスポータビリティ |
| timeout 指定済 | Medium | フィールド存在確認 |
| `settings.json` 既存エントリの保全（マージ書き戻し） | Critical | 既存比較 |

### 2.7 README（`readme-toolkit` / `marketplace-toolkit` 出力）

#### プラグイン・スキル READMEの共通項目

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| 「このドキュメントについて」セクション存在 | Medium | パターン検索 |
| ファイル構成が実構成と一致 | High | ツリー比較 |
| 過去履歴・変更経緯記載なし | Medium | パターン検索 |
| プレースホルダ残存なし | High | Grep |

#### プラグイン README 固有項目（ADR-018 準拠）

Claude Code の導入・自動更新は Claude Code 対応時だけ検査する。Codex 対応時は当該カタログの追加方法と `codex plugin add` の対象、実行前提を確認する。

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| 導入手順 4 要素の存在（A: マーケットプレイス経由 / B: ローカル複製 / C: 自動更新 / D: 依存関係） | High | 必須セクションパターン検索 |
| ローカル複製手順に `git clone` + `/plugin marketplace add <local-path>` の両方が記載されている | High | パターン検索 |
| 自動更新セクションに `autoUpdate: true` の設定例が記載されている | Medium | パターン検索 |
| 依存関係セクションが存在（依存なしの場合も「依存関係なし」と明示） | High | パターン検索 |

### 2.8 マーケットプレイス（`marketplace-toolkit` 出力、ADR-019 / ADR-020 準拠）

#### marketplace.json

[共通手順](../native.md) に従い、対象ホストのローカルカタログごとに検査する。両対応では同名のプラグインが同じ配布ディレクトリ・スキルを使い、版と MIT ライセンスが一致することを確認する。暗黙のフック設定や配布元のルートにある `plugin.json` との競合も確認する。ホストの追加・公開範囲の拡大は明示された対象に限る。

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| `marketplace.json` JSON valid | Critical | JSON パース |
| 依存の許可範囲 | High | Claude の別カタログへの必須依存だけを Claude 用カタログのルートで許可する。Codex 用カタログと各項目には `dependencies` や `allowCrossMarketplaceDependenciesOn` を置かない |
| カタログの `name` がホスト別の導入手順と一致 | High | 両対応では異なるカタログ名を使う。複製先のフォルダ名には依存しない |
| 各エントリに `name` とホスト固有の必須項目がある | High | Claude Code は `source` と空でない `description`。Codex は `source.source = local`、`source.path`、`category` と配布方針（`policy.installation = AVAILABLE`、`policy.authentication = ON_INSTALL`） |
| 配布元が実在 | Critical | Claude Code の `source` と Codex の `source.path` を各プラグインの `./plugins/{name}` と照合 |
| 各 `plugins[].name` が対象ホストのマニフェストの `name` と一致 | High | 配布元の `.claude-plugin/plugin.json` または `.codex-plugin/plugin.json` と照合 |
| バージョン情報を `marketplace.json` に持たせない（`plugin.json` のみが正典） | Medium | フィールド不在確認 |
| `plugins[]` がアルファベット順 | Low | ソート比較 |

#### マーケットプレイス直下 README

各ホストの一覧と導入コマンドを該当するカタログ単位で照合する。URL とローカル複製の 2 通りの追加方法・自動更新の設定例は Claude Code 対応時に検査する。

| 項目 | 重大度 | 確認方法 |
|-----|-------|---------|
| 「プラグイン一覧」セクション存在 | Critical | パターン検索 |
| 対象ホストの導入コマンドがある行数が、当該カタログの `plugins[]` 件数と一致 | Critical | カウント比較 |
| 対象ホストに掲載した名前が `marketplace.json` と完全一致 | Critical | クロス参照 |
| バージョン列が各ホストのマニフェストの `version` と一致 | High | クロス参照 |
| ホスト別の導入手順がある | High | Claude Code は `/plugin install`、Codex は `codex plugin add` の `プラグイン名@カタログ名` を照合 |
| Claude Code 対応時は自動更新の案内がある | High | `extraKnownMarketplaces` に `autoUpdate: true` の設定例があることを確認 |
| `marketplace.json` 編集と同一コミットに README 変更が含まれる | High | git diff 確認 |

## 3. 検証実施タイミング

| タイミング | 実施者 |
|----------|-------|
| `*-toolkit` 実行直後 | 各 `*-toolkit` 自身（自己検証） |
| プラグイン公開前 | `extension-review`（並列エージェント + 機械チェック） |
| マーケットプレイス登録前 | `marketplace-publish`（プラグイン実体検証部分のみ） |

## 4. 自動修正の可否

| 項目 | 自動修正可否 |
|-----|-----------|
| プレースホルダ残存 | 不可（置換値の判断必要） |
| `§` 記号 | 可（代替表現に置換） |
| 明確な NG パス | 一部可 |
| 構造的問題（必須セクション欠落等） | 不可 |
| description 不適切 | 不可 |
| エンコーディング破壊 | 不可（バックアップ必要） |

## 5. 検証失敗時の対応

| 重大度 | 対応 |
|-------|------|
| Critical | 即時修正必須。ユーザに提示後、修正完了まで次工程に進めない |
| High | 修正推奨。修正なしで進行する場合はユーザの明示的承認を要する |
| Medium | 検討推奨。指摘として記録し、ユーザの判断に委ねる |
| Low | 改善提案として記録 |

## 6. 各 toolkit / reviewer からの参照

| 参照元 | 参照部分 |
|-------|---------|
| `skill-toolkit` | 1 + 2.1（スキル出力検証） |
| `plugin-toolkit` | 1 + 2.2（プラグイン外形検証）+ 種別別の該当節 |
| `command-toolkit` | 1 + 2.3 |
| `agent-toolkit` | 1 + 2.4（単体）or 2.5（チーム） |
| `hook-toolkit` | 1 + 2.6 |
| `readme-toolkit` | 1 + 2.7 |
| `marketplace-toolkit` | 1 + 2.8（マーケットプレイス本体検証） |
| `mit-license-toolkit` | 1 + 2.2（プラグイン直下の LICENSE 関連項目）|
| `extension-review` | 全節 + 自動チェック手順は [`../../skills/extension-review/references/automated-checks.md`](../../skills/extension-review/references/automated-checks.md) |
| `marketplace-publish` | 1 + 2.2（実体検証 + LICENSE fail-closed）+ 2.8（マーケットプレイス README 同期確認） |

## 7. 関連ファイル

| 用途 | ファイル |
|-----|---------|
| 命名・配置規約 | [`conventions-structure.md`](../policies/conventions-structure.md) |
| AI 誤認回避 | [`ai-readability.md`](../policies/ai-readability.md) |
| description 設計 | [`description-guide.md`](../guides/description-guide.md) |
| ポータブルパス | [`path-portability.md`](../policies/path-portability.md) |
| evals 設計 | [`eval-guide.md`](../guides/eval-guide.md) |
| アーキテクチャ決定 | [`architecture-decisions.md`](../architecture/) |
| ライセンスポリシー（MIT 必須化） | [`license-policy.md`](../policies/license-policy.md) |
