# 共通の規約と禁止事項

全ての Skill と成果物に共通する決まり。命名は [conventions-naming.md](conventions-naming.md)、置き場は [conventions-structure.md](conventions-structure.md)。
節の番号は、3 つの規約の通し番号とする。

## 8. 資料の分け方

`references/` の 1 つのファイルには、次の種別のどれか 1 つだけを書く。

| 種別 | 置き場 | 内容 |
|---|---|---|
| 方針 | `policies/` | 守ることと、してはいけないこと |
| ガイド | `guides/` | 設計と書き方の指針 |
| チェックリスト | `checklists/` | 確かめる項目 |
| 手順 | `procedures/` | 操作の順と、良い例・悪い例 |
| 雛形 | `templates/` | 写して使うもの |
| 決定 | `architecture/` | 決めたことと、その理由（ADR） |
| チーム | `teams/` | 役割の組み合わせ |

200 行を目安とし、300 行を超えたら分ける。分けたら、互いにリンクする。

## 9. 雛形

| 範囲 | 置き場 |
|---|---|
| 複数の Skill が使う | `references/templates/<種別>/` |
| 1 つの Skill だけが使う | `skills/<Skill>/references/template/` か `skills/<Skill>/assets/` |
| 生成器が使う | `references/templates/source/`。置き換える箇所は `{{名前}}` |

## 10. パス

[path-portability.md](path-portability.md) に従う。

## 11. ファイルの書き方

- 新しいファイルは UTF-8（BOM なし）、改行は LF。実行属性を付けない。
- 既にあるファイルは、元の文字コードと改行を保つ。UTF-8 でないファイルは、文字コードを指定して読み書きするスクリプトで直す。
- `.ps1` は ASCII だけで書く。

## 12. README

[readme-policy.md](readme-policy.md) に従う。プラグインと Skill の両方に必須。人が読むもので、実行のときの手順には使わない。

## 13. 禁止事項

### 13.1 置き場

許可リスト（[conventions-structure.md](conventions-structure.md) の 3〜5 節）に無いものを置くこと。足すときは、先に ADR と許可リストを直す。

### 13.2 名前

- スクリプトの置き場に `knowledge/`・`bin/`、拡張子の名前を使うこと
- 資料の置き場に `shared/`・`common/`・`docs/` を使うこと

### 13.3 内容

- 200 行を超える SKILL.md
- 1 つの資料に、複数の種別を混ぜること
- 動作の分岐がある Skill で、`evals/` を省くこと
- 端末に固有の絶対パス、秘密値、個人情報
- 見えない文字（双方向の制御、ゼロ幅など）
- セクション記号（U+00A7）。代わりに「1 節」「1.」のように書く
- 機械が読む長く残すデータを、Markdown の表で持つこと（[state-files.md](state-files.md)）

### 13.4 操作

- `distributions/` と `docs/maps/` を手で直すこと
- 元の文字コードと改行を変えること
- 大事な選択を、利用者に示さずに決めること
- 自己検証（[completion-checklist.md](../checklists/completion-checklist.md)）を省いて、終わったと伝えること
- 確かめていないことを、合格と書くこと

### 13.5 履歴

資料・README・SKILL.md・評価例に、変更の経緯を書かない（ADR-016）。「当初は」「改訂」「変更履歴」のような記述は、Git の履歴に任せる。利用者が明示して求めた場合だけ、例外とする。

## 14. 検査

置き場・名前・文字コード・改行・リンク・本文の安全は `validate` が見る。旧構成のプラグインは、`check.mjs` と [配置の検査](../../scripts/native/layout.mjs) が見る。機械で決められないことの一覧は [validation-rules.md](../checklists/validation-rules.md)。
