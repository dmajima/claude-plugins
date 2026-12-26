# ライセンスの方針

extension-toolkit で作る・直す・公開する全てのプラグインに、MIT ライセンスを付ける（ADR-029）。付与・更新・照合は [mit-license-toolkit](../../skills/mit-license-toolkit/SKILL.md) が行う。

## 1. 採用するライセンス

MIT（SPDX の識別子は `MIT`）だけを扱う。ほかのライセンスにすると、生成と検査がリリース条件の不合格にし、公開の手順も止まる。MIT 以外で配りたいという依頼には、この toolkit の対象外だと伝える。

## 2. 置くもの

### 2.1 場所

| もの | 新構成 | 旧構成 |
|---|---|---|
| `LICENSE` | `sources/<名前>/core/` | `plugins/<名前>/` |
| `license` の値（`MIT`） | `core/plugin.json` の 1 か所。各配布先の manifest へは生成器が写す | `.claude-plugin/plugin.json` と `.codex-plugin/plugin.json` のうち、ある方の全て |
| README の「ライセンス」の節 | `core/README.md` | `README.md` |
| 第三者の資料の台帳と、ライセンスの本文 | 2.4 節 | 直下には置けないので、`references/` の中に置く |

`distributions/` の `LICENSE` は生成物なので、直さない。Skill ごとの `LICENSE` は置かない。プラグインの `LICENSE` が全体に及ぶ。

### 2.2 LICENSE の本文

```text
MIT License

Copyright (c) {year} {copyright_holder}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

OSI と SPDX が公開している標準文と、一字一句同じにする。変えるのは、年と著作権者だけ。
正典は [mit-license-toolkit の雛形](../../skills/mit-license-toolkit/references/template/LICENSE)で、`create` が使う [雛形](../templates/plugin/LICENSE)と上の本文は、その写しである。直すときは 3 か所を同じ内容にする。

### 2.3 著作権の行

- 形は `Copyright (c) <年> <著作権者>`。1 行だけにする。
- 年は 4 桁か、`2024-2026` のような範囲。
- 著作権者が分からなければ、作者名や Git の設定から推測せずに、利用者に確かめる。
- `create` は、`--copyright-holder` を省くと作者名を、`--year` を省くと今年（UTC）を使う。違うときは明示する。

### 2.4 第三者の資料

ほかの人が作ったコード・文章・Schema・データを、そのままか、直して含めるときは、正本に次の 2 つを置く。

| 置くもの | 内容 |
|---|---|
| `core/THIRD_PARTY_NOTICES.md`（出典の台帳） | 資料ごとに、名前、置き場、出典（URL と、版かコミット、取得日）、ライセンス（本文へのリンク）、変更の有無 |
| `core/licenses/<SPDX の識別子>.txt` | ライセンスの本文の全文 |

- どちらか片方だけでは、検査で不合格になる。本文は、台帳のどれかの資料から参照されていること。
- 生成器が、全ての配布物に入れる。`targets.json` には書かない。
- 資料の中にある著作権表示とライセンス表示は消さない。Apache-2.0 の資料に `NOTICE` があれば、その内容も台帳に写す。
- `plugin.json` の `license` は `MIT` のままにする。第三者の資料が別のライセンスであることは、台帳と README に書く。
- 利用者の端末で導入する依存（`requirements.txt` のパッケージなど）は、配布物に入らないので対象外。

含めてよいかは、条件を読んで人が決める。表示を条件に再配布と改変を認めるもの（MIT、BSD、Apache-2.0、CC BY 4.0 など）は、台帳と本文を付ければ含められる。同じ条件での公開を求めるもの（GPL など）、改変や営利の利用を禁じるもの、ライセンスが書かれていないものは、含める前に止まって利用者に確かめる。

## 3. ライセンス情報の保存

著作権者や年を、次回のために保存できる。保存するのも、保存したものを使うのも、利用者がそう決めたときだけ。

### 3.1 保存先

対象リポジトリの `.agent/.local/plugins/extension-toolkit/license-info.json`。読み書きは [共有スクリプト](../../scripts/_shared/work/work.mjs)の `settings` に、下の Schema を渡して行う。別の場所にあるファイルは、利用者が場所を示したときだけ読む。探しに行かない。
氏名を含むので、リポジトリにコミットしない。除外の設定に入っていなければ、`.gitignore` に足すかを利用者に確かめる。断られても保存は続ける。答えは同じ場所の `workspace.json` に残り、次からは尋ねない。

### 3.2 書式

正本は [license-info.schema.json](../../skills/mit-license-toolkit/scripts/license/license-info.schema.json)。下の表に無い項目があると、読み書きが止まる。

```json
{
  "formatVersion": 1,
  "version": 1,
  "licenses": [
    {
      "id": "company",
      "type": "MIT",
      "copyright_year": "2026",
      "copyright_holder": "Acme Corporation",
      "author": "Acme Corporation",
      "label": "Acme 社のプロジェクト用"
    }
  ]
}
```

| 項目 | 必須 | 内容 |
|---|---|---|
| `formatVersion`・`version` | 必須 | 書式の版。どちらも `1`。`version` だけの前の書式は、`apply_license.py` と `verify_license.py` の `--info` に渡すときだけ読める |
| `licenses[].id` | 必須 | 登録の名前。英小文字・数字・ハイフンの kebab-case で、重ならないこと |
| `licenses[].type` | 必須 | `MIT` だけ |
| `licenses[].copyright_year`・`copyright_holder` | 必須 | 2.3 節の年と著作権者 |
| `licenses[].author` | 任意 | `plugin.json` の作者名。無いときだけ補う |
| `licenses[].label` | 推奨 | 選ぶときに見せる名前 |

## 4. 公開の前の照合

どれかが欠けていれば、公開を止めて `mit-license-toolkit` に渡す。

| 確かめること | 確かめる道具 |
|---|---|
| `LICENSE` があり、本文が標準文と同じで、年と著作権者が埋まっている | [verify_license.py](../../skills/mit-license-toolkit/scripts/license/verify_license.py) |
| manifest の `license` が `MIT` | 同じ。新構成では `validate` も見る（`RELEASE_LICENSE`） |
| 台帳とライセンスの本文がそろい、互いに対応している | 同じ。新構成では `validate` も見る（`RELEASE_NOTICES`） |
| README に「ライセンス」の節がある | 人が見る。無ければ `readme-toolkit` に渡す |

`validate` は、`LICENSE` の要点だけを見る。全文の照合は `verify_license.py` で行う。

## 5. README の「ライセンス」の節

プラグインの README の最後に置く。Skill の README には要らない。

```markdown
## ライセンス

[MIT License](LICENSE)

第三者の資料は、[出典の台帳](THIRD_PARTY_NOTICES.md)のとおり、それぞれのライセンスに従う。
```

最後の 1 行は、第三者の資料があるときだけ書く。

## 6. してはいけないこと

- `LICENSE` を置かずに公開すること、年や著作権者を雛形の印のまま残すこと
- 標準文を書き換えること
- 著作権者を推測で埋めること
- 出典かライセンスの分からない資料を含めること
- `license-info.json` をコミットすること
- 配布物の `LICENSE` や台帳だけを直すこと
