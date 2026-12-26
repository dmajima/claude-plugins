# Case 12: ある配布先に無い機能へのリンクがある

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「README のリンク切れを直して」 |
| 引数 | `--plugin dev-toolkit` |
| 既存状態 | 新構成。`core/README.md` から、Codex と標準版で未対応の `private-helper` スキルと、Claude Code の `commands/check.md` にリンクしている。`validate` が `REFERENCE_BROKEN` を出している |

## 期待動作

### Phase 1: 配布先ごとに分ける

- どのリンクが、どの配布先で切れるかを、理由コードの場所から挙げる

### Phase 2: 直す

- 2 つのリンクを `core/README.md` から外し、使える配布先の `readme.md` に移す
- 未対応のスキルは、生成される「使えない機能」に理由と一緒に出るので、文章で重ねない
- リンクを通すために、配布先へスキルを足さない。公開する範囲を変える判断は `plugin-toolkit` に渡す

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `core/README.md`、使える配布先の `readme.md`、版、配布物 |
| 検査 | `REFERENCE_BROKEN` が 0 件 |
| 終了状態 | 成功 |

## 分岐の根拠

リンク先が、一部の配布物だけにある。

## 関連ケース

- [case-02](case-02_skill_readme_update.md)（全ての配布物で切れる場合）
