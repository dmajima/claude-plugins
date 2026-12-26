---
name: mit-license-toolkit
description: "プラグインに MIT の LICENSE を置き、著作権者・年と plugin.json の license を照合する。第三者の資料の台帳と本文もそろえる。「foo に LICENSE 追加」「MIT 設定」「license-info.json 編集」「他の人のコードを含めたい」で使う。Use when adding or checking a plugin's MIT license and third-party notices. SKIP for README (readme-toolkit), publishing (marketplace-publish) or non-MIT."
compatibility: Python 3.11 以上が要る。配布物の生成と検査には Node.js 24 以上と Git も要る。
---

# ライセンスの付与と照合

プラグインの `LICENSE`、manifest の `license`、第三者の資料の台帳を、[ライセンスの方針](../../references/policies/license-policy.md) に合わせてそろえる。
対象の決め方と進捗の残し方は [共通の進め方](../../references/authoring.md) に従う。

## 責務

- MIT の標準文に著作権者と年を入れた `LICENSE` を置き、`plugin.json` の `license` を `MIT` にする
- `LICENSE`・`plugin.json`・保存済みのライセンス情報（`license-info.json`）を照合する
- ライセンス情報を保存する、選ぶ
- 第三者の資料の出典の台帳（`THIRD_PARTY_NOTICES.md`）と、ライセンスの本文（`licenses/`）を正本に置く

## 責務外（他スキルが担当）

| 業務 | 担当 |
|---|---|
| プラグインを作る、版を上げる | `plugin-toolkit` |
| README の「ライセンス」の節 | `readme-toolkit` |
| 公開してよいかの判定 | `marketplace-publish`（照合には、このスキルのスクリプトを使う） |
| MIT 以外のライセンスで配ること | 対象外 |
| 第三者の資料を含めてよいかの法的な判断 | 利用者 |

## トリガー条件

- 「`foo` に LICENSE を追加」「MIT を設定して」「著作権者の名前を直して」
- 「ライセンス情報を登録」「`license-info.json` を編集」
- 「他の人のコードを含めたい」「出典の台帳を作って」
- 「ライセンスがそろっているか確かめて」
- ほかのスキルからの依頼

「Apache-2.0 で配りたい」は対象外と伝える。「README にライセンスの節を足して」は `readme-toolkit` へ渡す。

## 前提

| 決めること | 決まっていないとき |
|---|---|
| 対象のプラグイン | 尋ねる |
| 著作権者 | 尋ねる。作者名、Git の設定、ほかのプラグインから推測しない |
| 年（4 桁か、`2024-2026` の形） | 対話では今年を案として示して確かめる |
| 作者名 | 任意。`plugin.json` に無いときだけ補う |

Python は、[environment-setup-toolkit](../environment-setup-toolkit/SKILL.md) で用意した作業用の環境のものを絶対パスで使う。標準ライブラリだけで動く。

## 実行モード判定

| 依頼・引数 | 動作 |
|---|---|
| `--copyright-year` と `--copyright-holder` | その値を使う。保存済みの情報は読まない |
| `--license-id <ID>`、「保存した情報で」 | 保存済みの情報から選ぶ |
| 値の指定が無い | 値を伝えるか、保存済みの情報を使うかを尋ねる |
| 照合だけの依頼 | 手順 5 だけを行い、何も変えない |
| `--non-interactive` | 尋ねない。著作権者か、1 件に決まる `--license-id` が無ければ、何も変えずに止まる |

保存は、対話で認められたか、`--save` があるときだけ行う。`--no-save` は保存しない。

## 実行フロー

### 1. 対象を見分ける

| 対象 | 直す場所 |
|---|---|
| 新構成（`sources/<名前>/targets.json` がある） | `core/LICENSE` と `core/plugin.json`。配布先ごとの manifest は生成される |
| 旧構成（`plugins/<名前>/` だけ） | `LICENSE` と、ある方の manifest の全て。無い側の manifest は作らない |
| `distributions/` の下、取り込み済みの旧構成 | 直さない。正本（`sources/<名前>/core`）を直すと伝える |

### 2. 著作権者と年を決める

[手順](references/procedures.md) の 2 節と 3 節に従う。保存済みの情報が 2 件以上あれば、名前と年を示して選んでもらう。1 件でも、使う内容を示す。

### 3. プレビューを示す

[apply_license.py](scripts/license/apply_license.py) を `--apply` なしで動かし、変わるファイル、入る年と著作権者、置き換わる今の内容を示す。今の `LICENSE` が MIT でなければ、別のライセンスを消すことになるので、必ず伝える。

### 4. 適用する

承認を得たら、同じ引数に、プレビューの `digest` を付けて動かす。プレビューの後に対象が変わっていると止まるので、差分を見てプレビューからやり直す。

### 5. 生成して照合する

新構成では、版を上げて `build` と `validate` を通す（[生成の手順](../../references/native.md) の 3 節）。
[verify_license.py](scripts/license/verify_license.py) で、正本と、作り直した配布物を照合する。終了コードの意味は [手順](references/procedures.md) の 5 節にある。

### 6. 第三者の資料を含める

頼まれたときと、照合で台帳か本文の不足が見つかったときに行う。出典・版・ライセンスが確かめられた資料だけを、台帳と本文に足す（[手順](references/procedures.md) の 6 節）。
条件が分からないもの、同じ条件での公開を求めるもの、改変や営利の利用を禁じるものは、含める前に止まって確かめる。

### 7. 引き渡す

[完了前の確認](../../references/checklists/completion-checklist.md) で自己検証する。法的な文書なので、小さな変更でも、入った年・著作権者・台帳の内容を見せて承認を得る（ADR-032）。
README の「ライセンス」の節が無ければ、`readme-toolkit` に渡すことを示す。

## 重要な制約

- `LICENSE` の本文を、標準文から変えない。変えるのは年と著作権者だけ。
- 著作権者・出典・ライセンスを推測で埋めない。
- 保存と適用は、別々に確かめる。保存への同意を、適用への承認とみなさない。
- 保存済みの情報を探しに行かない。使うと決まったときだけ、決まった場所か、示された場所を読む。
- `license-info.json` をコミットしない。
- 第三者の資料の著作権表示とライセンス表示を消さない。
- 配布物だけを直さない。

## 参照

| 用途 | 資料 |
|---|---|
| 決まり、保存の書式、台帳の項目 | [ライセンスの方針](../../references/policies/license-policy.md) |
| スクリプトの使い方、保存、止まったとき | [手順](references/procedures.md) |
| 標準文の雛形 | [LICENSE](references/template/LICENSE) |
| 尋ね方と、スキルの呼び方 | [ホスト別の補足](../../references/host.md) |
