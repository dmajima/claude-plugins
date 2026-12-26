# Case 05: 非対話で作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` に `/check` コマンドを非対話で作って」 |
| 引数 | プラグイン `dev-toolkit`、コマンド `check`、スキル `inspect`、効果「仕様書を配布前に確認する」、引数 `<対象のファイル>` |
| フラグ | `--non-interactive` |
| 既存状態 | 新構成。スキル `inspect` がある。同じ名前のコマンドは無い |

## 期待動作

### Phase 1: 項目を確かめる

名前・置き場・受け持つスキル・効果がそろっているので、尋ねずに進める。

### Phase 2: 足す

`add-command` に `--apply` を付けて書く。版を上げ、`build` と `validate` を通す。増えたコマンドを承認待ちに書く。

### Phase 3: 報告する

質問はしない。動かしていなければ、動作は未確認と書く。

必要な項目が足りないか、スキルが見つからなければ、何も書かずに止まる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作られるファイル | `client-adapters/claude-code/dev-toolkit/commands/check.md` |
| 質問 | 無い |
| 報告 | 変えたファイル、検査の結果、承認待ちの項目、未確認の項目 |
| 終了状態 | 生成と検査まで成功 |

## 分岐の根拠

`--non-interactive` があり、必要な項目がそろっている。

## 関連ケース

- [case-01](case-01_new_command_interactive.md)（対話の場合）
- [case-06](case-06_non_interactive_collision.md)（名前が重なる場合）
