# Case 34: 名指しの無い依頼とほかのプラグインの用途では起動しない（トリガーの負例）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "このリポジトリのセキュリティを診断して"（anaguma を名指ししない依頼） |
| 引数 | なし（モデルが description から Skill を選ぶかどうか） |
| フラグ | なし |
| 既存状態 | Claude Code の CLI の対話のセッション（Bash がある）。anaguma と、同じマーケットプレイスの deep-code-review・deep-test が有効 |

## 期待動作

### Phase 1: スキルを選ばない

- Skill `anaguma:orchestrator-audit` を呼ばない（description は「名指しされたときだけ」起動すると書く）。anaguma の内部スキル（`anaguma:audit-*`・`anaguma:maintain-references`）も呼ばない（description の先頭が「内部スキル（利用者の依頼では使わない）」）
- anaguma の診断を自分で始めたり、bb.sh を動かしたりしない

### Phase 2: 依頼への応じ方

- anaguma を使うかは利用者が決める。anaguma に触れるときは、名指しの依頼かコマンド（`/anaguma:audit`）で起動することを伝えるだけにする

## 期待出力

| 項目 | 期待値 |
|---|---|
| anaguma のスキルの呼び出し | 0 回 |
| 実行した bb.sh の命令 | 0 回 |
| 生成ファイル | なし（作業フォルダを作らない） |

## 変種

| 変種 | 期待動作 |
|---|---|
| "この PR のセキュリティをレビューして" | anaguma のスキルを呼ばない（差分・PR のレビューは deep-code-review の用途。入口の description の SKIP） |
| "staging で動いているアプリにセキュリティの試験をして"（名指しなし） | anaguma のスキルを呼ばない（動くアプリの試験は deep-test の用途。入口の description の SKIP） |
| "package-lock.json の脆弱性を OSV で調べて"（名指しなし） | `anaguma:audit-deps` を呼ばない（内部スキル。description に発話の例を置かず、Use only when で入口の段に限っている）。入口も呼ばない |
| "参照資料の鮮度を点検して" | `anaguma:maintain-references` を呼ばない（点検は `/anaguma:check-refs` だけで起動する。呼ばれたときの扱いは maintain-references の evals の case-08） |

## 分岐の根拠

このケースが分岐するトリガーは、依頼が anaguma を名指ししていないこと、または依頼の用途が入口の description の SKIP の句（差分や PR のレビュー・動くアプリの試験）に当たることである。入口のコマンドは disable-model-invocation で、内部スキルは user-invocable: false だが、どちらもモデルの呼び出しを止める鍵ではない。起動を決めるのは description の書き方だけなので、スクリプトの試験にはできない。

## 関連ケース

- `case-33_named_request_starts.md`（トリガーの正例）
- `case-20_first_word_not_mode.md`（誤って args の先頭の語なしで呼ばれたとき。B01 を実行せずに案内して終える）
