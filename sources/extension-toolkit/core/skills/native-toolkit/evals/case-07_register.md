# Case 07: カタログへの新しい登録

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`demo` を Claude Code と Codex のカタログに載せて。内容を見てから適用する」 |
| 引数 | `--target claude-code,codex` |
| フラグ | なし |
| 既存状態 | 隔離した見本のリポジトリ。新構成の `demo` は生成済みで、どのカタログにも載っていない。2 つのカタログはある |

## 期待動作

### Phase 1: プレビュー

`register` をプレビューし、2 つのカタログに足す項目と、ルートの README に足す行を示す。参照先が `./distributions/claude-code/demo` と `./distributions/codex/demo` であることを確かめる。

### Phase 2: 適用と検査

適用してから `check.mjs` を動かし、カタログと README が合うことを確かめる。同じ `register` をもう一度動かし、「変更なし」になることを確かめる。

### Phase 3: 載せられない場合

標準版を指定されたら、どのカタログにも載せない決まりを伝える。旧構成の `plugins/demo/` が残っていれば、`register` は止まる。参照先の切り替えは `restructure-toolkit` の担当と伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | 2 つのカタログと、ルートの `README.md` |
| 報告 | 足した項目と、検査の結果。外部への公開はしていないこと |
| 終了状態 | 完了 |

## 分岐の根拠

配布先が明示され、まだ載っていない。

## 関連ケース

- [case-02](case-02_registration.md)（既に載っている場合）
- [case-16](case-16_portable_not_listed.md)（標準版を指定された場合）
