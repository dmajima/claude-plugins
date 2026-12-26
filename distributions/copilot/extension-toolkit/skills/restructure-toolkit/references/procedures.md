# 移行の手順

命令の `TOOL` は [scaffold.mjs](../../../scripts/native/scaffold.mjs) の絶対パス、`ROOT` は対象リポジトリのルート、`NAME` はプラグインの名前。書く操作は、`--apply` を付けるまでプレビューになる。

## 1. 基準を採る

次を、対象のコミットと一緒に残す。隔離した設定と合成のデータで採り、秘密値と個人情報を含めない。置き場は、リポジトリの決まりに従う（無ければ `tests/baseline/<名前>/`）。

| 採るもの | 使い道 |
|---|---|
| ホストごとの発見一覧（Skill・コマンド・役割定義） | 公開する範囲の差を見る |
| フックの登録（イベント・matcher・時間切れ）と、入力ごとの出力・終了コード・所要時間 | 動作と通知を比べる |
| 通知が、モデルと利用者の画面に届いたか | 経路を改める必要があるかを決める |
| ファイルの一覧と要約値、設定と状態の置き場 | 抜けと、旧配置の扱いを確かめる |

## 2. 取り込む

```sh
node "$TOOL" import --root "$ROOT" --name "$NAME"            # プレビュー
node "$TOOL" import --root "$ROOT" --name "$NAME" --verbose  # 確かめる箇所と衝突の全件（--json でも同じ）
node "$TOOL" import --root "$ROOT" --name "$NAME" --apply
```

取り込み元は、指定が無ければ `origin/main`（無ければ `main`）の先頭。変えるときは `--from <コミット>`。適用すると、正本・アダプター・取り込みの記録（`docs/imports/`）・台帳（`docs/releases/`）が、同じ変更で書かれる。

| 結果 | 意味 | 次にすること |
|---|---|---|
| 終了コード 0 | 書ける（書いた） | 確かめる箇所を、手直しの一覧にする |
| 「この枝にコミットされているものと違う」 | 取り込み元だけが進んでいる | 取り込み元の枝を、作業の枝へ取り込んでから（`git merge`）、やり直す |
| `IMPORT_CONFLICT` | 旧構成と新構成の両方で変わり、自動では合わせられない | 示された差を利用者に見せ、残す内容を決める。今の内容を残すファイルを `--ours <パス>` で指定してやり直す。旧構成の内容にするなら、先に正本を直して合わせる |
| 「--ours で指定したファイルは、衝突していない」 | 綴りが違うか、衝突が無い | 示された衝突の一覧の綴りに合わせる |
| 「変換の結果と違う内容が、既に置いてある」 | 先に書いた正本がある | 残すなら `--keep-existing` |

取り込み直しも、同じ命令で行う。何が残り、何が入れ替わるかは [import-rules.md](import-rules.md)。

## 3. 手直しする

| 確かめる箇所 | 担当 |
|---|---|
| フックの登録と入口。`features.json`・`hooks.json`・`run.mjs` を書く | `hook-toolkit` |
| 本文に残った、ホストの変数・置換の形・道具の名前 | `skill-toolkit` |
| 旧構成の置き場が残った綴り、自分の位置からの数え方が変わるスクリプト、Python の環境 | [scripts-policy.md](../../../references/policies/scripts-policy.md) |
| README の差し込み位置、ホスト別の説明、評価へのリンク、`homepage` | `readme-toolkit` |
| 役割定義の付与情報、コマンド | `agent-toolkit`・`command-toolkit` |
| 必須・任意・未対応の分類、共有スクリプト、版 | `plugin-toolkit` |

未除外で止まる箇所は、認証情報を置くものを除き、利用者に確かめて続ける形に直す（[authoring.md](../../../references/authoring.md) の 2 節）。

## 4. 生成して比べる

```sh
node "$TOOL" build --root "$ROOT" --name "$NAME" --apply
node "$TOOL" record --root "$ROOT" --name "$NAME" --type pending --from-validate --reason "<増える理由>" --apply
node "$TOOL" validate --root "$ROOT" --name "$NAME" --verbose
```

基準と比べ、次を表にして利用者に示す。

| 比べるもの | 差があるとき |
|---|---|
| 公開する Skill・コマンド・役割定義 | 減ったものは、理由と代わりの入口を書く |
| フックのイベントと matcher、許可する道具 | 増えたものは、承認待ちに書く |
| 通知の宛先と到達 | 届かなくなったものは直す。届くようになったものは、経路の変更として書く |
| 動作の版、ランタイム | 動作要件と README に書く |

## 5. 切り替える

```sh
node "$TOOL" switch --root "$ROOT" --name "$NAME"            # プレビュー
node "$TOOL" switch --root "$ROOT" --name "$NAME" --apply
```

次を満たさないと止まる。

- 取り込み済みで、旧構成が、取り込んだときのままである
- `plugins/<名前>/` の下に、コミットしていないファイルが無い（追跡していないもの、除外の設定に入ったものを含む）。撤去で消えると戻せないので、挙がったものをコミットするか、別の場所へ移してもらう
- `validate` の終了コードが 0 である。未検査（2）でも進まない
- 必須機能の実測合格が、今の配布物（同じ tree SHA）について台帳にある（[数え方](../../marketplace-publish/references/release-conditions.md) の 2.1 節）

候補のカタログで試すときだけ `--candidate` を付ける。台帳に、足りない実測が残る。候補の試験は、隔離した設定で行う。

切り替えた後、カタログの参照先を読むほかの道具（推薦など）が、新しい参照先に対応しているかを確かめる。

## 6. 記録する

```sh
node "$TOOL" record --root "$ROOT" --name "$NAME" --type test --input result.json --apply
node "$TOOL" withdraw --root "$ROOT" --name "$NAME" --reason "<理由>" --apply
node "$TOOL" withdraw --root "$ROOT" --name "$NAME" --mode replace --from <正常だったコミット> --version <新しい版> --due <実測の期限> --reason "<理由>" --apply
```

試験の結果は、機能・配布先・ホストの面・版・OS・導入経路ごとに 1 件とし、`pass`・`limited`・`unsupported`・`not-run`・`fail`・`not-applicable` のどれかで書く。`pass` のほかは、理由が要る。項目は [台帳の記録](../../marketplace-publish/references/ledger-records.md)。
`withdraw` は、カタログから外す（既定）か、正常だった正本に新しい版を付けて差し替える。前の版の番号には戻さない。差し替えられるのは、切替済みのプラグインだけ。条件と期限は [止める・回復する手順](../../marketplace-publish/references/stop-and-recover.md)。

## 7. 途中で止まったとき

強制終了の後は、ほかの操作の前に `recover` を使う。残った変更を示すので、確かめてから `--apply` で戻す。

```sh
node "$TOOL" recover --root "$ROOT"
```

後からほかの人が変えたファイルは残し、ほかを戻したうえで、終了コード 1 で終わる。片付け方は [生成と検査の手順](../../../references/native.md) の 8.1 節。
