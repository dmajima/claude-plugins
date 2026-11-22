# 既知の侵害版の一覧（compromised）

関連のファイル: [compromised-details.md](compromised-details.md)

## このファイルについて

- 正本は同じフォルダの `compromised.json`。本ファイルは同じ内容を人が読むために並べたもので、値が食い違うときは JSON に従う
- 実行時に外部から本資産を更新しない。更新はメンテナが一次情報で照合し、レビューを経たリリースで配る
- IPA・OWASP・派生元（Claude-BugHunter、Agentic-Bug-Hunter）の作者・Anthropic による公認・推奨を受けたものではなく、各者の見解を示すものでもありません。法的助言でもありません。

## 扱い

- `use_when_expired`: 期限切れ（next_review_due の超過）でも照合に使う。期限切れは報告書の「参照資料の鮮度」欄に出す
- `change_rule`: 一覧の変更（項目・版の追加と削除）は、2 つ以上の一次情報の一致と人の確認を要件にする。点検で見つかった変化は「人の確認待ち」に留め、自動で採らない
- `facts_only`: 事実・識別子・一次の URL・確認日だけを書く。被害の数値・攻撃者の帰属・IOC（ハッシュ・悪性のドメインや依存の名称の一覧）は載せない。推定は推定のまま書く
- `runtime_update`: 実行時に外部から本資産を書き換えない。照合の補助で、依存の照会（audit-deps の OSV 等）の代わりではない

## 照合の規則

- `enabled`: matching.enabled が true の項目だけを機械的な照合に使う。false の項目は版や名称が未確認のため、報告書の注記と手動確認の参考に留める
- `exact`: 名前（package）と版の完全一致で照合する。版の範囲（compromised_range）がある項目は、その範囲の版・タグの参照を一致とみなす
- `mutable_tag`: ref_type が mutable_tag の項目の一致は「侵害の対象だった可変のタグを参照している」ことを示す。影響期間に動いたかの確認と、完全な SHA での固定を勧める
- `osv_result`: 依存の照会の結果に identifiers の ID（別名を含む）が出たら、その版を侵害版として扱う
- `lockfile`: 0.1.0 の lockfile は 3 形式（requirements.txt・package-lock.json・pnpm-lock.yaml。LD-37）。npm・PyPI の項目はこれらと照合し、GitHub Actions・Docker・VS Code 拡張・OS パッケージの項目は設定ファイル・定義ファイルの参照と照合する。3 形式の外は「未確認」

## 一覧（詳細は compromised-details.md）

| ID | 名前 | エコシステム | パッケージ | 侵害版 | 識別子 | 状態 | 機械的な照合 |
|---|---|---|---|---|---|---|---|
| CMP-01 | XZ Utils（liblzma を含む） | os-package | xz | 5.6.0・5.6.1 | CVE-2024-3094・GHSA-rxwq-x6h5-x525 | 照合済み | 使う |
| CMP-02 | tj-actions/changed-files（GitHub Actions） | github-actions | tj-actions/changed-files | 未確認 | CVE-2025-30066・GHSA-mrrh-fwg8-r2c3 | 一部未確認（タグの一覧） | 使わない |
| CMP-03 | reviewdog/action-setup（GitHub Actions） | github-actions | reviewdog/action-setup | v1 | CVE-2025-30154 | 照合済み | 使う |
| CMP-04 | nx（npm）の悪性版 | npm | nx | 未確認 | CVE-2025-10894・GHSA-cxm3-wv7p-598c | 一部未確認（版） | 使わない |
| CMP-05 | ultralytics（PyPI） | pypi | ultralytics | 8.3.41・8.3.42・8.3.45・8.3.46 | PYSEC-2024-154 | 照合済み | 使う |
| CMP-06 | eslint-config-prettier（npm）の悪性版 | npm | eslint-config-prettier | 未確認 | CVE-2025-54313・GHSA-f29h-pxvx-f335 | 一部未確認（版） | 使わない |
| CMP-07 | debug（npm）の悪性版 | npm | debug | 4.4.2 | CVE-2025-59144・GHSA-4x49-vf9v-38px | 照合済み（版は一部） | 使う |
| CMP-08 | chalk（npm）の悪性版 | npm | chalk | 未確認 | GHSA-2v46-p5h4-248w・MAL-2025-46969 | 一部未確認（版） | 使わない |
| CMP-09 | axios（npm）の悪性版 | npm | axios | 1.14.1・0.30.4 | GHSA-fw8c-xr5c-95f9・MAL-2026-2307 | 照合済み | 使う |
| CMP-10 | 自己増殖型ワーム（Shai-Hulud）の悪性版の一例 | npm | 未確認 | 未確認 | GHSA-qjqf-7j6f-82c4・MAL-2025-47141 | 一部未確認（パッケージ名と版） | 使わない |
| CMP-11 | TanStack のパッケージ（npm）の悪性版 | npm | 未確認 | 未確認 | CVE-2026-45321・GHSA-g7cv-rxg3-hmpx | 一部未確認（パッケージ名と版） | 使わない |
| CMP-12 | Nx Console（VS Code 拡張）の悪性版 | vscode-extension | Nx Console | 18.95.0 | CVE-2026-48027・GHSA-c9j4-9m59-847w | 照合済み | 使う |
| CMP-13 | 自己増殖型ワーム（ChainDrop）の悪性版 | npm | 未確認 | 未確認 | — | 未照合（識別子・版） | 使わない |
| CMP-14 | Trivy（GitHub Releases の配布物） | github-release | aquasecurity/trivy | v0.69.4 | CVE-2026-33634・GHSA-69fq-xp46-6x23・GO-2026-4919 | 照合済み | 使う |
| CMP-15 | Trivy（Docker Hub のイメージ） | docker-hub | 未確認 | v0.69.5・v0.69.6 | CVE-2026-33634・GHSA-69fq-xp46-6x23・GO-2026-4919 | 一部未確認（イメージ名） | 使う |
| CMP-16 | aquasecurity/trivy-action（GitHub Actions） | github-actions | aquasecurity/trivy-action | v0.35.0 より前の版タグ（77 個中 76 個のタグが付け替えられた） | CVE-2026-33634・GHSA-69fq-xp46-6x23・GO-2026-4919 | 照合済み | 使う |
| CMP-17 | aquasecurity/setup-trivy（GitHub Actions） | github-actions | aquasecurity/setup-trivy | v0.2.6 より前の版タグ（全 7 タグが付け替えられた） | CVE-2026-33634・GHSA-69fq-xp46-6x23・GO-2026-4919 | 照合済み | 使う |
| CMP-18 | KICS の配布物（Docker イメージ・VS Code 拡張・GitHub Action） | multiple | KICS | 未確認 | — | 一部未確認（版） | 使わない |
| CMP-19 | litellm（PyPI）の悪性版 | pypi | litellm | 1.82.7・1.82.8 | MAL-2026-2144・PYSEC-2026-2 | 照合済み | 使う |
| CMP-20 | telnyx（PyPI）の悪性版 | pypi | telnyx | 4.87.1・4.87.2 | PYSEC-2026-3 | 照合済み | 使う |
| CMP-21 | Amazon Q Developer の VS Code 拡張 | vscode-extension | Amazon Q Developer | 1.84.0 | CVE-2025-8217 | 照合済み | 使う |
| CMP-22 | postmark-mcp（MCP サーバ）の悪性版 | 未確認 | postmark-mcp | 1.0.16 | MAL-2025-47604 | 照合済み（エコシステムは未確認） | 使う |

鮮度: すべて月次（35 日）、確認日 2026-11-22、次回確認の目安 2026-12-27。期限切れでも照合に使う。
