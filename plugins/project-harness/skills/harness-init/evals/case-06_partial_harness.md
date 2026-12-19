# case-06: 部分的に構築済みの .agent ハーネスでの起動

## 入力

```text
/project-harness:init
```

前提: `.agent/project.md` と `references/specs/`（2 ファイル）は存在するが、`.agent/references/.sync-state.json` は存在しない（前回の初期構築が途中で中断、または手動で一部作成済み）。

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

- [case-01](case-01_standard_init.md): 既存が一切ない標準初期構築
- [case-02](case-02_existing_harness.md): `.sync-state.json` まで揃った構築済みハーネスでの起動
