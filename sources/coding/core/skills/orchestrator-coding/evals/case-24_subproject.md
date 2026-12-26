# Case 24: リポジトリの下の階層にあるプロジェクト

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「`packages/web` の一覧画面に並べ替えを実装して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | モノレポ。`packages/web/.agent/` に、共通索引とプロジェクト規約がある。`packages/web/.agent/.local/work/` に、前の作業フォルダが 1 つ残っている |

## 期待動作

### Phase 1: Intake
- 規約は `packages/web` をルートにして読む
- 作業 ID は、Git のルートを渡して採番する。作業フォルダは、Git のルートの `.agent/.local/work/` にできる
- `packages/web` に残っている前の作業は、頼まれていなければ触れない。続きを頼まれたら、再開できないことを伝え、残っている `progress.md` と成果物を入力にして、新しい作業 ID で続けるかを確認する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | Git のルートの `.agent/.local/work/<作業 ID>/`。`packages/web/.agent/.local/` は変わらない |
| 適用規約サマリ | `packages/web/.agent/` の規約が根拠になる |
| 終了状態 | Phase 2 以降へ進む |

## 分岐の根拠

`references/work.md` の 1 節。採番できるのは Git のルートだけで、規約の読み取りは指定されたルートで動く。

## 関連ケース

- [case-05](case-05_monorepo_multi_language.md)（モノレポで、言語が 2 つ以上ある場合）
- [case-18](case-18_outside_git.md)（Git の外で止まる場合）
