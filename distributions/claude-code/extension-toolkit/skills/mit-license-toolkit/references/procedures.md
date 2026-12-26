# ライセンスの手順

決まりは [ライセンスの方針](../../../references/policies/license-policy.md) にある。ここでは、道具の動かし方と、分かれ目を定める。

## 1. 使うもの

| 記号 | 値 |
|---|---|
| `PY` | 作業用の環境の python の絶対パス（3.11 以上） |
| `LICENSE_DIR` | [scripts/license/](../scripts/license/) の絶対パス。保存の書式の [Schema](../scripts/license/license-info.schema.json) もここにある |
| `WORK` | [work.mjs](../../../scripts/_shared/work/work.mjs) の絶対パス |
| `ROOT` | 対象リポジトリのルート |
| `OWNER` | ホストとセッションの短い名前（[共通の進め方](../../../references/authoring.md) の 2 節） |
| `TARGET` | 対象のプラグインの絶対パス。`sources/<名前>` か `plugins/<名前>` |

## 2. 保存済みの情報を使う

使うと決まったときだけ行う。

```sh
node "$WORK" settings get --root "$ROOT" --plugin extension-toolkit --file license-info.json --schema "$LICENSE_DIR/license-info.schema.json"
```

| 結果 | すること |
|---|---|
| `value` が `null`、`licenses` が空 | 保存は無い。3 節で値を集める |
| 登録が 1 件 | 名前・著作権者・年を示して使う |
| 登録が 2 件以上 | 名前（`label`）・著作権者・年を並べて選んでもらう。「新しく入れる」「やめる」も選べるようにする |
| `SETTINGS_INVALID` | `formatVersion` の無い前の書式か、壊れた JSON。前の書式なら、そのまま 4 節の `--info` に渡せる。壊れていれば、直さずに利用者に知らせる |
| `SCHEMA_MISMATCH` | 決まりに無い項目か、正しくない値がある。`problems` の場所を利用者に知らせる。勝手に直さない |
| 追跡済みのファイルか、リンクで止まった | 中身を読まずに知らせる |

`--license-id` があるときは、同じ id が 1 件だけのときに使う。無いか、2 件以上なら、別の登録で代えずに止まる。道具もこの条件で止まる。
利用者が別の場所のファイルを示したら、そのファイルだけを 4 節の `--info` に渡す。

## 3. 新しい情報を集める

足りないものだけを会話で尋ねる。

| 項目 | 決め方 |
|---|---|
| 著作権者 | 必ず尋ねる。個人名か法人名 |
| 年 | 今年を案にする。続けて直しているものは `2024-2026` のように範囲で書ける |
| 作者名 | 省けば変えない。`plugin.json` に無いときだけ入る |
| 登録の名前（`label`）と `id` | 保存するときだけ決める。`id` は著作権者の名前から、英小文字・数字・ハイフンの kebab-case で作り、重なれば `-2` を付ける |

値がそろったら、「保存する」か「今回だけ使う」かを確かめる。

保存するなら、書く前に `settings get` の `ignored` と `gitignoreAnswer` を見る。`ignored` が `false` で `gitignoreAnswer` が `null` なら、`.gitignore` に `/.agent/.local/` の 1 行を足すかを先に尋ねる。道具は除外されていなくても保存するので、後から尋ねると、氏名の入ったファイルがコミットに混ざり得る状態で残る。答えの記録があれば尋ねない。非対話なら足さずに保存し、除外されていないことを伝える。

```sh
node "$WORK" settings put --root "$ROOT" --plugin extension-toolkit --file license-info.json --schema "$LICENSE_DIR/license-info.schema.json" --input "$DRAFT" --sha "$SHA" --owner "$OWNER" --apply
```

この 1 行は、Bash でも PowerShell でも、同じ書き方で動く。変数の入れ方だけを、使うシェルに合わせる。

- `DRAFT` は、**今ある登録も含めた全体**の JSON を書いた、UTF-8 のファイルの絶対パス。作業フォルダの `workspace/` か、リポジトリの外の一時フォルダに置く。1 件だけを渡すと、ほかの登録が消える。氏名を含むので、保存した後に消す。
- `SHA` は、直前の `settings get` が返した値。まだファイルが無ければ `none`。
- 利用者に尋ねた答えは、`--gitignore add` か `--gitignore skip` を足して渡す。道具が記録するので、次からは尋ねなくてよい。
- `SCHEMA_MISMATCH` は、`DRAFT` の書式の誤りを示す。`problems` の場所を直して、やり直す。
- `SETTINGS_CONFLICT` は、読んだ後にファイルが変わったことを示す。`settings get` で読み直し、変わった分を合わせてから、やり直す。
- 保存した後に `settings get` で読み直し、名前が文字化けしていないことを見る。
- 前の書式のファイルに足すときは、先に `"formatVersion": 1,` の行を足してから、`settings get` をやり直す。

## 4. プレビューと適用

```sh
"$PY" -I -B "$LICENSE_DIR/apply_license.py" "$TARGET" --year 2026 --holder "Acme Corporation"
"$PY" -I -B "$LICENSE_DIR/apply_license.py" "$TARGET" --info "$INFO" --license-id company
"$PY" -I -B "$LICENSE_DIR/apply_license.py" "$TARGET" --year 2026 --holder "Acme Corporation" --apply "$DIGEST"
```

- 値は、`--year` と `--holder` か、`--info` と `--license-id` の、どちらか一方で渡す。
- 結果の JSON の `changes` が変わるファイル、`license` が入る値、`digest` が承認の対象になる。`changes` が空なら、適用するものは無い。
- 承認の後、同じ引数に `--apply "$DIGEST"` を付ける。`layout` が `source` なら、続けて版を上げ、`build` を行う。
- 新構成では、BOM と CRLF が取り除かれる。旧構成では、元の BOM と改行が保たれる。

## 5. 照合

```sh
"$PY" -I -B "$LICENSE_DIR/verify_license.py" "$TARGET"
"$PY" -I -B "$LICENSE_DIR/verify_license.py" "$ROOT/distributions/codex/example"
```

`--info` と `--license-id` を足すと、保存済みの情報とも見比べる。

| 終了コード | 意味 | すること |
|---|---|---|
| 0 | 合格 | — |
| 1 | 引数か、保存済みの情報の誤り | 表示に沿って指定を直す |
| 2 | `LICENSE` が無い | 4 節で置く |
| 3 | 本文が標準文と違う | 別のライセンスか、書き換えかを確かめ、承認を得てから 4 節で置き換える |
| 4 | 著作権の行が 1 行でないか、年か著作権者が正しくない | 正しい値を確かめて 4 節をやり直す |
| 5 | `plugin.json` の `license` が `MIT` でない | 4 節で直る |
| 6 | 標準文の雛形が無い | プラグインの導入が壊れている。入れ直すよう伝える |
| 7 | `plugin.json` が無いか、読めない | 対象の指定を確かめる。無ければ `plugin-toolkit` に渡す |
| 8 | 台帳とライセンスの本文がそろっていない | 6 節 |
| 9 | 保存済みの情報と違う | どちらが正しいかを利用者に確かめる。勝手に合わせない |

正本が合格して配布物が合格しなければ、作り直していない。`build` をやり直す。

## 6. 第三者の資料

1. **確かめる**　資料ごとに、名前、入手元の URL、版かコミット、取得日、ライセンス、著作権表示、`NOTICE` の有無、直した箇所を調べる。1 つでも分からなければ、含めずに止まる。
2. **条件を見る**　[ライセンスの方針](../../../references/policies/license-policy.md) の 2.4 節に照らす。表示だけでは足りない条件があれば、条文の箇所を示して利用者に判断してもらう。
3. **置く**　`core/THIRD_PARTY_NOTICES.md` に 1 行足し、本文を `core/licenses/<SPDX の識別子>.txt` に、原文のまま置く。同じライセンスの資料が複数あっても、本文は 1 つでよい。著作権者ごとに文面が違う MIT などは、資料ごとに分ける。
4. **生成する**　版を上げて `build` し、全ての配布物に入ったことを 5 節で確かめる。`targets.json` には書かない。

台帳の行の例:

```markdown
| 資料 | 場所 | 出典 | ライセンス | 変更 |
|---|---|---|---|---|
| 色の変換の関数 | `scripts/lib/color.mjs` | https://example.com/color（コミット 0123abc、2026-12-25 取得） | [MIT](licenses/MIT-color.txt) | 関数名を変更 |
```

資料を外すときは、台帳の行と、使わなくなった本文も消す。旧構成では `references/` の中に同じ内容を置き、`verify_license.py` の台帳の照合は行われないので、目で確かめる。

## 7. 適用が止まったとき

| 表示 | すること |
|---|---|
| `digest が、今の対象から作ったプレビューと違う`・`対象が変わった` | 今の内容との差を示し、プレビューと承認をやり直す |
| `生成した配布物は直さない`・`凍結している` | 示された正本を対象にする |
| `別の適用が動いているか…` | ほかに動いていないことを確かめ、示された空のフォルダを消してから、やり直す |
| `リンクか、別の綴りを通っている` | 実体の場所を対象にする。リンクを勝手に外さない |

途中で失敗したときは、書いた分が元に戻る。戻ったことを照合で確かめる。
