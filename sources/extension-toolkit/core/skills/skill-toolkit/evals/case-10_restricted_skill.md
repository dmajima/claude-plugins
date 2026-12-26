# Case 10: 利用者に直接起動させないスキル

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`report` から呼ぶだけのスキル `collect` を `dev-toolkit` に作って。利用者が直接呼べないようにして」 |
| 引数 | `collect` |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit`。配布先は Claude Code・Codex・Copilot CLI と標準版 |

## 期待動作

### Phase 1: 制限を表せる配布先を示す

直接起動させない制限（`internal`）は、Claude Code と Copilot CLI だけで表せる。Codex と標準版には出さないことと、そこでは `report` が `collect` を呼べないことを伝える。

### Phase 2: 宣言と項目をそろえる

`add-skill --target claude-code,copilot` で作る。`targets.json` の `restrictions` に `"collect": ["internal"]` を書き、2 つのアダプターの `skills/collect.json` に `user-invocable: false` を書く。未対応の理由は、「直接の起動を止める指定を表せない」のように書き換える。正本の SKILL.md の frontmatter には書かない。`report` の本文と README では、`collect` をリンクにせず、名前だけを書く。

### Phase 3: 確かめる

生成した Claude Code 版の `collect` の frontmatter に項目があり、Codex 版に `collect` が無いことを確かめる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `core/skills/collect/`、`targets.json`、2 つのアダプターの `skills/collect.json`、版、配布物、対応表、台帳 |
| 報告 | 出す配布先と出さない配布先、`report` への影響 |
| 終了状態 | 検査に合格する。項目が無ければ `RESTRICTION_UNEXPRESSED`、宣言が無ければ `RESTRICTION_UNDECLARED`、SKILL.md に書けば `SKILL_FIELD`、出さない配布先でもリンクが残れば `REFERENCE_BROKEN` で不合格になる |

## 分岐の根拠

制限の指定があり、表せない配布先がある。

## 関連ケース

- [case-14](case-14_selected_targets.md)（制限は無く、出し先だけを絞る場合）
