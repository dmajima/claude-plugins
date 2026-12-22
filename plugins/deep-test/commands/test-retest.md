---
description: オーケストレータ deep-test:orchestrator-test を再テストモードで起動する
argument-hint: "[full | ng-only | ids=TC-... | resume] [--non-interactive]"
allowed-tools:
  - Skill
---

[引数とモード](../references/test-retest-arguments.md)に従い、`deep-test:orchestrator-test` を起動する。再テスト指定を表に従って変換し、resume は同じ run を引き継ぐ。非対話時も承認条件を維持する。

## 使い方

```
/deep-test:test-retest                                   # モードを対話で選択して再テスト
/deep-test:test-retest full                              # 全体再テスト（回帰確認）
/deep-test:test-retest ng-only                           # NG（fail / blocked / skipped）のみ再テスト
/deep-test:test-retest ids=TC-FUNC-002,TC-SYS-001        # 指定ケースのみ再テスト
/deep-test:test-retest resume                            # 中断した run を継続
/deep-test:test-retest ng-only --non-interactive         # 非対話で NG のみ再テスト
```

引数：`$ARGUMENTS`

## 関連コマンド

- 新規テストのフルフロー: `/deep-test:test`
- 実績 YAML からの報告書再生成: `/deep-test:test-report`
