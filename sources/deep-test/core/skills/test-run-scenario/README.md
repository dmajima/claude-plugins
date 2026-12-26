# test-run-scenario スキル

システムテスト（`system` / TC-SYS）と受入テスト（`uat` / TC-UAT）のケースを、Playwright MCP による業務シナリオ E2E で実行する実行スキル。
ログインから業務操作・結果確認・ログアウトまでを通しで実行し、ケースごとの結果を中間データとして`orchestrator-test` に返却する。

Claude Code では `/deep-test:test-run-scenario`、Codex では `$deep-test:test-run-scenario` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

本スキル `test-run-scenario` は `deep-test` プラグインに同梱されており、**追加インストールは不要**です。プラグインの導入手順（マーケットプレイス登録・インストール・自動更新の設定）は [`deep-test` プラグインの README](../../README.md) を参照してください。

- **起動トリガー**: `orchestrator-test` の run フェーズから scope に system／uat レベルのケースが含まれる場合に委譲される。必須入力（target-slug／run_id／ケースリスト／アプリ情報）が揃わない直接依頼時は実行せず `/deep-test:test` 経由を案内する

## 担当テストレベル

| テストレベル | level 値 | ケース ID | 実行アプローチ |
|------------|---------|----------|--------------|
| システムテスト | `system` | TC-SYS | Playwright による業務シナリオ E2E（複数機能・複数画面を通し） |
| 受入テスト（UAT） | `uat` | TC-UAT | 上記に加え、業務担当者の受入観点で検証（検証支援。最終受入判断は人間） |

## 位置付け（デリゲーション）

```mermaid
flowchart LR
    ORCH[orchestrator-test] -->|"Skill 委譲: run フェーズ"| SCEN[test-run-scenario]
    SCEN -->|"中間結果 JSON"| ORCH
    ORCH -->|"results_manager.py record"| YAML[(test-results.yaml)]
```

- 本スキルは **実行と結果返却のみ**を担い、`test-results.yaml` への書き込みは行わない（オーケストレータが一元実行）
- 実行スキルはブラウザセッション共有のため逐次起動が前提（他の `test-run-*` と並列起動しない）

## 使い方

### トリガーフレーズ例（通常はオーケストレータ経由）

```
システムテストを実行して
業務シナリオを最初から最後まで通しで検証して
受入観点でシナリオを流して結果を見せて
```

単独起動時は引数（target-slug / run_id / ケースリスト / アプリ情報）が揃わないため、`/deep-test:test` 経由での実行を案内します。

## 動作の要点

- **通し実行**: 業務シナリオを途中で分割せず、ログインから業務操作・結果確認・ログアウトまで一貫して実行
- **途中 fail の扱い**: シナリオ途中のステップ失敗はケースを fail とし、以降のステップは打ち切り（未検証を actual に明示）。依存する後続ケースは blocked
- **UAT 検証支援**: 導線・エラーメッセージ・業務データでの成立性を確認し、受入判断の材料を提供（サインオフは人間）
- **中断耐性**　中断時もケース単位で結果を返す。探索開始時に本人が「中止」を選んだケースだけは結果を作らず、ID と選択を返す

## UAT の免責（重要）

UAT レベルの pass は「受入観点シナリオが検証で成立した」ことを意味し、**「受入完了」を意味しません**。
最終受入判断（顧客・業務担当者のサインオフ）は人間が行います（`${PACKAGE_DIR}/references/test-levels.md` 6 章）。

## カスタマイズ・拡張

| 拡張対象 | 方法 |
|---------|------|
| シナリオ実行・途中 fail 判断の手順変更 | `references/scenario-execution.md`（2 章 実行手順・3 章 途中 fail 時の後続判断）を更新する |
| UAT 観点チェックリストの追加・変更 | `references/scenario-execution.md` 4 章を更新する（受入判断は人間の責務である旨は維持する） |
| 動作分岐の検証ケース追加 | `evals/` に `case-NN_<slug>.md` を追加し、`evals/README.md` の一覧表を更新する |

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```
sources/deep-test/core/skills/test-run-scenario/
├── SKILL.md                       # 担当エージェントが実行時に読むスキル定義
├── README.md                      # 本ファイル（人間向け）
├── references/
│   └── scenario-execution.md      # シナリオ実行手順・途中 fail 判断・UAT 観点チェックリスト・達成チェックリスト
└── evals/                         # 動作例と期待結果
```

## スコープ外

- unit / functional / integration / performance / security レベルの実行（各 `test-run-*` が担当）
- `test-results.yaml` の更新・報告書生成（オーケストレータ / `test-report`）
- UAT の最終受入判断（人間の責務）

## 関連スキル

- `orchestrator-test`（オーケストレータ） — ライフサイクル制御・実績記録・ゲート判定
- `test-run-functional` / `test-run-integration` — 単体・結合レベルの Playwright 実行
- `test-report` — 実績 YAML からの報告書生成
