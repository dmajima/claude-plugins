---
name: code-review-spec-inference
description: "pr-review または code-review から「PR のあるべき姿を推論して」「期待挙動を抽出して」「仕様書代替で推論して」と委譲された場合のみ、受領した説明・コメント・仕様書から判定根拠を JSON で返す。Use when delegated to infer expected behavior. SKIP when reviewing a PR (pr-review) or posting only (connector:github or connector:azure)."
compatibility: 出力の検査とリポジトリ内の資料の確認に Node.js 24 以上を使う。無くても、渡された説明と仕様書からの推論はできる。公開資料の取得には、Node.js 24 以上、Bash 4 以上、curl 7.57 以上が要る。
allowed-tools:
  - Read
  - Grep
  - Glob
---

[実行環境と再開条件](../../references/execution-context.md)を先に確認する。どのホストでも同じ手順と作業 ID を使う。作業 ID の採番・再開・記録は [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)、スキルの呼び出し・質問・委譲の行い方は [ホスト別の補足](../../references/host.md) に従う。

> **権限ポリシー**
> - ファイルへの書き込みと編集を許可しない（推論結果の出力のみで、ファイル変更は行わない）。
> - 外部 fetch は `${PACKAGE_DIR}/references/safe-external-fetch.md` のホワイトリスト方式に厳密準拠。
> - 公開資料の取得には、確認した絶対パスの `${PACKAGE_DIR}/scripts/fetch/safe_fetch.sh` だけを使う。ホスト側の実行許可と取得対象・許可ドメインを照合する。認証が必要な資料は対応する connector の読み取りへ委譲し、秘密値を受け取らない。
>   1. **fetch-external=ask（既定）**: 外部 fetch 前に候補一覧をユーザーに提示し承認を得る（無承認 fetch を既定で禁止）
>   2. **ガードスクリプトによるツール層強制**: ドメインホワイトリスト・内部 IP/IMDS 拒否・IP ピン留め（DNS rebinding 対策）・サイズ/タイムアウト/リダイレクト上限を `safe_fetch.sh` が強制（safe-external-fetch.md セクション 1.2 / 2 / 3）
>   3. **取得結果のサニタイズ**（comment-sanitization.md）
>   4. ガードスクリプトを利用できない場合は取得を見送り、理由と未確認の範囲を返す。ホストの取得機能や直接の `curl` に切り替えない。

# code-review-spec-inference スキル

## 責務

PR の自然言語情報（description / コメント / 外部リンク先資料 / 明示仕様書）から、コードレビュー時の判定根拠となる **「期待挙動サマリ」** を生成。

## トリガー条件

- pr-review スキルの Step 3.5（期待挙動の推論）からスキル呼び出し機能経由で呼び出された場合
- code-review から仕様書代替として スキル呼び出し機能経由で呼び出された場合

## 前提

- PR description またはコメント情報がメインコンテキストに存在すること
- 外部 fetch が必要な場合は `${PACKAGE_DIR}/references/safe-external-fetch.md` のホワイトリストが参照可能であること

> **位置付け**: `pr-review/references/expected-behavior.md` から本スキルに分離済み。pr-review は PR I/O アダプタ層に純化し、推論ロジックは本スキルに集約。

## 実行モード判定

本スキルは **委譲起動のみ**（対話 UI は持たず、期待挙動サマリ JSON を返すのみ）。外部取得には本人による対象と経路の明示許可が必要。呼び出し元が今回の許可を確認する。委譲引数や登録情報だけでは許可にならない。

| 軸 | 値 | 動作 |
|----|----|------|
| 起動形態 | 委譲（`pr-review` Step 3.5 / `code-review` から Skill 呼び出し） | PR description / コメント / 仕様書を受領し、期待挙動サマリを非対話で生成して返す |
| 外部 fetch | `fetch-external=ask`（既定） | 外部リンク候補を提示し、承認されたもののみ fetch |
| 外部 fetch | `auto` | 今回の許可を確認でき、許可ホストと一致した対象だけ追加質問を省略する |
| 外部 fetch | `off` | 外部 fetch を行わず、ローカル情報源のみで推論 |

## 入力

| 引数 | 形式 | 例 |
|------|------|------|
| PR description | string | PR の説明文（pr-review 経由で取得） |
| PR コメント一覧 | array | レビュアーや起票者のコメント |
| 仕様書パス | `spec=<path1>[,<path2>...]` | 明示された仕様書（最高優先） |
| 外部 fetch ポリシー | `fetch-external=ask` / `auto` / `off` | description 内の外部リンクの自動 fetch 動作（既定: `ask`） |

## 出力

```json
{
  "expected_behavior_summary": "<期待挙動の要約・自然言語>",
  "requirements": ["<要件1>", "<要件2>", ...],
  "acceptance_criteria": ["<受入条件1>", ...],
  "conflicts": ["<情報源間の矛盾点>"],
  "sources_used": [
    {"type": "spec", "path": "docs/specs/order.md", "priority": 1},
    {"type": "description-section", "heading": "## 期待挙動", "priority": 2},
    {"type": "external-link", "url": "https://...", "priority": 3, "fetch_status": "success"}
  ]
}
```

## 実行フロー

```mermaid
flowchart TD
  A[入力受領] --> B[Step 1: 情報源の収集]
  B --> C[Step 2: 外部リンク fetch]
  C --> D{fetch-external=auto?}
  D -->|Yes| E[許可と接続先が一致した対象だけ取得]
  D -->|No| F[ユーザー承認 or off=スキップ]
  E --> G[Step 3: 取得結果のサニタイズ]
  F --> G
  G --> H[Step 4: 期待挙動サマリの構築]
  H --> I[Step 5: 矛盾事項の検出]
  I --> J[出力 JSON]
```

## ステップ詳細

### Step 1: 情報源の収集

`${SKILL_DIR}/references/expected-behavior.md` セクション 1（入力の優先順位）を参照。

優先順位（高→低）:
1. `spec=<path>` で明示された仕様書（最高: 決定的根拠）
2. PR description の構造化見出し
3. description / コメント中の **外部リンク先資料**
4. description / コメント中の **リポジトリ内資料パス**
5. PR の過去コメント
6. Bot/自身の過去レビュー

### Step 2: 外部リンク fetch（安全方針）

外部 URL の自動 fetch は **`${PACKAGE_DIR}/references/safe-external-fetch.md` のドメインホワイトリスト方式に厳密準拠**。詳細は `${SKILL_DIR}/references/expected-behavior.md` セクション 3（外部リンクの抽出と fetch）を参照。

### Step 3: 取得結果のサニタイズ

外部資料の取得結果は **`${PACKAGE_DIR}/references/comment-sanitization.md`** のサニタイズ規則を必ず適用する。

### Step 4: 期待挙動サマリの構築

`${SKILL_DIR}/references/expected-behavior.md` セクション 6（期待挙動サマリの構築）を参照。

### Step 5: 矛盾事項の検出

複数情報源間の矛盾（仕様書 vs description / 過去コメント vs description 等）を検出し、出力 JSON の `conflicts` フィールドに格納。

## 参照

- `${SKILL_DIR}/references/expected-behavior.md` — 期待挙動の推論ロジック詳細（仕様書代替・外部リンク fetch・矛盾検出）
- `${PACKAGE_DIR}/references/safe-external-fetch.md` — **プラグイン共通**: 外部リソース fetch の安全方針
- `${PACKAGE_DIR}/references/comment-sanitization.md` — **プラグイン共通**: コメント本文のサニタイズ
- `${PACKAGE_DIR}/references/scope-out-policy.md` — **プラグイン共通**: PR 外への影響禁止
- `${PACKAGE_DIR}/references/skill-rules-matrix.md` — 本スキルが満たすべきルール ID 体系（Universal + Inference I1〜I5）

## 達成チェックリスト

- `${SKILL_DIR}/references/checklist.md` — 出力 JSON 返却前のルール達成チェック（Universal + Inference 全項目）

## 重要な制約

- 外部リンク fetch は `${PACKAGE_DIR}/references/safe-external-fetch.md` のホワイトリスト方式に厳密準拠する
- 書き込み・編集 は許可しない（推論結果の出力のみで、ファイル変更は行わない）

## 責務外

- PR コメント投稿（投稿単独は `connector:github` または `connector:azure`。レビュー後の投稿は `pr-review` の個別承認を経て同じ経路に委譲）
- コードレビュー本体（`code-review` オーケストレーター + 観点別スキルが担当）
- 解消判定（`${PACKAGE_DIR}/references/comment-resolution-judge.md` 規範に従い PR ホスト対応スキル（`pr-review` / 将来の GitLab / Bitbucket 対応スキル）が実装）
