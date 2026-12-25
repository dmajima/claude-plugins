# リポジトリの構造と移行の決定（ADR）

リポジトリの構造と、旧構成からの移行に関する決定を置く。toolkit の動作に関する決定は、extension-toolkit の
[`references/architecture/`](../../sources/extension-toolkit/core/references/architecture/decisions-101-108.md) に置く。

| 番号 | 決定 |
|---|---|
| [0001](0001-plugin-format.md) | 配布形式を Agent Plugins v1.0.0 と Claude Code のネイティブ形式にし、4 つの配布先へ生成する |
| [0002](0002-source-and-distribution.md) | 正本・アダプター・配布物を分け、配布物をコミットする |
| [0003](0003-migration.md) | 旧構成から、取り込み・凍結・切替の順に移す。公開は全フェーズの後に一括で行う |
| [0004](0004-ledger.md) | 公開判定の台帳を、プラグインごとに 1 ファイルの追記だけの列にする |
| [0005](0005-mixed-checks.md) | 新旧の構成が混在する間の検査を、台帳の状態に従わせる |

書き方の決まり:

- 構造や移行の決まりを変えるときは、先にここへ足してから変える。
- 変えた決定は、今の内容だけを書く。変更前の内容は Git の履歴で見る。
- 1 件に、背景、決定、結果（制限を含む）、退けた案を書く。
