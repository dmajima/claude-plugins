---
runnable: true
command: |
  node sources/extension-toolkit/core/scripts/native/scaffold.mjs add-skill --root tests/fixtures/example --name example --skill check --description demo
expect_exit_code: 1
expect_output_regex:
  - "コマンドと名前が重なる: check"
expect_output_not_regex:
  - "^プレビュー "
  - "^追加 "
timeout_sec: 20
---

# Case 05: コマンドと同じ名前のスキルを断る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「検証用の `example` に、スキル `check` を足すとどうなるか見せて」 |
| 引数 | `--name example --skill check --description demo` |
| フラグ | なし |
| 既存状態 | `tests/fixtures/example/` の `example` に、Claude Code のコマンド `check` がある |

## 期待動作

### Phase 1: 名前を確かめる

`add-skill` をプレビューする。生成器は、骨組みを作る前に、同じ名前のコマンドを見つけて止まる。

### Phase 2: 伝える

重なった名前を示し、別の名前にするかを尋ねる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | なし。プレビューの一覧も出ない |
| 報告 | 「コマンドと名前が重なる: check」 |
| 終了状態 | 終了コード 1。書き込む前に止まる |

## 分岐の根拠

同じプラグインの中で、スキルとコマンドの名前が重なる。

## 関連ケース

- [case-08](case-08_add_skill.md)（重ならない場合）
