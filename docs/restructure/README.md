# 新構成への作り替えの計画

`plugins/<名前>/` を、一組の正本から 4 つの配布先へ生成する構成に作り替える。目的は、既存の 2 ホスト（Claude Code と Codex）への配布を保ったまま、Codex 版を Agent Plugins v1.0.0 の形にし、GitHub Copilot CLI と標準版を加えること。

基準は main の `56618a56`（2026-12-25。13 プラグイン）。

## 段階

| 段階 | 内容 | 状態 |
|---|---|---|
| フェーズ 1 | 検証用の example と extension-toolkit の作り替え、生成器・検査器・移行の道具 | この文書を置いた変更 |
| フェーズ 2 | ほかの 12 プラグインの取り込みと作り直し | 未着手 |
| フェーズ 3 | 新構成の実機での試験 | 未着手 |
| 公開 | 全フェーズの後に、利用者本人が main へ一括で反映する | 未着手 |

フェーズ 1 から 3 の間、main では旧構成での開発が続く。`plugins/` と 2 つの既存カタログは、フェーズ 1 では変えない。

## 提示物

| 文書 | 内容 |
|---|---|
| [targets.md](targets.md) | プラグイン × 配布先の対象表 |
| [features.md](features.md) | ホスト・面・OS・導入経路ごとの機能の目標と、実測の結果 |
| [migration.md](migration.md) | 移行対応表。取り込みの分け方、公開範囲の差、コマンド 55 件、切替の順序の案 |
| [standards.md](standards.md) | 固定した規格と、参照したホストの資料 |
| [contracts.md](contracts.md) | 設定ファイルと台帳の Schema、共通処理の入出力、理由コードと終了コード |
| [test-plan.md](test-plan.md) | 必須の機能と、V100 の試験計画 |
| [recovery.md](recovery.md) | 復旧の手順 |
| [compatibility.md](compatibility.md) | ホストごとの事実と、実測の結果（互換表） |
| [inventory-checks.md](inventory-checks.md) | 全てのプラグインかカタログを走査する検査の一覧と、付け替えか停止の案 |
| [inventory-ignore-stops.md](inventory-ignore-stops.md) | 作業領域が未除外だと止まる箇所の一覧と、扱いの案 |
| [inventory-storage.md](inventory-storage.md) | 現行の保存先（旧配置）の一覧 |

構造と移行の決定は [docs/adr/](../adr/README.md)、toolkit の動作の決定（ADR-101〜108）は [extension-toolkit の資料](../../sources/extension-toolkit/core/references/architecture/decisions-101-108.md)にある。
移行前の動作の基準は [tests/baseline/](../../tests/baseline/README.md)、試験は [tests/v100/](../../tests/v100/README.md) にある。

## 追記した決定

| 番号 | 内容 | 置き場 |
|---|---|---|
| 0001 | 配布形式と配布先 | docs/adr |
| 0002 | 正本・アダプター・配布物の分離 | docs/adr |
| 0003 | 移行の進め方 | docs/adr |
| 0004 | 公開判定の台帳 | docs/adr |
| 0005 | 新旧の構成が混在する間の検査 | docs/adr |
| 101 | 実行スクリプトの置き場 | extension-toolkit |
| 102 | 共通の本文にホストの前提を書かない | extension-toolkit |
| 103 | 依存の宣言の正本 | extension-toolkit |
| 104 | 通知の宛先・経路・文面 | extension-toolkit |
| 105 | フックの入口とランチャー | extension-toolkit |
| 106 | 生成・検査と、版の付け方 | extension-toolkit |
| 107 | プラグイン直下の `assets/` | extension-toolkit |
| 108 | 保存先・作業 ID・進捗 | extension-toolkit |

既存の決定のうち改めたものは、[ADR-101〜108](../../sources/extension-toolkit/core/references/architecture/decisions-101-108.md) の先頭の表にまとめた。

## 決まっていないこと

利用者本人が決める。決める時期を過ぎるまで、案を既定として扱わない。

| 事項 | 決める時期 |
|---|---|
| 切替の順序（案は [migration.md](migration.md) の 6 章） | フェーズ 2 の始め |
| anaguma を、内部用の指定を表せない配布先（標準版・Codex 版）から外すか、例外とするか | anaguma の切替の前 |
| 第三者の資料を含むプラグイン（anaguma と、固定した Schema を同梱する extension-toolkit）の manifest の `license` に、そのライセンスを併記するか | それぞれの切替の前 |
| anaguma の報告書と承諾書の写しの扱い（削除を提案する期間、除外されていないリポジトリに置かないこと） | anaguma の切替の前 |
| connector の Cookie を、短時間だけの例外とするか、connector を改修するか | connector の切替の前 |
| フックを持つ 4 プラグインの必須機能と、時間切れの秒数 | 各プラグインの切替の前 |
| 事故対応の代行者、事後の実測と脆弱性対応の期限、証跡の保存期間（SECURITY.md と台帳に書く） | 公開の前 |
| Copilot CLI の実測の時期と、通知を届ける登録の形、`agents/` の扱い | 公開の前 |
