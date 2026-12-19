---
name: marketplace-publish
description: "対象のマーケットプレイスと配布ファイルを検証し、リリースと公開の手順を案内する。送信には明示承認を要する。「プラグインを公開」「配布前チェック」「リリース準備」で使う。Use when preparing an approved marketplace release. SKIP when editing a catalog (marketplace-toolkit)."
---

# Marketplace Publisher

[両ホストの作成・実行手順](../../references/authoring.md)で対象と作業 ID を確認する。以下の専用形式は該当する出力先だけに適用する。

[共通の生成・検査手順](../../references/native.md)を優先する。対象ホストごとの登録、版、試験結果を照合する。外部公開の依頼と対象を確認できなければ、ローカル検査で止める。Claude Code の公開操作を Codex に流用しない。

Claude Code プラグインの **公開ワークフロー**（重複検査・実体検証・シークレット混入スキャン・git push / PR 作成）を担当するスキル。`.claude-plugin/marketplace.json` の編集とマーケットプレイス README 同期は `marketplace-toolkit` に委譲する（ADR-020 準拠）。

## 責務

- 既存プラグインとの **重複・マージチェック**（機能類似度・統合提案）
- 整合性検証（プラグイン実体の存在・命名衝突・JSON valid）
- **シークレット混入スキャン**（fail-closed、[references/secret-scan.md](references/secret-scan.md)）
- `marketplace-toolkit` への委譲（`marketplace.json` 編集とマーケットプレイス README 同期）
- 公開ワークフロー（ハンドオフ / フルオート選択）
- フルオート時の `git add` → `commit` → `push` → PR 作成

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| プラグイン本体の作成 | `plugin-toolkit` |
| スキル/コマンド/エージェント/フック本体の作成 | 各 `*-toolkit` |
| 公開前のレビュー | `extension-review` |
| プラグイン・スキルの README 生成・更新 | `readme-toolkit` |
| **MIT LICENSE 配備・`plugin.json.license` 設定** | `mit-license-toolkit`（本スキルは fail-closed 検証のみ、修正は委譲） |
| マーケットプレイス新規構築 | `marketplace-toolkit` |
| `marketplace.json` の編集（plugins[] 追加・更新・削除）+ マーケットプレイス README 同期 | `marketplace-toolkit`（本スキルから呼び出し） |

## トリガー条件

- 「マーケットプレイスに `{plugin}` を公開」「`{plugin}` を登録」
- 「`{plugin}` の重複チェックして」
- 「`{plugin}` をフルオートで公開」「公開ワークフロー」

このスキルを起動しないケース:

- 「プラグインを作って」（→ `plugin-toolkit`）
- 「既存スキルをプラグイン化」（→ `plugin-toolkit` の移管シナリオ）
- 「`marketplace.json` を直接編集」「マーケットプレイス README を同期」（→ `marketplace-toolkit`、ADR-020）
- 「新しいマーケットプレイスを作成」（→ `marketplace-toolkit`）

## 前提

呼び出し前に以下が決まっていること:

本体の完全削除後は通常の公開フローを使用しない。削除前後の差分、依存元と両ホストの掲載状況を提示し、手動審査で保留する。削除を検査成功に含めない。

1. 対象プラグインが `plugins/{plugin-name}/` に実在
2. プラグイン内のアイテム配置が完了している（`plugin-toolkit` の新規/移管シナリオが完了済み + 配布対象に含む要素に対応した `skill-toolkit` / `command-toolkit` / `agent-toolkit` / `hook-toolkit` で本体生成済み）
3. レビュー実施推奨（`extension-review` で Critical/High なし状態）

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| `--non-interactive` フラグあり、ハンドオフ | 非対話・ハンドオフ | git コマンド提示まで自動 |
| `--full-auto` フラグあり | フルオート | 承認済みの操作のみ自動 |
| 上記以外 | 対話 | モード選択をユーザに確認 |

`--full-auto` は実行方法の選択に限る。デモ後、対象ホスト・送信先・ブランチ・差分を示し、push と PR 作成のそれぞれに明示承認があるか確認する。承認が不足する操作の直前で停止し、非対話時は必要な確認事項を返す。対象や差分が変わった場合は承認を引き継がない。

## 実行フロー

ローカルの掲載・検査と公開を区別する。[共通手順](../../references/native.md) でホスト別の登録・版・README・フックを検査し、実測範囲を記録する。以下の Claude 公開フロー（委譲時は `--host claude` を指定）に Codex の自動掲載を含めない。push・PR・外部公開・削除はそれぞれ明示依頼がある場合だけ行う。

### 1. 現状確認

`.claude-plugin/marketplace.json` を Read。対象プラグインの既存エントリ有無を確認。

### 2. プラグイン実体検証

| 確認項目 | 動作 |
|---------|------|
| `plugins/{plugin-name}/.claude-plugin/plugin.json` 存在 | 必須 |
| plugin.json の `name` がディレクトリ名と一致 | 必須 |
| description が plugin.json と整合 | 不一致時はユーザ確認 |
| `README.md` 存在 | 推奨 |
| **`plugins/{plugin-name}/LICENSE` 存在 + 本文が MIT 標準文と一致 + Copyright 行が埋まっている**（ADR-029） | **必須・fail-closed**（不備時は `mit-license-toolkit` への接続を案内し公開を中断） |
| **`plugin.json.license == "MIT"`**（ADR-029） | **必須・fail-closed** |
| シークレット混入スキャン | **必須**（[references/secret-scan.md](references/secret-scan.md) 参照、検出時 fail-closed） |

#### シークレット混入スキャン（必須）

公開対象に `.env` / 鍵ファイル / API トークン文字列が含まれていないかを `git add` 前に検査する。
ファイル名パターン（`*.env` / `*.pem` / `*.key` / `id_rsa` / `credentials.json` / `secrets.json`）と
内容パターン（AWS アクセスキー `AKIA[0-9A-Z]{16}` / GitHub トークン `ghp_[A-Za-z0-9]{36}` / Slack トークン `xox[baprs]-` 等）を検出。

検出時は **fail-closed**（公開フローを中断）し、ユーザに対象ファイルを提示して以下を選択させる:

1. 該当ファイルを削除/移動して再実行
2. `.gitignore` に追加して再実行
3. 誤検出として続行（二重確認あり、`--non-interactive` / `--full-auto` 時は提供しない）
4. キャンセル

非対話・フルオート併用時は選択肢 3 を提供せず exit 1（fail-closed 強化）。詳細パターンと検出ロジックは [references/secret-scan.md](references/secret-scan.md) を参照。

### 3. 重複・マージチェック（新規登録時）

詳細は [references/duplication-check.md](references/duplication-check.md) を参照。

`marketplace.json` の既存 `plugins[]` 配列をスキャンし、以下の類似度を評価:

| 観点 | 判定基準 |
|-----|---------|
| 名前類似 | レーベンシュタイン距離 < 3 or 部分文字列一致 |
| description 類似 | 主要キーワードの重複 |
| 機能領域類似 | 各プラグインの提供スキル/コマンドを比較 |

類似プラグイン検出時は **質問機能または会話** で対応を確認する（重要操作のため対象を具体的に示し明示回答を待つ、user-interaction.md 節 13 / askquestion-strategy.md 節 2.1 段階発火型に該当）:

```text
// 選択肢と質問文の例。会話でも同じ情報を示す。
confirmChoices({
  questions: [{
    question: "類似プラグインを検出しました: `{existing-plugin}` — {description}\n類似ポイント: {具体}\nどう進めますか？",
    header: "重複対応",
    options: [
      { label: "既存プラグインへマージ",
        description: "新プラグインの中身を既存に追加。plugin-toolkit の追加シナリオへ切替" },
      { label: "新規登録を続行",
        description: "差別化点を明記して新規エントリとして登録" },
      { label: "キャンセル",
        description: "公開を中止" }
    ],
    multiSelect: false
  }]
})
```

### 4. marketplace.json の更新（marketplace-toolkit に委譲）

`marketplace.json` の編集とマーケットプレイス README 同期は `marketplace-toolkit` に委譲する（ADR-020 準拠）。本スキルは 利用中のホストのスキル機能で `marketplace-toolkit` を呼び出す:

| シナリオ | `marketplace-toolkit` 呼び出し |
|---------|-----------------------------|
| 新規登録 | `--host claude --add-plugin <name> --description "..." --source ./plugins/<name>` |
| 既存更新 | `--host claude --update-plugin <name>` + 変更フィールド |
| 削除 | `--host claude --remove-plugin <name>`（`marketplace-toolkit` 側で明示確認。掲載のみを外し、他ホストの掲載と本体は保持） |

並び順は `marketplace-toolkit` 側でアルファベット順に挿入する。本スキルは結果（成功/失敗）を受け取り、後続の git 操作に進む。

詳細は [references/marketplace-json.md](references/marketplace-json.md) および [`../marketplace-toolkit/SKILL.md`](../marketplace-toolkit/SKILL.md) を参照。

### 5. 検証

- [ ] JSON valid
- [ ] エントリの `source` パスが実在
- [ ] `name` が plugin.json と一致
- [ ] バージョン情報が `marketplace.json` に書かれていない（plugin.json で管理）
- [ ] `plugin-name` が `^[a-z][a-z0-9-]*$` に一致（コマンド注入対策）
- [ ] **`marketplace-toolkit` による マーケットプレイス README 同期が完了している**（ADR-019）
- [ ] git add 範囲に **リポジトリルート `README.md`** が含まれている（ADR-019）

### 6. 公開モードの選択

掲載・説明更新・掲載解除だけの例では対象カタログとルート README の該当差分に限定する。新規本体を同時に公開する場合だけ、承認済みの個別ファイルを明記して追加する。既存のステージ済み変更や対象ファイル内の無関係な差分があるときは変更せず停止する。ステージ前とコミット直前に、対象ファイル全体の秘密検査と承認済み差分との一致を確認し、送信前に未送信コミット全体と送信先も再照合する。不一致なら自動解除・コミット・送信を行わない。

**前提**: [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) 節 2.4 のデモ + 利用者の明示承認が完了している（ADR-032）。

質問機能または会話で公開モードを選択する（[`../../references/guides/user-interaction.md`](../../references/guides/user-interaction.md) 節 1）:

- **ハンドオフ**（推奨）: `git add` / `commit` / `push` / PR コマンドを提示してユーザが手動実行
- **フルオート**: 操作別の承認確認 → feature ブランチ確認 → `git push` → PR 作成まで自動実行（main 直接 push 禁止）

詳細手順は [`references/publish-workflow.md`](references/publish-workflow.md) を参照。

## 重要な制約

- main / master ブランチへの直接 push 禁止（フルオートモードでもブランチ確認必須）
- 既存エントリ削除はユーザ明示確認必須
- バージョン情報は marketplace.json に書かない（plugin.json で管理）
- 重複検出時は **必ずユーザに提示**（自動マージ・自動却下しない）
- フルオート実行前に **ユーザの明示的選択** が必須
- 既存 marketplace.json のエンコーディング維持（新規は UTF-8、既存は元の形式を維持）
- 利用者環境非依存性の維持（[`../../references/policies/self-containment.md`](../../references/policies/self-containment.md)、ADR-022）
- 第三者レビュー起動時はフレッシュ Agent インスタンスで起動（[`../../references/checklists/review-freshness.md`](../../references/checklists/review-freshness.md)、ADR-021）
- ユーザに選択を求める場合は 質問機能または会話（[`../../references/guides/user-interaction.md`](../../references/guides/user-interaction.md) + [`../../references/guides/askquestion-strategy.md`](../../references/guides/askquestion-strategy.md)）
- 公開コミットの粒度は [`../../references/policies/commit-granularity.md`](../../references/policies/commit-granularity.md) の作業単位ごと分割原則に従う
- 作業完了報告前に [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) に基づく自己検証（ルール順守 + 要件適合 + 結果完全性）を実施

## 参照

| 用途 | ファイル |
|-----|---------|
| 命名・配置規約 | [`../../references/policies/conventions-structure.md`](../../references/policies/conventions-structure.md) |
| ポータブルパス | [`../../references/policies/path-portability.md`](../../references/policies/path-portability.md) |
| 検証ルール | [`../../references/checklists/validation-rules.md`](../../references/checklists/validation-rules.md)（節 1 + 2.2 実体検証） |
| バージョン管理 | [`../../references/policies/versioning.md`](../../references/policies/versioning.md)（公開コミットでのバージョン更新確認）|
| ライセンス必須化（fail-closed 検証）| [`../../references/policies/license-policy.md`](../../references/policies/license-policy.md) / ADR-029 |
| marketplace.json 仕様 | [`references/marketplace-json.md`](references/marketplace-json.md) |
| 重複チェック詳細 | [`references/duplication-check.md`](references/duplication-check.md) |
| シークレットスキャン | [`references/secret-scan.md`](references/secret-scan.md) |
| 公開ワークフロー | [`references/publish-workflow.md`](references/publish-workflow.md) |
| 動作例 | [`evals/`](evals/) |
