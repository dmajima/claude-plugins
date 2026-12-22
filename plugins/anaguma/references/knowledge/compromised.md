# 既知の侵害版の一覧（compromised）

## このファイルについて

- 正本は同じフォルダの `compromised.json`。本ファイルは同じ内容を人が読むために並べたもので、値が食い違うときは JSON に従う
- 実行時に外部から本資産を更新しない。更新はメンテナが一次情報で照合し、レビューを経たリリースで配る
- IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## 0.1.0 の一覧は 0 件

- 配布物には、持ち主（ユーザー）の判定で「使う」となった項目だけを入れる（`adoption`）。判定の済んでいない項目と「使わない」の項目は入れない。照合に使わず報告書の注記だけにする扱い（注記だけ）は採らない
- 2026-12-12 の出典の利用条件の確認で、一覧の出典（SRC-COMPROMISED）は保留になった（各項目の根拠・由来・許諾を照合するまで、実際のデータを配布物に入れない）。0.1.0 の時点で判定の済んだ項目は無く、一覧は 0 件
- `empty_list`: 一覧が 0 件でも、依存の勧告の照会（audit-deps の OSV。悪性のパッケージの記録〔MAL-〕を含む）は別に行う。0 件は「侵害版が無い」ことを意味しない
- 試験は合成のデータで行う（本物の侵害版の項目を試験の前提にしない）

## 扱い

- `use_when_expired`: 期限切れ（next_review_due の超過）でも照合に使う。期限切れは点検（/anaguma:check-refs）の報告に出し、利用者の報告書には出さない
- `change_rule`: 一覧の変更（項目・版の追加と削除）は、2 つ以上の一次情報の一致と人の確認に加え、持ち主の判定（使う）を要件にする。点検で見つかった変化は「人の確認待ち」に留め、自動で採らない
- `facts_only`: 事実・識別子・一次の URL・確認日だけを書く。被害の数値・攻撃者の帰属・IOC（ハッシュ・悪性のドメインや依存の名称の一覧）は載せない。推定は推定のまま書く
- `runtime_update`: 実行時に外部から本資産を書き換えない。照合の補助で、依存の照会（audit-deps の OSV 等）の代わりではない

## 照合の規則

- `adopted_only`: entries の各項目は adoption（verdict が use、decided が判定の日）を持つ。verdict が use でない項目と、matching.enabled が false の項目は置かない（knowledge_lint が確かめる。読み手の intel_parse は matching.enabled が true でない項目を照合に使わない）
- `exact`: 名前（package）と版の完全一致で照合する。版の範囲（compromised_range）がある項目は、その範囲の版・タグの参照を一致とみなす
- `mutable_tag`: ref_type が mutable_tag の項目の一致は「侵害の対象だった可変のタグを参照している」ことを示す。影響期間に動いたかの確認と、完全な SHA での固定を勧める
- `osv_result`: 依存の照会の結果に identifiers の ID（別名を含む）が出たら、その版を侵害版として扱う
- `lockfile`: 0.1.0 の lockfile は 3 形式（requirements.txt・package-lock.json・pnpm-lock.yaml）。npm・PyPI の項目はこれらと照合し、GitHub Actions・Docker・VS Code 拡張・OS パッケージの項目は設定ファイル・定義ファイルの参照と照合する。3 形式の外は「未確認」

## 項目を入れるとき（メンテナ）

1. 持ち主の判定で「使う」となった項目だけを選ぶ（判定の記録の場所と日付を `adoption.decided` に書く）
2. 各項目の根拠の URL・提供元・適用の条件・使う欄を、出典の条件（SRC-OSV・SRC-GHSA など。`sources.json` の `use_conditions`）と照合する
3. 項目に `adoption`（`verdict` は `use`）と鮮度の 6 欄を付け、照合に使う項目は `matching.enabled` を true にする
4. 点検で勧告の記録を比べる項目（`check_urls` がある項目）があれば、`sources.json` の SRC-OSV・SRC-GHSA の `auto_check` を true に戻し、SRC-COMPROMISED の `use` と `auto_check` を見直す
5. 本ファイルに一覧の表と、項目ごとの詳細のファイル（`compromised-details.md`）を作り直す

## 一覧

0 件（2026-12-12）。
