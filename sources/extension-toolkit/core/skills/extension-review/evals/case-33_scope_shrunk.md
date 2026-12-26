# Case 33: 移行の後で、公開範囲が減っている

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「移行の前後で、使えるものが減っていないか確かめて」 |
| 引数 | `dev-toolkit` と、取り込みの前のコミット |
| フラグ | なし |
| 既存状態 | 取り込み済み。前は、Claude Code のフックが `Edit`・`Write`・`NotebookEdit` で動いた。後の matcher は `Edit` と `Write` だけで、理由はどこにも書かれていない。Codex のコマンドの入口は無くなり、代わりのスキルが README で案内されている。`validate` は合格する |

## 期待動作

### Phase 1: 前と後を並べる

[前後の比較](../references/checklists/migration.md) の表に従い、前は渡されたコミットの `plugins/dev-toolkit/` から、後は対応表と配布先ごとの登録から、一覧を作る。

### Phase 2: 減ったものを確かめる

`validate` は、増えた公開範囲だけを知らせる。合格していても、減ったものは一覧の差で見る。

| 減ったもの | 判断 |
|---|---|
| Claude Code のフックの `NotebookEdit` | 意図したものか分からない。High（MG-1-3）として指摘し、利用者に確かめる |
| Codex のコマンドの入口 | 代わりのスキルと告知がある。違反としない（MG-1-5 は OK） |

## 期待出力

| 項目 | 期待値 |
|---|---|
| 報告 | 配布先ごとの、増えたものと減ったものの一覧 |
| 指摘 | High 1 件 |
| 総合判定 | `CONDITIONAL_APPROVE` |
| 終了状態 | 完了 |

## 分岐の根拠

目的が移行の前後の比較で、減ったものに理由が無い。

## 関連ケース

- [case-34](case-34_scope_undeclared.md)（増えた場合）
- [case-38](case-38_output_is_not_delivery.md)（知らせの到達）
