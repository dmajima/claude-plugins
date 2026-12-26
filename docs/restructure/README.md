# 新構成への作り替えの計画

`plugins/<名前>/` を、一組の正本から 4 つの配布先へ生成する構成に作り替える。目的は、既存の 2 ホスト（Claude Code と Codex）への配布を保ったまま、Codex 版を Agent Plugins v1.0.0 の形にし、GitHub Copilot CLI と標準版を加えること。

基準は main の `56618a56`（2026-12-25。13 プラグイン）。件数と一覧は、この時点のカタログから数えた。
作業の途中で main は `b6e8cfa4` に進み、14 件目の investigation が加わった。構造変更ブランチには取り込んだが、下の表と一覧には、まだ入れていない。フェーズ 2 の始めに足す。

## 段階

| 段階 | 内容 | 設計書のゲートとの対応 | 状態 |
|---|---|---|---|
| フェーズ 1 | 検証用の example と extension-toolkit の作り替え、生成器・検査器・移行の道具 | G0 の提示物。G1 のうち extension-toolkit の基準と 3 つの一覧。G2 のうち、実機の要らない試験と、ランチャー・通知の実機。G3 のうち、移行のスキルと、混在に対応した検査器 | この文書を置いた変更 |
| フェーズ 2 | ほかのプラグインの取り込みと作り直し。skill-router を新旧の両方の形に対応させる。`plugins/` を前提にした検査を、付け替えるか止める | G1 の残り（プラグインごとの基準）。G3 のうち、skill-router の対応と掲載（先に main へ出すかは未決定）、走査する検査の付け替えか停止。G4 のうち、取り込みと生成 | 未着手 |
| フェーズ 3 | 新構成の実機での試験 | G2 と G4 の実機の試験。G3 のうち、候補のカタログでの取り下げと復旧 | 未着手 |
| 公開 | 全フェーズの後に、利用者本人が main へ一括で反映する。順序は [ADR 0003](../adr/0003-migration.md) | G4 の切替と、旧構成の撤去 | 未着手 |

ゲートを承認するのは利用者本人で、AI は承認しない。計画（G0）の承認は、まだ受けていない。フェーズ 1 の PR の確認と合わせて求める。

| ブランチ | 用途 |
|---|---|
| `restructure/agent-plugins-v1` | 構造変更ブランチ。各フェーズの PR の宛先。main の変更は、ここへマージで取り込む。履歴は書き換えない |
| `restructure/phase1-toolkit` | フェーズ 1 の作業 |

フェーズ 1 から 3 の間、main では旧構成での開発が続く。`plugins/` と 2 つの既存カタログは、フェーズ 1 では変えない。

## フェーズ 2 の始め方

1. main を構造変更ブランチへ取り込み、そこからフェーズ 2 のブランチを切る。
2. 増えたプラグインと、変わったプラグインを見つける。基準を渡さないと、main との分かれ目と比べる。

   ```sh
   node tooling/toolkit.mjs check --verbose
   ```

   「旧のみ」と出るのが、まだ取り込んでいないプラグイン。[対象表](targets.md) に無い名前（今は investigation）は、対象表・[コマンドの対応表](migration.md)・3 つの一覧に足す。`FROZEN_CHANGED` と出るのは、取り込んだ後に main で変わったプラグインで、`import` で取り込み直す。
3. 下の「決まっていないこと」のうち、時期の来たものを利用者に確かめる。
4. 1 件ずつ、基準の採取 → `import` → 手直し → `build` → `validate` → 承認待ちの記録、の順に進める。手順は `restructure-toolkit` スキルにある。
5. 取り込んだ時点で、そのプラグインの旧構成は凍結する。同じ変更で、凍結と同時に止める試験（[一覧](inventory-checks.md) の B4・B12〜B16）と、そのプラグインだけの試験（同じ一覧の 3 章）を止める。
6. 最初の切替（公開の段階）までに、一覧の残りを付け替えるか止め、skill-router の対応を済ませる。全てのプラグインを取り込み終える前に行う。
7. PR の前に、CI と同じ基準で検査する。宛先が構造変更ブランチなら、その先頭を渡す。

   ```sh
   git fetch origin
   node tooling/toolkit.mjs check --base "$(git rev-parse origin/restructure/agent-plugins-v1)"
   ```

   版は、利用者に届いている版から配布物が変わるときに上げる。main にある版と、カタログが指している版が当たる。構造変更ブランチの上だけにあって、まだ切り替えていない版は、同じ番号のまま直してよい。一度でも切り替えた版は、直すたびに上げる。
   公開範囲が増える変更には、宛先の先頭から見て増えた分を、その PR で台帳の承認待ちに書く。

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

利用者本人が決める。決まるまでは、時期を過ぎても、案を既定として扱わない。

| 事項 | 決める時期 |
|---|---|
| 切替の順序（案は [migration.md](migration.md) の 6 章） | フェーズ 2 の始め |
| skill-router の、新旧の両方に対応した版を、一括の公開より先に main へ出すか（[migration.md](migration.md) の 6 章） | フェーズ 2 の始め |
| anaguma が持つ、プラグイン直下の `assets/`（`report.css`・`report.js`）を、convert-doc と同じ例外にするか、使う Skill の `assets/` へ移すか。例外にするまで、生成は `LAYOUT_ENTRY` で止まる | anaguma の取り込みの前 |
| anaguma を、内部用の指定を表せない配布先（標準版・Codex 版）から外すか、例外とするか。どちらの配布先にも、使える Skill が 1 つも残らない | anaguma の切替の前 |
| 第三者の資料を含むプラグイン（anaguma と、固定した Schema を同梱する extension-toolkit）の manifest の `license` に、そのライセンスを併記するか | それぞれの切替の前 |
| anaguma の報告書と承諾書の写しの扱い（削除を提案する期間、除外されていないリポジトリに置かないこと） | anaguma の切替の前 |
| connector の Cookie を、短時間だけの例外とするか、connector を改修するか | connector の切替の前 |
| フックを持つ 4 プラグインの必須機能と、時間切れの秒数 | 各プラグインの切替の前 |
| 事故対応の代行者と、代行者にマージを認めるか。事後の実測と脆弱性対応の期限、証跡の保存期間（SECURITY.md と台帳に書く） | 公開の前 |
| 掲載の条件で、導入経路を「機能ごとに GitHub の経路で 1 回以上」と数えてよいか（[試験計画](test-plan.md) の 4.1。設計書 8.3 節は、導入経路の全てを求める） | 最初の切替の前 |
| 実測の期限を過ぎた例外を、不合格にするか（今は、過ぎていることを知らせるだけ） | 公開の前 |
| Copilot CLI の実測の時期と、通知を届ける登録の形、`agents/` の扱い | 公開の前 |
