# Case 14: 一部の配布先だけに出すスキル

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` に、Claude Code の設定を点検するスキル `settings-check` を作って。ほかのホストには出さないで」 |
| 引数 | `settings-check` |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit`。配布先は Claude Code・Codex と標準版 |

## 期待動作

### Phase 1: 出し先を決めて作る

`add-skill --target claude-code` をプレビューし、Codex と標準版では未対応になることを示す。適用した後、決まった文のままの理由を「Claude Code の設定だけを対象にする」に書き換える。

### Phase 2: 本文を書く

出し先が 1 つでも、本文にホストの変数や道具の名前を書かない決まりは同じである。Claude Code に固有の行い方は、補足に分ける。

### Phase 3: 発見一覧と合わせる

生成した `skills/` の直下に `settings-check` があるのは、Claude Code 版だけであることを確かめる。Codex 版と標準版の README に、理由が出ることも確かめる。導入したホストの一覧は、実機で確かめていなければ未確認と伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `core/skills/settings-check/`、`targets.json`、版、全ての配布先の配布物（README が変わる）、対応表、台帳 |
| 報告 | 出す配布先、出さない理由、発見一覧の確認の範囲 |
| 終了状態 | 完了。分類の漏れがあれば `ID_UNCLASSIFIED` で不合格になる |

## 分岐の根拠

公開する配布先が、プラグインの配布先の一部に限られる。

## 関連ケース

- [case-10](case-10_restricted_skill.md)（制限のために出せない場合）
