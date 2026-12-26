# mit-license-toolkit

プラグインに MIT ライセンスを付け、`LICENSE`・`plugin.json`・第三者の資料の台帳がそろっているかを照合するスキル。

## このドキュメントについて

人向けの説明。AI エージェントは、実行のときにこの README を参照せず、[スキルの手順](SKILL.md) に従う。

## 使い方

Claude Code では `/extension-toolkit:mit-license-toolkit`、Codex では `$extension-toolkit:mit-license-toolkit`、Copilot CLI では `/mit-license-toolkit` で指定できる。導入の手順は [プラグインの README](../../README.md) にある。

| 依頼の例 | 行うこと |
|---|---|
| 「`dev-toolkit` に LICENSE を追加して」 | 著作権者と年を確かめ、変更の予定を示し、承認の後に書く |
| 「保存してある Acme 社の情報で付けて」 | 保存済みの情報から選んで使う |
| 「ライセンスがそろっているか確かめて」 | 正本と配布物を照合し、足りないものを示す。何も変えない |
| 「この Apache-2.0 の Schema を含めたい」 | 出典・版・ライセンスを確かめ、台帳と本文を足す |

### 非対話の指定

| 指定 | 内容 |
|---|---|
| `--non-interactive` | 尋ねない。足りない値があれば、何も変えずに止まる |
| `--copyright-year <年>`・`--copyright-holder <名前>` | 使う値。`2024-2026` のような範囲も書ける |
| `--author <名前>` | `plugin.json` に作者名が無いときだけ入れる |
| `--license-id <ID>` | 保存済みの情報から選ぶ |
| `--save`・`--no-save` | 使った値を保存するか。既定は保存しない |

## 知っておくこと

- 扱うのは MIT だけ。ほかのライセンスで配るプラグインは、この toolkit の生成と公開の対象外になる。
- 著作権者は推測しない。分からなければ尋ねる。
- 書く前に必ず予定を示す。示した後で対象が変わっていたら、書かずに止まる。
- 保存する情報（著作権者の氏名と年）は、対象リポジトリの `.agent/.local/plugins/extension-toolkit/license-info.json` に置く。コミットするものではない。
- 第三者の資料を含めてよいかは、条件を読んで人が決める。このスキルは、出典と本文を配布物に漏れなく入れるところを受け持つ。

## 動作要件

Python 3.11 以上（標準ライブラリだけを使う）。配布物の生成と検査には Node.js 24 以上と Git。

## スクリプトを直接使う

```sh
python scripts/license/apply_license.py <対象> --year 2026 --holder "Acme Corporation"
python scripts/license/verify_license.py <対象>
```

対象は `sources/<名前>` か `plugins/<名前>`。1 つ目は予定と `digest` を出すだけで、`--apply <digest>` を付けると書く。2 つ目は配布物（`distributions/<対象>/<名前>`）も照合できる。

## 関連するスキル

| スキル | 関係 |
|---|---|
| `plugin-toolkit` | プラグインを作るときに、最初の `LICENSE` を置く |
| `readme-toolkit` | README の「ライセンス」の節 |
| `marketplace-publish` | 公開の前に、このスキルのスクリプトで照合する |
