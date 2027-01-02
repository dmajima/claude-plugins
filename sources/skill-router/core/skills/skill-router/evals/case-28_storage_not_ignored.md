# case-28 storage not ignored

保存先が Git の除外の設定に入っていないときに、操作を止めずに続け、`.gitignore` に足す 1 行を利用者に確かめることを確認する変形ケース。追跡済みのファイルやリンクがあるときは止まることも、併せて見る。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "このリポジトリで skill-router を止めて" |
| 既存状態 | `${CLAUDE_PLUGIN_DATA}` 未設定（`<base>` はリポジトリ配下に解決）/ `.gitignore` に `/.claude/.local/` の行が無い / 保存先に追跡済みのファイルは無い |
| モード | 対話。非対話でも、確認を省くだけで同じく続ける |

## トリガープロンプト

```text
このリポジトリで skill-router を止めて
```

## 期待動作

| Phase | 動作 |
|-------|------|
| 1 | `node "$TOOL" "$HOST" router-toggle off` を実行する |
| 2 | 終了コード 0 で `<base>/disabled` が作られ、結果の 2 行目に `ignored: false` と、足す行 `/.claude/.local/` が出る |
| 3 | 停止できたことを伝え、その 1 行を `.gitignore` に足すかを利用者に確かめる。承諾があったときだけ足す |
| 4 | 断られたときと、非対話のときは、足さずに続ける。停止は取り消さない |

## 期待出力

| ケース | 結果 |
|-------|------|
| 未除外 | 操作は完了する。`router-status` では `ignored: false` と `ignore_line` で同じことが分かる |
| 除外済み（`ignored: true`）、Git の外（`ignored: null`） | 確認しない |
| 保存先に追跡済みのファイルがある | 終了コード 1 と `skill-router: toggle failed. Check permissions, links and tracked storage.`。印を作らない。追跡をやめるかどうかは利用者が決める |
| 同じ状態での `router-status` | 終了コード 0 で `usable: false` と `reason: "TRACKED"`。統計は出ず、中のファイルを読まない。フックも、読まず、書かず、推薦を休む（理由コードは `PLACE_REFUSED`） |
| Git を起こせず、追跡されているか分からない | 同じく使わない。`reason: "GIT_UNAVAILABLE"` |
| リポジトリの中の保存先の経路にリンクがある | その階層を使わず、設定フォルダの下の `<base>` に印を作る |
| フック（索引作りと推薦） | 未除外でも、索引の作成・推薦・履歴の記録を続ける。何も尋ねない |
| 副作用 | スクリプトもフックも、リポジトリにある既存の `.gitignore` を変えない |

## 分岐の根拠

`scripts/lib/places.mjs` の `checkStorage()` と、`scripts/routing/config_io.py` の `require_private_storage()`・`storage_ignored()`。保存先には入力の本文も認証情報も置かないため、除外の設定に入っていないことは、止める理由にせず状態として返す。追跡済みのファイルは、書き込みがそのまま差分になり、リポジトリから配られた内容を信用することにもなるため、止まる。

## 関連ケース

- `case-03_disable` / `case-08_toggle_on` — 停止と再開
- `case-02_status` — 状態の確認
- `case-27_index_name_tamper` — リポジトリ配下の索引を信用しないこと

## 備考

- 足す行は、保存先の場所で変わる（`.local/` を含む場所なら、そこまで。含まない場所なら、保存先のフォルダ）
- 履歴を残すときに、保存先に `.gitignore` が無ければ、中身が `*` のものを自分で置く。推薦の記録が 1 度でも残った後は、除外済みとして扱われる
