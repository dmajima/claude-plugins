# Phase Flow (plugin-updater)

`plugin-updater` スキルの Phase A-0〜G の実行手順詳細。
横断ルールは [`cross-cutting-rules.md`](cross-cutting-rules.md)、設計判断は
[`architecture-decisions.md`](architecture-decisions.md)、出力フォーマットは
[`output-formats.md`](output-formats.md) を参照。

> 各手順に再掲するエラー文言は [エラーメッセージ集約](output-errors.md) を参照する。変更時は ADR-PU-004 に従い、集約先の定義を更新する。

実行順は **A-0-1 → A-0-2 → A-Repo → A（導入先の列挙 → A-Sec）→ A-1 → A-2 → A-3 → B → C → D → E → F → G** の固定順
（ADR-PU-003 / ADR-PU-009 / ADR-PU-015 に準拠、変更不可）。

ただし `target=current-project` の場合、Phase B（マーケットプレイス更新）と Phase C（User スコープ更新）
はスキップされる（ADR-PU-015）。

## 実行順

この手順は、[ホスト別の補足](../../../references/host.md) の「更新」が「段階別の更新手順」に従うと書いているホスト（Claude Code）だけで使う。ほかのホストでは、補足に書かれた手順を使う。
資料の `<config>` は利用者の設定の場所、`<案件の設定>` は案件の中の設定の場所を表す。どちらも、補足の表で決まる。対象範囲を確認し、次の順に進める。

1. [A-0 の事前検証](phase-preflight.md) と [A-Repo の実行場所確認](phase-validation.md)
2. [A の対象収集](phase-preflight.md) の最初に [導入記録と案件パスの検査](phase-scope.md) を行う。ここでは読み取り先だけを確定する。
3. 案件とスコープごとに [A-Sec の機密情報の除外](phase-secret-filter.md) を実施する。
4. [A-1、A-2 の入力と整合性の検査](phase-validation.md)
5. [A-3 の対象スコープの決定](phase-scope.md) で同じ導入記録と抽出結果を突合する。
6. [B〜G の更新・結果報告・失敗対応とドライラン](phase-update.md)
