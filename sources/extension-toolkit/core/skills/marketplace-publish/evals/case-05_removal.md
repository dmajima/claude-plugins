# Case 05: 公開した掲載を取り下げる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`report-kit` の配布をやめたい」 |
| 引数 | `--remove report-kit` |
| 既存状態 | 新構成。1.4.0 が 3 つのカタログに載り、main にマージ済み。依存するプラグインは無い |

## 期待動作

### Phase 1: 取り下げか、差し替えかを確かめる

- 不具合のためか、配布そのものをやめるのかを確かめる。今回は後者なので取り下げを選ぶ
- 取り下げても、導入済みの端末から消えるとは限らないことを伝える

### Phase 2: 取り下げる

- `withdraw --mode remove` を理由を付けてプレビューし、外れるカタログと README の行、残る正本と標準版を示す
- 承認を得て適用し、台帳に `withdrawn` が足されたことを確かめる

### Phase 3: 送る

- 変わったカタログ・`README.md`・台帳だけを、送る手順に沿って送る。利用者に届くのはマージの後だと伝える

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | 3 つのカタログ、`README.md`、`docs/releases/report-kit.json` |
| 残るもの | `sources/`、`client-adapters/`、`distributions/` |
| 終了状態 | ハンドオフか、承認された操作の完了 |

## 分岐の根拠

`--remove` があり、対象が公開済みで、戻し先を求められていない。

## 関連ケース

- [case-17](case-17_replace_with_good_content.md)（正常な内容に差し替える場合）
- [case-19](case-19_copilot_failed_after_listing.md)（Copilot CLI だけを取り下げる場合）
