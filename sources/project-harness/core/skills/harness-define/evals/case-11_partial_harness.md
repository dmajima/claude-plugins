# case-11: 部分的に構築済みのハーネスでの基準欠損

## 入力

```text
/project-harness:define
```

前提: `.agent/project.md` と `references/specs/` の一部ドキュメントは存在するが、`.agent/references/.sync-state.json` が無い（過去に手動または他ツールで部分的に作られた、あるいは本スキルの初回コミット拒否経路で state 未生成のまま中断された状態）。

## 期待動作

1. 既存資料と同期基準の不在を確認し、自動初期化を停止する。
2. 以前の基準と閾値の復元可能性を確認する。なければ全量監査の対象と未反映の変更を整理する。
3. 全量監査と新しい基準の確定を別々に判断する。非対話時は未処置のまま報告する。

## 期待出力

- 保持した資料、不足項目と復旧手順

## 禁止事項（このケースで起きてはならないこと）

- 既存資料の上書きや削除、最新 HEAD での自動初期化

## 分岐の根拠

procedures.md Phase 1 の部分的既存検査と sync-spec.md 節 1 の基準復旧手順。

## 関連ケース

- [case-03](case-03_existing_harness.md): `.sync-state.json` が完備された構築済みハーネス（ドキュメント追加モード）
- [case-06](case-06_no_commits_first_commit.md): 初回コミット拒否により state 未生成で終了する経路（本ケースの前提を作る）
- `harness-init` evals case-06: 姉妹スキルにおける同一分岐（部分的既存）
