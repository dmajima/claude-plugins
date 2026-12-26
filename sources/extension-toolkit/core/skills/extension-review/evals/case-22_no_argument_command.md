# Case 22: 引数を取らないコマンド

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` の `/status` コマンドをレビュー」 |
| 引数 | `client-adapters/claude-code/dev-toolkit/commands/status.md` |
| フラグ | なし |
| 既存状態 | 新構成。説明にも本文にも引数が出てこない。外部の命令や戻しにくい操作は無い。`argument-hint` は書かれていない |

## 期待動作

### Phase 1: 当てはまる項目を分ける

引数の項目（CMD-2-4・CMD-2-5・CMD-4-1・CMD-4-2）を NA とし、「引数を取らない」と理由を書く。

### Phase 2: 担当を決める

引数を取らず、対話も戻しにくい操作も無いので、基本の 3 人に頼む。`ux-designer` と `security-engineer` は加えない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 担当 | 3 人 |
| `argument-hint` の指摘 | 0 件 |
| 終了状態 | 完了 |

## 分岐の根拠

コマンドが引数を取らない。

## 関連ケース

- [case-07](case-07_command_review.md)（引数を受け取る場合）
