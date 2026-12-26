# Case 07: コマンドのレビュー

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` の `/clean` コマンドをレビュー」 |
| 引数 | `client-adapters/claude-code/dev-toolkit/commands/clean.md` |
| フラグ | なし |
| 既存状態 | 新構成。引数を受け取り、作業フォルダの削除を行うスキルへ渡すコマンド |

## 期待動作

### Phase 1: 種類を見分ける

コマンドは Claude Code だけの部品なので、`common`・`command`・`process` のチェックリストを使う。Claude Code 以外の配布先でも、スキルから同じことを始められるか（CMD-1-3）も見る。

### Phase 2: 担当を決める

チームは作らず、次の担当に個別に頼む。

| 担当 | 加える理由 |
|---|---|
| `plugin-structure-reviewer`・`description-trigger-reviewer`・`implementation-engineer` | 基本の 3 人 |
| `security-engineer` | 戻しにくい操作（削除）につながる |
| `ux-designer` | 引数を受け取る |

### Phase 3: 評価する

`argument-hint` の有無と長さ、説明の長さは `run_checks.py` の結果を使う。呼び出すスキルの実在、引数の渡し方、削除の前に確かめているかは、担当が見る。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 5 人。互いに独立して評価する |
| 報告 | 指摘、3 つの面、総合判定、通過記録 |
| 終了状態 | 完了 |

## 分岐の根拠

対象がコマンドで、引数を受け取り、戻しにくい操作につながる。どちらにも当たらないコマンドなら、基本の 3 人だけでよい。

## 関連ケース

- [case-20](case-20_manifest_commands.md)（旧構成で、置き場が manifest に書かれている場合）
- [case-22](case-22_no_argument_command.md)（引数を取らない場合）
