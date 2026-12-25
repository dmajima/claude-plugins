# マーケットプレイス対象チェックリスト

`.claude-plugin/marketplace.json` と `.agents/plugins/marketplace.json` をホスト別に検査し、各カタログをルート README と照合する。Claude Code の依存設定・追加方法・自動更新例は Claude Code 対応時だけ検査する。Codex 対応時はローカルカタログの追加と対象の導入コマンドを検査する。`common.md` の項目と併用すること。

## M-1. marketplace.json

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| M-1-1 | Critical | `marketplace.json` が JSON valid（パース可能） | [validation-rules.md](../../../../references/checklists/validation-rules.md) 節 2.8 |
| M-1-2 | High | 各カタログの `name` がそのホストの導入手順と一致し、ホスト間で重複しない | 同上 |
| M-1-3 | High | Claude の各エントリに `name` / `source` / `description` があり、Codex は `name` / ローカル `source` / `policy` / `category` が[配布の検査規約](../../../../references/checklists/validation-rules.md) 節 2.8 に合う | [ホスト別の手順](../../../../references/native.md) |
| M-1-4 | Critical | Claude の `source` と Codex の `source.path` が実在し、両対応では同じディレクトリを指す | 同上 |
| M-1-5 | High | 各 `plugins[].name` が該当ホストのマニフェストと一致し、未承認の掲載追加がない | 同上 |
| M-1-6 | Medium | バージョン情報を `marketplace.json` に持たせていない（`plugin.json` のみが正典） | 同上 |
| M-1-7 | Low | `plugins[]` がアルファベット順に整列されている | 同上 |

## M-2. allowCrossMarketplaceDependenciesOn

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| M-2-1 | High | `dependencies` は Claude 用プラグインマニフェストのみに配列で宣言し、各依存名と指定した提供元・版は空でない文字列。同一カタログの依存は自己参照せず掲載先が存在する。クロスマーケットプレイス依存を持つプラグインがある場合、`allowCrossMarketplaceDependenciesOn` に依存先 MP 名が登録されている | [dependencies-policy.md](../../../../references/policies/dependencies-policy.md) 節 3 |
| M-2-2 | Medium | `allowCrossMarketplaceDependenciesOn` の設定対象がマーケットプレイス側（`marketplace.json` のルート）にある | 同 節 3.3 |
| M-2-3 | High | Codex のカタログ直下・各掲載項目・各マニフェストに Claude 用の `dependencies` と `allowCrossMarketplaceDependenciesOn` がない。実行に必要な機能、任意の参照先と代替手段を区別する | 同上 |

## M-3. マーケットプレイス README（リポジトリルート）必須セクション

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| M-3-1 | Critical | 対象ホストのプラグイン一覧が存在する | [validation-rules.md](../../../../references/checklists/validation-rules.md) 節 2.8 / [readme-policy.md](../../../../references/policies/readme-policy.md) 節 11.1 / ADR-019 |
| M-3-2 | Critical | 対象ホストの導入コマンドがある行数が、当該カタログの `plugins[]` 件数と一致 | 同上 |
| M-3-3 | Critical | 対象ホストに掲載した名前が `marketplace.json` と完全一致 | 同上 |
| M-3-4 | High | バージョン列が各ホストのマニフェストの `version` と一致 | 同上 |
| M-3-5 | High | 対象ホストごとにカタログの追加方法がある。Claude Code は URL とローカル複製の両方、Codex はローカルカタログの追加手順を確認する | [readme-policy.md](../../../../references/policies/readme-policy.md) 節 11.1 |
| M-3-6 | High | Claude Code 対応時は自動更新の案内がある（`extraKnownMarketplaces` の `autoUpdate: true` 設定例） | 同上 |
| M-3-7 | High | 依存マーケットプレイス（`allowCrossMarketplaceDependenciesOn` 非空時）の説明セクションが存在する | 同上 |

## M-4. プラグイン一覧テーブルの形式

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| M-4-1 | High | ホスト別4列（プラグイン、説明、版、導入コマンド）または共通6列（プラグイン、説明、版、Codex 導入、Claude Code 導入、備考）。共通表の未掲載側は `—`、両側未掲載の行は不可 | [readme-policy.md](../../../../references/policies/readme-policy.md) 節 11.1 |
| M-4-2 | High | バージョンが各プラグインの `plugin.json` から **直接転記** されている | 同上 |
| M-4-3 | High | Claude では `/plugin install`、Codex では `codex plugin add` に該当ホストの `プラグイン名@カタログ名` が続く | 同上 |

## M-5. 同期義務（ADR-019）

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| M-5-1 | High | `marketplace.json` 編集と **同一コミット** にマーケットプレイス README 変更が含まれる | [validation-rules.md](../../../../references/checklists/validation-rules.md) 節 2.8 / ADR-019 |
| M-5-2 | High | プラグイン新規追加・更新・削除のいずれにおいても README が同期されている | [readme-policy.md](../../../../references/policies/readme-policy.md) 節 11.1 |
| M-5-3 | Medium | `marketplace-toolkit` または `marketplace-publish` 経由で更新されている（手動編集よりツール経由を優先） | [architecture-decisions.md](../../../../references/architecture/decisions-001-010.md) ADR-020 |

## M-6. レビューエージェント並列起動（マーケットプレイスレビュー時）

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| M-6-1 | High | 専用チームなし、個別 3 名（`marketplace-fit-reviewer`（リード）/ `plugin-structure-reviewer` / `architect`）並列起動された | [review-perspectives.md](../review-perspectives.md) 節 7 / [team-selection.md](../team-selection.md) |
| M-6-2 | High | `architect` 不在時は全体構造・拡張性・依存関係の設計を指定し、他の 2 名とは別に独立した担当を起動する。委譲できない場合は未確認とし、理由を記録する | [review-perspectives.md](../review-perspectives.md) 節 7 |

## M-7. 重複・差別化（マーケットプレイス内の他プラグインとの整合）

| 項目 | 重大度 | 確認方法 | 出典 |
|-----|-------|---------|-----|
| M-7-1 | High | `plugins[]` に同名エントリ衝突がない | [marketplace-fit-reviewer.md](../../../../agents/marketplace-fit-reviewer.md) |
| M-7-2 | High | 既存プラグインと機能領域の重複がない、または差別化点が明示されている | 同上 |
| M-7-3 | High | 各プラグインの `dependencies` 各依存先が解決可能（同一 MP 内に存在 or `allowCrossMarketplaceDependenciesOn` 経由） | 同上 |
