# Case 02: 新しいプラグインに、手元のスキルを移す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「新しいプラグイン `dev-toolkit` を作って、手元のスキル `code-formatter` を移管して」 |
| 引数 | `dev-toolkit --include skill:code-formatter` |
| フラグ | なし |
| 既存状態 | `dev-toolkit` は無い。`code-formatter` は、プロジェクトの `.claude/skills/code-formatter/` にある。frontmatter に `allowed-tools`、本文に `$ARGUMENTS`、スキルの下に `requirements.txt` と環境を作るスクリプトを持つ |

## 期待動作

### Phase 1: 入れ物を作る

[case-01](case-01_new_shell_only.md) と同じ手順で `dev-toolkit` を作る。最初のスキルの名前を `code-formatter` にする。

### Phase 2: 移す元を決める

プロジェクトと利用者の設定の両方に同じ名前があれば、どちらを移すかを尋ねる。移す前の内容の要約値を控える。

### Phase 3: 写して分ける

[移すときの規則](../references/migration-rules.md) の 3 節に沿って書き換える。

| 元の内容 | 移した後 |
|---|---|
| `name`・`description` | 正本の SKILL.md |
| `allowed-tools` | `client-adapters/claude-code/dev-toolkit/skills/code-formatter.json` |
| 本文の `$ARGUMENTS` | 依頼にある対象を読み取る手順 |
| スキルの下の `requirements.txt` | `core/scripts/setup/requirements.txt` にまとめる |
| 環境を作るスクリプト | 写さない。プラグイン直下の 1 組を使う |

### Phase 4: 配布先を決める

書き換えて Claude Code に頼らなくなったかを確かめる。頼る箇所が残れば、Codex と標準版では未対応に分類し、理由を書く。

### Phase 5: 依存の版が食い違う場合

同じパッケージが別の版で既に書かれていれば、次から選んでもらう。

| 選択 | 動作 |
|---|---|
| 新しい版に合わせる | プラグイン直下の該当する行だけを直す |
| 今の版を残す | 一覧は変えず、スキルが求める版と違うことを伝える |
| 移すのをやめる | 写したものと、プラグインの登録だけを取り除く。移す元は変えない |

### Phase 6: 確かめる

移す元の要約値が変わっていないことを確かめ、生成と検査を通す。元と同じ依頼で動かして、結果を比べる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `dev-toolkit` の一式。移す元は変わらない |
| 報告 | 移したもの、書き換えた箇所、出さない配布先と理由、動かして比べた結果 |
| 終了状態 | 完了。やめた場合は、元の状態に戻ったことを伝える |

## 分岐の根拠

移す元が指定され、入れるプラグインがまだ無い。

## 関連ケース

- [case-03](case-03_add_to_existing.md)（プラグインが既にある場合）
- [case-07](case-07_target_classification.md)（制限の付いたスキルの場合）
