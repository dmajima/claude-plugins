# Case 45: README だけのレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` の README をレビュー」 |
| 引数 | `sources/dev-toolkit/core/README.md` |
| フラグ | なし |
| 既存状態 | 新構成。フックを Claude Code と Codex に出している。`core/README.md` に、Claude Code だけの導入のコマンドが書かれている。Codex の `readme.md` に、フックの承認のことが書かれていない。差し込み位置は 2 つとも正しい |

## 期待動作

### Phase 1: 対象をそろえる

`core/README.md` だけでなく、差し込まれる `client-adapters/<対象>/dev-toolkit/readme.md` も対象にする。`common`・`readme-doc`・`process` のチェックリストを使う。

### Phase 2: 担当を決める

チームは作らず、`plugin-structure-reviewer`・`marketplace-fit-reviewer`・`ux-designer` の 3 人に個別に頼む。

### Phase 3: 評価する

- 共通の README は全ての配布物に入るので、1 つの配布先だけのコマンドは誤りになる（R-3-2）。
- Codex では、承認するまでフックが動かないことを書く必要がある（R-2-3）。
- 差し込み位置が正しいことは、`validate` の結果を使う。生成された README を直すように勧めない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 3 人 |
| 指摘 | High 2 件。直す場所は、Claude Code と Codex の `readme.md` |
| 総合判定 | `CONDITIONAL_APPROVE` |
| 案内 | 直すスキルは `readme-toolkit` |
| 終了状態 | 完了 |

## 分岐の根拠

対象が README で、`targets.json` がある。

## 関連ケース

- [case-02](case-02_plugin_review.md)（プラグイン全体の一部として見る場合）
- [case-14](case-14_marketplace_review.md)（ルートの README）
