# Case 01: 新しいコマンドを対話で作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` に、新しい `/test-runner` コマンドを作って」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 新構成。試験を動かすスキル `run-tests` がある。同じ名前のコマンドは無い |

## 期待動作

### Phase 1: 足りない項目を尋ねる

処理を受け持つスキルを、候補（`run-tests`）を示して確かめる。効果の 1 文と引数は、スキルの説明と入力から案を作り、計画で示す。

### Phase 2: 足す

`add-command` のプレビューを示し、依頼の範囲なので `--apply` で書く。本文は、`dev-toolkit:run-tests` へ引数を渡す 1 行だけにする。

### Phase 3: ほかのホストと対応させる

同じ引数を `run-tests` が直接受け取れることを確かめ、移行対応表のコマンドの表に 1 行足す。

### Phase 4: 生成と確認

版を上げ、`build` と `validate` を通す。`claude-code/command:test-runner` を承認待ちに書く。コマンドを 1 回呼び、引数がある場合と無い場合を見る。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作られるファイル | `client-adapters/claude-code/dev-toolkit/commands/test-runner.md` |
| 配布物 | Claude Code 版にだけ `commands/` が出る |
| 終了状態 | 動かした結果に利用者の承認を得て成功 |

## 分岐の根拠

名前だけが分かっていて、受け持つスキルを確かめる必要がある。

## 関連ケース

- [case-05](case-05_non_interactive.md)（非対話の場合）
- [case-09](case-09_no_matching_skill.md)（受け持つスキルが無い場合）
