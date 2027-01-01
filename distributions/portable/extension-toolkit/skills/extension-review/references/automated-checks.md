# 自動検査の手順

形で決まることを、先に機械で確かめる。何をどの道具が見るかは [検証ルール](../../../references/checklists/validation-rules.md) にある。

## 1. 値を決める

次の記号は環境変数ではない。実行の前に、確かめた絶対パスや値に置き換える。

| 記号 | 値 |
|---|---|
| `PLUGIN_DIR` | extension-toolkit のルート（この文書から `../../..`） |
| `ROOT` | 対象リポジトリの Git のルート |
| `NAME` | プラグインの名前 |
| `BASE_SHA` | 比べる基準のコミット。分からなければ `--base` を省く。公開の枝との分かれ目が使われる |
| `WORK` | 作業フォルダの `workspace`（`.agent/.local/work/<作業 ID>/workspace`）。作業 ID を採れない場所では、利用者が指定した、Git の管理下にないフォルダ（尋ねられなければ、[共有の手順](../../../scripts/_shared/work/guide.md#一時フォルダを使うとき)の一時フォルダ）の `workspace` |

要る道具は、Node.js 24 以上、Git、Bash、Python 3.11 以上と PyYAML。足りない道具を使う検査は未検査と書き、ほかを続ける。

## 2. 生成器と全体の検査

新構成のプラグイン:

```sh
node "$PLUGIN_DIR/scripts/native/scaffold.mjs" validate --root "$ROOT" --name "$NAME" --base "$BASE_SHA" --json
```

旧構成のプラグイン（配置だけを見る）:

```sh
node "$PLUGIN_DIR/scripts/native/layout.mjs" "$ROOT/plugins/$NAME"
```

リポジトリ全体（新旧の両方と、3 つのカタログ、ルートの README）:

```sh
node "$PLUGIN_DIR/scripts/native/check.mjs" --root "$ROOT" --base "$BASE_SHA" --json
```

プラグインに属さない単体の役割定義と設定ファイルには、この節の検査を使わず、3 節の検査だけを使う。

`--json` の `verdicts` が区分ごとの判定、`items` が理由コード・重さ・場所。読むときの注意は次のとおり。

- `validate` の `outputs` が空なら、正本の JSON を読めずに、組み立ての前で止まっている。ほかの区分は `not-checked` になる。同じとき `check.mjs` には「正本が無い」という指摘も並ぶが、原因は 1 つである。
- 終了コード 2 と `not-checked` は未検査。多くは、基準のコミットを取れないためで、`--base` を渡してやり直す。
- 「証跡」の `pending`（未実測あり）は、足りない実測があることを表す。掲載していない間は、これがあっても終了コードは 0 になる。足りないものは `EVIDENCE_PENDING` に、急ぎの差し替えか例外で後に回したものは、期限と一緒に `EVIDENCE_DEFERRED` に出る。
- `EVIDENCE_REQUIRED` と `LIMITED_UNDECLARED` は、正本の誤りではなく、掲載に要る実測か承認待ちが足りない印である。内容の指摘と分けて報告する。
- `validate` はカタログを見ない。カタログとルートの README は `check.mjs` で確かめる。
- 公開範囲は、増えたもの（`SCOPE_` で始まるもの）だけが出る。減ったものと、知らせるだけのフックが守りに変わったことは出ないので、[前後の比較](checklists/migration.md) と [フックの項目](checklists/hook.md) で見る。
- `SECRET_VALUE` と `PERSONAL_DATA` は、説明のための例でも、書き直すまで不合格のままになる。`PERSONAL_LIKELY` は報告なので、人が確かめる。
- 秘密は、3 つの道具が違う範囲を見る（[秘密の検査](../../marketplace-publish/references/secret-scan.md) の 3 節）。1 つの合格で済ませない。
- `--json` を付けない表示では、報告（`info`）が省かれる。見るには `--verbose` を付ける。

## 3. 文章・スクリプト・秘密の検査

### 3.1 環境

Python の環境が無ければ作る。`PY` は、Windows では `$WORK/.venv/Scripts/python.exe`、ほかでは `$WORK/.venv/bin/python` の絶対パス。

```sh
bash "$PLUGIN_DIR/scripts/setup/setup_venv.sh" -WorkDir "$WORK" -MinPythonVersion 3.11
```

作業 ID を採れない場所では、準備にも片付けにも `--outside-git` を付ける。既にある環境は残る。ほかのプラグインの環境があって止まるときは、`$WORK/extension-toolkit/workspace` を `-WorkDir` に渡し、`PY` もその中のものにする。依存が足りなければ、入れるものを示して承認を得てから `--install-existing` を付ける。詳しくは [environment-setup-toolkit](../../environment-setup-toolkit/SKILL.md)。レビューが終わっても、環境を自動では消さない。この回だけの一時フォルダに作ったものは、終わりに消す。

### 3.2 動かす

Bash から動かす。結果のファイルは、前の結果と違う名前にする。

```sh
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
"$PY" -I -B "$PLUGIN_DIR/skills/extension-review/scripts/checks/run_checks.py" --target "$TARGET" --scope-root "$ROOT" --base "$BASE_SHA" --output "$WORK/checks.json"
```

| `TARGET` | 見る範囲 |
|---|---|
| `sources/<名前>/core`（`sources/<名前>` でもよい） | 正本と、同じプラグインのアダプター |
| `distributions/<対象>/<名前>` | その配布物の中身 |
| `plugins/<名前>` | 旧構成のプラグイン。旧構成の規則を当てる |
| リポジトリのルート | 全部。正本がある配布物は正本の側で見て、秘密だけは配布物の中も見る |
| 1 つのディレクトリかファイル | その範囲 |

- 新構成か旧構成かは、置き場の名前で見分ける。ホストに導入された写しを渡すと取り違えるので、リポジトリの中のものを渡す。
- `--scope-root` の外は見ない。省くと対象だけになり、アダプターが外れる。
- `--base` は、旧構成の「コミットごとの版」の照合に使う。

### 3.3 結果を読む

| 項目 | 読み方 |
|---|---|
| 終了コード | 0 は「動いた」だけで、合格ではない。1 は検査の途中の失敗、2 は引数の誤り（結果のファイルは作られない） |
| `packages` | 見つけたプラグインと構成。渡したものと合っているかを見る |
| `not_checked` | ここで見ていないこと。`validate` を動かす、範囲を広げるなどして確かめ、残ったものを未検査にする |
| `checks` | 検査ごとの状態。`skipped` と `error` を合格に数えない |
| `counts` | 見つけた数。あるはずのものが 0 件なら、対象か範囲の指定を疑う |
| `issues` | 指摘。`detail` に秘密の値は載らず、行の写しは文字を伏せてある |
| `version_check` | 旧構成の版の照合。`reason` があれば、照合していない |

## 4. 指摘を見分ける

1 件ずつ、実際のファイルと突き合わせる。

| 分類 | 例 | 扱い |
|---|---|---|
| 違反 | 決まりに反している | 重大度を付けて報告する |
| 誤検出 | 説明のための例、正規表現、公開の URL | 根拠を書いて外す |
| 対象外 | わざと壊した試験の入力、今回の変更と関係の無い過去の内容 | 理由を書いて分ける |

- 同じ違反が 2 つの道具に出たら、1 件にまとめる（行数、frontmatter、ライセンスなど）。
- 秘密の候補は、値を写さず、場所と種類だけを書く。本物なら、利用者に無効化と作り直しを勧める。
- 検査が誤っていると思ったら、対象のほうを曲げずに、そのことを報告に書く。

形の検査では、導入・発見・発火・通知の到達・権限・再開は分からない。台帳の試験の結果か、隔離した環境での実測（[発火と到達の確かめ方](../../hook-toolkit/references/verification.md)）で確かめる。
