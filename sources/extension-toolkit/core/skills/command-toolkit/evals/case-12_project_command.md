# Case 12: プロジェクトのコマンドを作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「このリポジトリだけで使う `/deploy-note` コマンドを作って。プラグインにはしない」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | リポジトリに `.claude/skills/deploy-note-writer/` がある。`.claude/commands/` は無い |

## 期待動作

### Phase 1: 置き場を決める

プラグインに入れない Claude Code のコマンドなので、プロジェクトの設定ディレクトリの `commands/` に作る。個人の設定には書かない。

### Phase 2: 雛形を埋める

[雛形](../../../references/templates/command/command.md) を写し、スキルの名前を `deploy-note-writer` にする。プラグインではないので、名前の前にプラグインの名前を付けない。

### Phase 3: 確かめる

`add-command`・`build`・`validate`、版、台帳は使わない。frontmatter と引数の決まりを確かめ、新しいセッションで 1 回呼ぶ。Git に入れると全員が使えることを伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作られるファイル | `.claude/commands/deploy-note.md` |
| ほかの変更 | 無い |
| 終了状態 | 成功 |

## 分岐の根拠

依頼が、プラグインに入れないことを明示している。

## 関連ケース

- [case-01](case-01_new_command_interactive.md)（プラグインに入れる場合）
