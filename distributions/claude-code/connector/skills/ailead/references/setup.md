# 環境構築

## venv 構築

Bash 4 以上、Node.js 24 以上と Python 3.11 以上を用意する。作業先がリポジトリの中なら、Git 2.26 以上も使う。

[実行条件と作業先](../../../references/service-context.md)に従い、対象プロジェクト、明示したタスク ID と `progress.md`、スキルとプラグインの配置を先に確認する。以下の変数はこの確認で解決した絶対パスを使う。作業 ID を採れないときは、[その節](#作業-id-を採れないとき)の違いを当てる。

単独なら `FETCH_WORK` に `$SESSION_DIR/workspace` を指定する。別プラグインと分担する場合は `$SESSION_DIR/workspace/connector/workspace` を指定し、主担当だけが同じ進捗に `--decision` で相対パスを残す。再開でも同じ作業先を使う。

```bash
bash "${PACKAGE_DIR}/scripts/_shared/venv/setup_venv.sh" -WorkDir "${FETCH_WORK:?}" -MinPythonVersion 3.11
```

- venv は `$FETCH_WORK/.venv/` に作成される。成功時に表示された Python を使う
- 新規作成時は[共通の依存定義](../../../scripts/setup/requirements.txt)を使う。既存環境は所有者と依存を照合し、再導入するときだけ `--install-existing` を指定する。他の作業やプラグインが作成した環境は使用・変更しない
- `ignored: false` と表示されたら、[作業 ID と進捗の手順](../../../scripts/_shared/work/guide.md) の 3 節に従って確かめ、止めずに続ける。保存する `response.json` と `metadata.json` に、会議の内容と、共有キーを含む URL が入ることも添えて伝える。委譲時は、確かめるのは呼び出し元だけ

## 作業 ID を採れないとき

[実行条件](../../../references/service-context.md#作業-id-を採れないとき)のとおり、採番せずに続ける。次のほかは、上の手順と変わらない。

1. 作業先は、[実行条件の「作業先のフォルダ」](../../../references/service-context.md#作業先のフォルダ)で決める。リポジトリの中で、指定が無ければ、尋ねずに[リポジトリの中のフォルダ](../../../scripts/_shared/work/guide.md#リポジトリの中のフォルダを使うとき)を作る。別プラグインから頼まれたときは、呼び出し元が渡した出力先（`<渡されたフォルダ>/workspace`）をそのまま使い、別の場所を選ばない。渡されていなければ、質問せずに作り、場所を返す。
2. 引き継ぎと再開ができないことを、始める前に伝える。頼まれたときは、伝えるのは呼び出し元だけ。
3. `FETCH_WORK` の決め方は変わらない（単独なら `$SESSION_DIR/workspace`、分担なら `$SESSION_DIR/workspace/connector/workspace`）。作業先がリポジトリの外のときだけ、環境の準備と整理のコマンドの末尾に `--outside-git` を付ける。頼まれたときに、渡されたフォルダで準備が止まったら、尋ねずに失敗を返す。作ったフォルダの環境は、承認を尋ねずに、終わりに消す。
4. 取得と保存の条件は変わらない。出力の 4 ファイルのどれかが既にあれば、通信せずに止まり、別のフォルダを尋ねる。尋ねられなければ、指定が無いときと同じに作り、理由を添える。頼まれたときは、尋ねずに失敗を返す。
5. [保存した版の記録](procedures.md#保存した版の記録)の 4 行は、主担当が会話の中で保ち、4 ファイルを続けて使う前に、計算し直して照合する。
6. リポジトリの中では、`ignored: false` と表示されても、確かめずに続ける。4 ファイルが未追跡のファイルとして見え、コミットに入り得ることを、終わりに伝える。頼まれたときは、`summary` に添える。

Node.js 24 以上を使えないときは、環境を準備できないので、取得は行えない。通信せずに、そのことを伝える。環境を手で作って代えない。

## 依存パッケージ

| パッケージ | バージョン | 用途 |
|-----------|----------|------|
| `requests` | [依存の一覧](../../../scripts/setup/requirements.txt)で固定した版 | HTTP リクエスト（HTML取得・GraphQL API呼び出し） |

## venv 削除

以下は削除対象を表示するだけである。今回作成した venv であることと、後続工程で使わないことを確認する。削除の承認後に `--apply` を加えて再実行し、`消した` の表示を確認する。

```bash
bash "${PACKAGE_DIR}/scripts/_shared/venv/teardown_venv.sh" -WorkDir "${FETCH_WORK:?}"
```
