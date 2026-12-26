# Case 08: 配布先を増やす

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` の配布先に Copilot CLI を足して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit`。配布先は Claude Code・Codex と標準版。スキル 2 件と、守りのフック `edit-guard`、編集の案内のフック `edit-advice` を持つ。SKILL.md は補足（`references/host.md`）を参照している |

## 期待動作

### Phase 1: 分類を決める

`targets.json` にある全ての項目を、Copilot CLI について分類する。スキルは必須、`edit-guard` は拒否を保証できないので未対応にする。`edit-advice` は、通知が届くことを実機で確かめるまで登録しないので、理由を「未実測」として未対応にする。

### Phase 2: 設定を書く

`client-adapters/copilot/dev-toolkit/` に `adapter.json`・`readme.md`・`host.md` を書く。最低対応版は、同じリポジトリのほかのプラグインとそろえる。`host.md` には、`edit-guard` による保護が無いことを書く。実機で確かめていないことは、どのファイルにも書かない。

### Phase 3: 生成と検査

Copilot CLI 版の全ての項目が、増えた範囲になる。増えるものを示して承認を得て、台帳の承認待ちに書く。版を上げる。

### Phase 4: 引き渡し

カタログへの登録は別の操作で、まだ載っていないことを伝える。実機で確かめていないことと、載せるなら全ての機能の影響と代わりの手順を承認待ちに書くことも伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `client-adapters/copilot/dev-toolkit/`、`targets.json`、版、`distributions/copilot/dev-toolkit/`、対応表、台帳 |
| 報告 | 出すものと出さないもの、理由、実機で確かめていないこと |
| 終了状態 | 完了。分類の漏れがあれば `ID_UNCLASSIFIED`、保護が無いことを書いていなければ `HOST_NOTES` で不合格になる |

## 分岐の根拠

今あるプラグインに、新しい配布先が増える。

## 関連ケース

- [case-01](case-01_new_shell_only.md)（作るときに配布先を選ぶ場合）
- [case-13](case-13_remove_target.md)（減らす場合）
