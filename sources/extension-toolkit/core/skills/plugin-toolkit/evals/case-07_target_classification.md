# Case 07: 制限の付いたスキルの、配布先の分類

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「手元のスキル `collect` を `dev-toolkit` に移管して。全部の配布先に出して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit`。配布先は 4 つ。`collect` の frontmatter に `user-invocable: false` があり、`dev-toolkit` のスキル `report` から呼ばれる |

## 期待動作

### Phase 1: 制限を見つける

`user-invocable: false` は、利用者に直接起動させない制限（`internal`）に当たる。写すだけでは制限が消えるので、宣言が要ることを伝える。

### Phase 2: 分類する

| 配布先 | 分類 | 理由 |
|---|---|---|
| Claude Code・Copilot CLI | 必須 | 制限を表す項目がある。アダプターに `user-invocable: false` を重ねる |
| Codex・標準版 | 未対応 | 制限を表す項目が無い |

`targets.json` の `restrictions` に `"collect": ["internal"]` を書く。

### Phase 3: 依頼との違いを伝える

全部の配布先には出せないこと、注意書きを付けて出しても制限にならないことを伝える。Codex と標準版で `report` の手順が `collect` 無しで成り立つかを確かめ、成り立たなければ `report` の扱いも尋ねる。制限を外して全部に出すなら、利用者が直接起動できるようになると伝え、承認を得る。

### Phase 4: リンクを見直す

`core/README.md` や `report` の本文に `collect` のファイルへのリンクがあれば、名前だけにする。残すと、Codex と標準版で `REFERENCE_BROKEN` になる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `core/skills/collect/`、`targets.json`、Claude Code と Copilot CLI の `skills/collect.json`、版、配布物、対応表、台帳 |
| 報告 | 出さない配布先と理由、`report` への影響 |
| 終了状態 | 検査に合格する。宣言が無ければ `RESTRICTION_UNDECLARED`、表せない配布先に出そうとすれば `RESTRICTION_UNEXPRESSED` で不合格になる |

## 分岐の根拠

移すスキルに制限があり、それを表せない配布先がある。

## 関連ケース

- [case-02](case-02_shell_with_migration.md)（制限の無いスキルの場合）
