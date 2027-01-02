# 既知の侵害版の一覧（compromised）

関連のファイル: [compromised-details.md](compromised-details.md)

## このファイルについて

- 正本は同じフォルダの `compromised.json`。本ファイルは同じ内容を人が読むために並べたもので、値が食い違うときは JSON に従う
- 実行時に外部から本資産を更新しない。更新はメンテナが一次情報で照合し、レビューを経たリリースで配る
- IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## 0.1.0 の一覧は 5 件

- `adoption`: 配布物には、持ち主（ユーザー）の判定で「使う」となった項目だけを入れる。判定の済んでいない項目と「使わない」の項目は入れない。照合に使わず報告書の注記だけにする扱い（注記だけ）は採らない。0.1.0 は、持ち主の判定（2026-12-22）で「使う」となった npm と PyPI の 5 件
- 一覧の出典（SRC-COMPROMISED）の許容する用途は条件付き適合で、項目ごとに 2 つ以上の一次情報の一致と持ち主の確認（`adoption` の判定 use と判定の日）がある項目だけを入れる（`sources.json`）
- `not_listed`: 一覧と名前・版が一致しないことは、侵害版が無いことを意味しない（一覧は判定の済んだ項目だけを持つ）。依存の勧告の照会（audit-deps の OSV。悪性のパッケージの記録〔MAL-〕を含む）は一覧と別に行う
- 照合の仕組みの試験は合成のデータで行う。配布物の一覧の中身（npm と PyPI の 5 件・判定 use・照合 on）と照合の当たり方は `test_intel_compromised_list` が確かめるので、一覧を変えたらその試験の表も同じコミットで直す（一覧の版を材料に使う `ac22_judge_static.json` の CMP- の行と `test_report_recheck` も）

## 扱い

- `use_when_expired`: 期限切れ（next_review_due の超過）でも照合に使う。期限切れは点検（/anaguma:check-refs）の報告に出し、利用者の報告書には出さない
- `change_rule`: 一覧の変更（項目・版の追加と削除）は、2 つ以上の一次情報の一致と人の確認に加え、持ち主の判定（使う）を要件にする。点検で見つかった変化は「人の確認待ち」に留め、自動で採らない
- `facts_only`: 事実・識別子・一次の URL・確認日だけを書く。被害の数値・攻撃者の帰属・IOC（ハッシュ・悪性のドメインや依存の名称の一覧）は載せない。推定は推定のまま書く
- `runtime_update`: 実行時に外部から本資産を書き換えない。照合の補助で、依存の照会（audit-deps の OSV 等）の代わりではない

## 照合の規則

- `adopted_only`: entries の各項目は adoption（verdict が use、decided が判定の日）を持つ。verdict が use でない項目と、matching.enabled が false の項目は置かない（knowledge_lint が確かめる。読み手の intel_parse は matching.enabled が true でない項目を照合に使わない）
- `exact`: 名前（package）と版（compromised_versions）の完全一致で照合する（PyPI の名前は PEP 503 の正規化でそろえて比べる）。0.1.0 の照合は版の範囲（compromised_range）を使わない
- `mutable_tag`: 0.1.0 の照合は可変のタグ（ref_type が mutable_tag。GitHub Actions のタグなど）の参照を見ない。一覧の項目の ref_type は version だけ
- `osv_result`: 依存の照会の結果に identifiers の ID（別名を含む）が出たら、その版を侵害版として扱う
- `lockfile`: 0.1.0 の照合が当たるのは npm と PyPI の項目（ecosystem が npm か pypi）だけで、相手は lockfile の 3 形式（requirements.txt・package-lock.json・pnpm-lock.yaml）の依存。ほかのエコシステム（GitHub Actions・Docker・VS Code 拡張・OS パッケージなど）の項目は照合に使われないので、一覧に入れない。3 形式の外の依存の記録は「未確認」

## 項目を入れるとき（メンテナ）

1. 持ち主の判定で「使う」となった項目のうち、0.1.0 の照合が当たる npm と PyPI の項目だけを選ぶ（判定の日を `adoption.decided` に書く）
2. 各項目の根拠の URL・提供元・適用の条件・使う欄を、出典の条件（SRC-OSV・SRC-GHSA など。`sources.json` の `use_conditions`）と照合する
3. 項目に `adoption`（`verdict` は `use`）と鮮度の 6 欄を付け、`matching.enabled` を true にする
4. 点検で勧告の記録を比べる URL（`check_urls`）は、OSV の記録（`https://api.osv.dev/v1/vulns/<ID>`）か GitHub の勧告の記録（`https://api.github.com/advisories/<GHSA の ID>`、またはリポジトリの勧告の `https://api.github.com/repos/<所有者>/<リポジトリ>/security-advisories/<GHSA の ID>`）の形にする（ほかの形は点検の許可リストに入らない）。点検はデータ源（SRC-OSV・SRC-GHSA。`auto_check` は true）の条件で取得する
5. 本ファイルの一覧の表と、項目ごとの詳細（`compromised-details.md`）を JSON に合わせて直す

## 一覧（詳細は compromised-details.md）

| ID | 名前 | エコシステム | パッケージ | 侵害版 | 識別子 | 状態 |
|---|---|---|---|---|---|---|
| CMP-05 | ultralytics（PyPI） | pypi | ultralytics | 8.3.41・8.3.42・8.3.45・8.3.46 | PYSEC-2024-154 | 照合済み |
| CMP-07 | debug（npm）の悪性版 | npm | debug | 4.4.2 | CVE-2025-59144・GHSA-4x49-vf9v-38px・MAL-2025-46974 | 照合済み |
| CMP-09 | axios（npm）の悪性版 | npm | axios | 1.14.1・0.30.4 | GHSA-fw8c-xr5c-95f9・MAL-2026-2307 | 照合済み |
| CMP-19 | litellm（PyPI）の悪性版 | pypi | litellm | 1.82.7・1.82.8 | MAL-2026-2144・PYSEC-2026-2 | 照合済み |
| CMP-20 | telnyx（PyPI）の悪性版 | pypi | telnyx | 4.87.1・4.87.2 | GHSA-955r-262c-33jc・PYSEC-2026-3 | 照合済み |

判定: どれも使う（2026-12-22）・照合 on。鮮度: すべて月次（35 日）、確認日 2026-12-22、次回確認の目安 2027-01-26。期限切れでも照合に使う。
