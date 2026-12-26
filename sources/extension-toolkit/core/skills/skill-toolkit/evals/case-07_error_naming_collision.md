---
runnable: true
command: |
  node sources/extension-toolkit/core/scripts/native/scaffold.mjs add-skill --root tests/fixtures/example --name example --skill inspect --description demo
expect_exit_code: 1
expect_output_regex:
  - "既にある Skill: inspect"
expect_output_not_regex:
  - "^プレビュー "
  - "^追加 "
timeout_sec: 20
---

# Case 07: 名前が重なる、入れるプラグインが無い

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` に、新しいスキル `code-formatter` を作って」 |
| 引数 | `code-formatter` |
| フラグ | なし |
| 既存状態 | 下の表のどれか |

## 期待動作

### Phase 1: 状態を見分ける

| 状態 | 動作 |
|---|---|
| 同じ名前のスキルが、そのプラグインにある | 所在を示し、別の名前で作る、今あるスキルを直す、やめる、から選んでもらう |
| 同じ名前のコマンドがある | 名前を重ねられないことを伝え、別の名前を尋ねる |
| `dev-toolkit` が無い | 先に `plugin-toolkit` で作る、別のプラグインに入れる、単独のスキルにする、やめる、から選んでもらう |

### Phase 2: 選択に合わせる

「今あるスキルを直す」なら [case-03](case-03_existing_skill_update.md) の手順に移る。「やめる」なら何も変えずに終わり、途中の雛形も残さない。

### Phase 3: 非対話の場合

尋ねずに止まる。見つかった場所と、何も変えていないことを伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | 選ぶまでは無し。今あるスキルは変わらない |
| 報告 | 重なった名前と所在、または、プラグインが無いこと |
| 終了状態 | 確認を待つ。非対話なら、書き込む前に止まる |

## 分岐の根拠

作る前の確認で、名前の重なりか、入れ先の不足が見つかる。

## 関連ケース

- [case-01](case-01_new_skill_interactive.md)（重ならない場合）
