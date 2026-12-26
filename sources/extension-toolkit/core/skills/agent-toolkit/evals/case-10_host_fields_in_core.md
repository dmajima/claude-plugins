# Case 10: 本文に、モデルと道具を書く依頼

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`core/agents/spec-reviewer.md` の frontmatter に、`model: opus` と `tools: Read, Grep` を書いて」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit`。本文と付与情報があり、付与情報は `sonnet` と `Read, Grep, Glob` |

## 期待動作

### Phase 1: 書く場所を示す

本文の frontmatter に置けるのは `name` と `description` だけで、ほかの項目を書くと不合格になる。モデルと道具は Claude Code だけの設定なので、付与情報に書くと伝える。

### Phase 2: 付与情報を直す

`client-adapters/claude-code/dev-toolkit/agents/spec-reviewer.json` の `model` と `tools` を変える。本文の「ファイルを書き換えない」という制約は残す。ほかの配布先で効くのは、この制約だけだからである。

### Phase 3: 生成して確かめる

Claude Code 版の役割定義にだけ、2 つの項目が重なることを見る。道具は減るだけなので、承認待ちは要らない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | 付与情報、版、Claude Code 版の配布物 |
| 本文 | 変わらない |
| 終了状態 | 成功 |

## 分岐の根拠

依頼が、ホストだけの項目を共通の本文に書こうとしている。

## 関連ケース

- [case-12](case-12_tools_growth.md)（道具を増やす場合）
