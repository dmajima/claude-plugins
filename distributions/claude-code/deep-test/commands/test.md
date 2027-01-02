---
description: テスト設計→レビュー→実行→報告のフルライフサイクルを実行する
argument-hint: "[対象説明]"
allowed-tools:
  - Skill
---

[引数とモード](../references/test-arguments.md)に従い、`deep-test:orchestrator-test` を起動する。対象と引数をそのまま渡す。非対話時も承認条件を維持する。

## 使い方

```
/deep-test:test                                            # フルフロー（対象・仕様は対話で確認）
/deep-test:test 受注管理画面の検索機能                       # 対象説明を平文で渡してテスト設計から実施
/deep-test:test spec=docs/specs/order-feature.md           # 仕様書を入力にテスト設計から実施
/deep-test:test spec=docs/spec.md levels=unit,functional   # 対象レベルを限定して実施
/deep-test:test spec=docs/spec.md --non-interactive        # 対象の実行許可がなければ開始しない
```

引数：`$ARGUMENTS`

## 関連コマンド

- 実施済みテストの再テスト（full / ng-only / ids / resume）: `/deep-test:test-retest`
- 実績 YAML からの報告書再生成: `/deep-test:test-report`
