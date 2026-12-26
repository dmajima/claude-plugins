# コマンドのチェックリスト

コマンドは Claude Code だけの部品。新構成では `client-adapters/claude-code/<名前>/commands/`、旧構成では `commands/` か manifest が指す場所にある。
出典: [命名とファイルの形式](../../../../references/policies/conventions-naming.md) の 1.1 と 6 節、[引数の方針](../../../../references/policies/argument-policy.md)、[コマンドの手順](../../../command-toolkit/references/procedures.md)

## CMD-1. 置き場と名前

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| CMD-1-1 | High | 新構成で、ほかの配布先のアダプターや、正本の側にコマンドを置いていない | `validate`（`LAYOUT_ENTRY`） |
| CMD-1-2 | Critical | 同じプラグインのスキルと、名前が重ならない | `validate`（`COMMAND_COLLISION`）、旧構成は `run_checks.py`（`P-1-7`） |
| CMD-1-3 | Medium | 同じことを、ほかの配布先ではスキルから始められる。無いなら「Claude Code だけ」と、移行対応表か README の制限に書いてある | 人 |

## CMD-2. frontmatter

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| CMD-2-1 | Critical | frontmatter を読め、説明と本文がある | `validate`（`COMMAND_FORM`）・`run_checks.py`（frontmatter 不正） |
| CMD-2-2 | Medium | 説明が 60 文字まで | `run_checks.py`（コマンド description） |
| CMD-2-3 | Low | 説明が効果を 1 つだけ述べ、引数の仕様を含まない | 人 |
| CMD-2-4 | High | 引数を取るなら、1 行の `argument-hint` がある | `run_checks.py`（argument-hint） |
| CMD-2-5 | Medium | `argument-hint` が 60 文字まで。必須は `<…>`、省けるものは `[…]` で書いている | 長さは `run_checks.py`、書き方は人 |

## CMD-3. 本文

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| CMD-3-1 | High | 呼び出すスキルが実在し、引数の全体をそのまま渡している。位置の指定や、命令を埋め込んで動かす形を使っていない | 人 |
| CMD-3-2 | High | 判定・手順・既定値・質問の文をコマンドに書かず、スキルの側に置いている。対応するスキルの無い「Claude Code だけ」のコマンドは除く | 人 |
| CMD-3-3 | Medium | 複数のスキルへ振り分ける表を、入口のスキルに置いている。コマンドの中に置くのは、旧構成か、決定がある場合（`/extension` は ADR-007）だけで、当てはまらないときの動きも書いてある | 人 |
| CMD-3-4 | High | 実行させる長い処理を、本文に直書きしていない | `run_checks.py`（実行用インラインスクリプト） |

## CMD-4. 安全

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| CMD-4-1 | Critical | 引数の値を、シェルで評価する形で埋め込んでいない | 人 |
| CMD-4-2 | High | 削除・上書き・公開につながる引数は、起動の前に、対象と影響を示して確かめる | 人 |

## CMD-5. 作り替え

処理を持つコマンドを、スキルを呼ぶだけの形に直したときだけ。ほかは NA。

| 項目 | 重大度 | 確かめること | 見るもの |
|---|---|---|---|
| CMD-5-1 | High | 引数、既定値、確認の場面、独立した実行、許す道具、呼び出しの名前が保たれている | 人。前と同じ引数で動かして見比べる |
